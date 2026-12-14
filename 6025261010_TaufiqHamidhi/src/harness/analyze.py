"""Step 9 analysis: RQ1 (failure manifestation) and RQ2 (detection and impact) over the full matrix.

Reads every complete matrix run (results/*/manifest.json with a session_id, plus oracle.json) and
writes to results/analysis/:
    runs.csv    one row per run
    cells.csv   one row per cell (3 repetitions aggregated)
    report.md   the tables below, in markdown

If results/analysis/compat.csv exists (harness/compat_check.py), cells.csv also gets `class_ci_change` and
`class_ci_producer`: the outcome of each Avro cell when schemas are checked before deployment, under two
gating assumptions (DECISIONS 2026-11-22).

    .venv/bin/python harness/analyze.py

Descriptive only. Archived runs (results/_archive-*/) are not read (DECISIONS 2026-11-14).
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pandas as pd

from common import ROOT, load_config

RESULTS = ROOT / "results"
OUT = RESULTS / "analysis"
CLASS_ORDER = ["tidak-berdampak", "gagal-keras", "berbeda-terlapor", "gagal-diam", "divergensi"]
LABELS = ["ok", "gagal-keras", "berbeda-terlapor", "gagal-diam", "divergensi-tidak-diproduce",
          "divergensi-gagal-konsumsi"]
SIGNALS = ["loadgen_http_5xx", "producer_log", "sr_409", "consumer_log", "db_sink_error", "lag_sustained"]
CHANGES = ["a-rename", "a-drop", "a-type", "b-rename-field", "b-drop-field", "b-add-required", "b-change-type",
           "b-change-meaning", "c-rename", "c-drop-written", "c-add-notnull", "c-change-type"]


def load_runs() -> pd.DataFrame:
    rows = []
    for m in sorted(RESULTS.glob("*/manifest.json")):
        man = json.loads(m.read_text(encoding="utf-8"))
        if not man.get("session_id") or not man.get("complete"):
            continue
        o = json.loads((m.parent / "oracle.json").read_text(encoding="utf-8"))
        cd, det, mv = man["cell_def"], o["detection"], o.get("mixed_version") or {}
        rec = o.get("recovery") or {}
        row = {
            "run_id": man["run_id"], "cell": man["cell"], "rep": man["rep"], "session": man["session_id"],
            "change": cd["change"], "group": cd["group"], "payload": cd["payload"], "serde": cd["serde"],
            "order": cd.get("order") or "", "policy": man["env"]["consumer"].get("ERROR_POLICY", ""),
            "run_class": o["run_class"], "affected": o["affected"],
            # c-change-type also rewrites warm-up rows (USING left(nip, 10), DECISIONS.md); those are not
            # messages affected by the injection.
            "affected_post": o["affected"] - sum((o.get("pre_inject_not_ok") or {}).values()),
            "first_point": det["first_point"], "ttd_ms": det["ttd_ms"], "censored": det["censored"],
            "mismatch_fields": ",".join(sorted(o.get("mismatch_fields") or {})),
            "header_window_ms": mv.get("header_window_ms"), "pods_mixed_ms": mv.get("producer_pods_mixed_ms"),
            "rollout_ms": mv.get("rollout_ms"), "lag_max": (o.get("lag") or {}).get("max"),
            "recovery_ms": rec.get("recovery_ms"), "recovery_censored": rec.get("censored"),
            "requests": o["counts"]["requests"], "warnings": len(o.get("warnings") or []),
        }
        row.update({f"n_{lab}": o["labels"].get(lab, 0) for lab in LABELS})
        row.update({f"sig_{s}": det["signals"].get(s) for s in SIGNALS})
        rows.append(row)
    df = pd.DataFrame(rows)
    # Config = every factor except the change itself; V1b also varies the deploy order, V1c the error policy.
    df["config"] = df.apply(lambda r: ".".join(x for x in (r.payload, r.serde, r.order,
                                                            r.policy if r.group == "V1c" else "") if x), axis=1)
    return df


def classes_str(classes: list[str]) -> str:
    c = Counter(classes)
    if len(c) == 1:
        return classes[0]
    return " / ".join(f"{k} {v}" for k, v in sorted(c.items(), key=lambda kv: -kv[1]))


def aggregate_cells(df: pd.DataFrame) -> pd.DataFrame:
    def agg(g: pd.DataFrame) -> pd.Series:
        det = g[~g.censored]
        hw = g.header_window_ms.dropna()
        return pd.Series({
            "change": g.change.iat[0], "group": g.group.iat[0], "config": g.config.iat[0],
            "reps": len(g), "classes": classes_str(sorted(g.run_class)), "consistent": g.run_class.nunique() == 1,
            "first_point": classes_str(sorted(g.first_point)),
            "ttd_ms_median": det.ttd_ms.median() if len(det) else None,
            "ttd_ms_min": det.ttd_ms.min() if len(det) else None, "ttd_ms_max": det.ttd_ms.max() if len(det) else None,
            "censored": int(g.censored.sum()),
            "affected_median": g.affected_post.median(), "affected_min": g.affected_post.min(),
            "affected_max": g.affected_post.max(),
            "header_window_ms_median": hw.median() if len(hw) else None,
            "lag_max": g.lag_max.max(), "mismatch_fields": classes_str(sorted(g.mismatch_fields)),
        })
    return df.groupby("cell", sort=True).apply(agg, include_groups=False).reset_index()


def add_ci_arm(cells: pd.DataFrame, df: pd.DataFrame) -> pd.DataFrame:
    """Derived pre-deploy registration arm (no extra runs; DECISIONS 2026-11-22).

    Two gating assumptions for a V1b Avro cell whose v2 schema fails the compatibility check:
    - `class_ci_change`: the check gates the whole change (neither side is deployed) -> `dicegah-sebelum-deploy`.
    - `class_ci_producer`: the check gates only the producer deployment, and the consumer team deploys on
      its own schedule (independent teams; user decision 2026-11-22, confirmed by the .ci dry run). In both
      orders the v2 consumer ends up reading v1 messages for the rest of the run, which is what happens in
      the gap phase of the consumer-first cell of the same change: `divergensi` if that phase had
      consumption failures, else `gagal-diam`.
    Compatible v2 schemas behave at runtime as with produce-time registration, so the observed class is kept.
    V1a Avro cells keep the observed class: the producer still writes with the registered v1 schema, so the
    failure is an encode error that no registration mode prevents. JSON cells have no registry (empty).
    """
    path = OUT / "compat.csv"
    if not path.exists():
        return cells
    compat = pd.read_csv(path)
    ok = {(r.payload, r.change, r.mode): bool(r.compatible) for r in compat.itertuples()}
    gap = df.groupby("cell")[["n_divergensi-gagal-konsumsi", "n_gagal-diam"]].median()

    def ci(row, producer_only: bool) -> str | None:
        _, payload, serde, *rest = row.cell.split(".")
        if not serde.startswith("avro"):
            return None
        if row.group != "V1b" or ok[(payload, row.change, serde.split("-", 1)[1].upper())]:
            return row.classes
        if producer_only:
            g = gap.loc[row.cell.replace("producer-first", "consumer-first")]
            return "divergensi" if g["n_divergensi-gagal-konsumsi"] > 0 else "gagal-diam"
        return "dicegah-sebelum-deploy"
    return cells.assign(class_ci_change=cells.apply(ci, axis=1, producer_only=False),
                        class_ci_producer=cells.apply(ci, axis=1, producer_only=True))


def md(df: pd.DataFrame, index: bool = True) -> str:
    """Markdown table without the tabulate dependency."""
    d = df.reset_index() if index else df
    cols = [str(c) for c in d.columns]
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for _, r in d.iterrows():
        lines.append("| " + " | ".join(fmt(v) for v in r) + " |")
    return "\n".join(lines)


def fmt(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "–"
    if isinstance(v, float):
        return f"{v:,.0f}" if abs(v) >= 100 else f"{v:.1f}"
    return str(v)


def s(ms) -> str:
    return "–" if ms is None or pd.isna(ms) else f"{ms / 1000:.1f}"


def report(df: pd.DataFrame, cells: pd.DataFrame, cfg: dict) -> str:
    post = cfg["load"]["rate_per_s"] * cfg["durations_s"]["observe"]
    out = [f"# Analisis matriks: {len(df)} run, {df.cell.nunique()} sel", "",
           f"Sesi: {', '.join(sorted(df.session.unique()))}. Pesan setelah injeksi per run: {post}.", ""]

    out += ["## Ringkasan kelas hasil", "",
            md(pd.crosstab(df.group, df.run_class, margins=True, margins_name="total")
               .reindex(columns=[c for c in CLASS_ORDER if c in df.run_class.unique()] + ["total"])), "",
            f"Sel yang ketiga ulangannya berkelas sama: {int(cells.consistent.sum())}/{len(cells)}.", ""]
    if (~cells.consistent).any():
        out += ["Sel yang tidak konsisten:", "",
                md(cells[~cells.consistent][["cell", "classes", "first_point", "affected_min", "affected_max"]],
                   index=False), ""]

    out += ["## RQ1: kelas hasil per perubahan dan konfigurasi", "",
            "Isi sel: kelas hasil (bila ulangan berbeda, ditulis dengan jumlahnya).", ""]
    for grp in ["V1a", "V1b", "V1c"]:
        c = cells[cells.group == grp]
        piv = c.pivot(index="change", columns="config", values="classes")
        piv = piv.reindex([x for x in CHANGES if x in piv.index])
        out += [f"### {grp}", "", md(piv), ""]

    out += ["## RQ1: komposisi label pesan (median per run, per perubahan)", ""]
    lab = df.groupby("change")[[f"n_{l}" for l in LABELS]].median().reindex(CHANGES)
    lab.columns = LABELS
    out += [md(lab.loc[:, (lab != 0).any()]), "",
            "Field yang berbeda D vs S (gagal-diam), per perubahan:", ""]
    mf = df[df.mismatch_fields != ""].groupby("change").mismatch_fields.agg(lambda x: classes_str(sorted(x)))
    out += [md(mf.reindex([x for x in CHANGES if x in mf.index]).to_frame()), ""]

    out += ["## RQ1: pengaruh faktor (jumlah run per kelas)", ""]
    for fac, sub in (("payload", df), ("serde", df), ("order", df[df.group == "V1b"]),
                     ("policy", df[df.group == "V1c"])):
        out += [f"### {fac}" + (" (V1b)" if fac == "order" else " (V1c)" if fac == "policy" else ""), "",
                md(pd.crosstab([sub.group, sub[fac]] if fac in ("payload", "serde") else sub[fac], sub.run_class)), ""]

    out += ["## RQ2: titik deteksi pertama", "",
            "Jumlah run per titik deteksi pertama untuk label kelas hasil (`tidak-terdeteksi` = censored "
            "pada batas observasi).", "",
            md(pd.crosstab(df.change, df.first_point).reindex(CHANGES)), "",
            md(pd.crosstab([df.group, df.serde], df.first_point)), ""]

    det = df[~df.censored]
    out += ["## RQ2: time-to-detect (detik, run yang terdeteksi)", ""]
    t = det.groupby("first_point").ttd_ms.describe()[["count", "min", "50%", "max"]]
    out += [md(t.assign(**{k: t[k] / 1000 for k in ("min", "50%", "max")}).rename(columns={"50%": "median"})), ""]
    tc = cells[["cell", "first_point", "censored", "ttd_ms_median", "ttd_ms_min", "ttd_ms_max"]].copy()
    for k in ("ttd_ms_median", "ttd_ms_min", "ttd_ms_max"):
        tc[k] = tc[k].map(s)
    tc.columns = ["cell", "first_point", "censored", "ttd_s_median", "ttd_s_min", "ttd_s_max"]
    out += ["Per sel:", "", md(tc, index=False), ""]

    out += ["## RQ2: jumlah pesan terdampak", "",
            f"Pesan setelah injeksi yang labelnya bukan ok; median, min, maks per perubahan (dari {post}).", ""]
    a = df.groupby("change").affected_post.agg(["median", "min", "max"]).reindex(CHANGES)
    a["median_%"] = a["median"] / post * 100
    out += [md(a), "", md(df.groupby(["group", "run_class"]).affected_post.agg(["count", "median", "min", "max"])),
            ""]

    b = df[df.group == "V1b"]
    out += ["## RQ2: jendela versi campuran (V1b)", "",
            "Median, detik. `header_window`: `x-produced-at` pesan v1 terakhir dikurangi pesan v2 pertama. "
            "`pods_mixed`: lama pod producer dari dua ReplicaSet Ready bersamaan. `rollout`: durasi rollout "
            "langkah image terakhir.", ""]
    win = {"header_window_ms": "header_window_s", "pods_mixed_ms": "pods_mixed_s", "rollout_ms": "rollout_s"}
    for keys in (["order", "serde"], "change"):
        out += [md((b.groupby(keys)[list(win)].median() / 1000).rename(columns=win)), ""]

    out += ["## RQ2: lag dan pemulihan", ""]
    lg = df.groupby(["group", "policy"]).lag_max.agg(["median", "max"])
    out += [md(lg), ""]
    hit = df[df.affected_post > 0]
    r = hit[~hit.recovery_censored.astype(bool)]
    out += [f"Pemulihan: `t_inject` sampai pesan terdampak terakhir; censored bila kegagalan masih berlangsung "
            f"30 s sebelum beban berhenti. Run berdampak yang pulih: {len(r)}/{len(hit)}. Detik:", "",
            md((r.groupby("change").recovery_ms.agg(["count", "median", "min", "max"])
                .reindex([x for x in CHANGES if x in set(r.change)])
                .assign(median=lambda x: x["median"] / 1000, min=lambda x: x["min"] / 1000,
                        max=lambda x: x["max"] / 1000))), ""]
    if "class_ci_change" in cells:
        av = cells[cells.class_ci_change.notna()]
        out += ["## Lengan registrasi sebelum deploy (diturunkan, sel Avro)", "",
                "Skema v2 dicek kompatibilitasnya sebelum deploy (`results/analysis/compat.csv`). "
                "`classes`: kelas teramati dengan auto-register.", "",
                "### Cek menahan seluruh perubahan (`class_ci_change`)", "",
                md(pd.crosstab([av.group, av.classes], av.class_ci_change)), "",
                "### Cek hanya menahan deploy producer (`class_ci_producer`)", "",
                md(pd.crosstab([av.group, av.classes], av.class_ci_producer)), ""]
    return "\n".join(out)


def main() -> None:
    cfg = load_config()
    df = load_runs()
    cells = add_ci_arm(aggregate_cells(df), df)
    OUT.mkdir(exist_ok=True)
    df.to_csv(OUT / "runs.csv", index=False)
    cells.to_csv(OUT / "cells.csv", index=False)
    (OUT / "report.md").write_text(report(df, cells, cfg), encoding="utf-8")
    print(f"{len(df)} runs, {len(cells)} cells -> {OUT}")


if __name__ == "__main__":
    main()

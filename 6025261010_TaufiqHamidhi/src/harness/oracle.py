"""Three-way oracle (CLAUDE.md section 9).

Labels every event_id from S (db-source rows), T (topic messages) and D (db-sink rows), then
derives the run metrics. Reads only the files in the run folder, so it can be re-run offline:

    .venv/bin/python harness/oracle.py results/<run_id>

Writes labels.csv (one row per event_id) and oracle.json (counts, run class, metrics).
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

V1_FIELDS = ["id", "nip", "nama", "unit_kerja", "gaji_pokok", "tanggal_masuk"]
NUMERIC_FIELDS = {"id", "gaji_pokok"}
DATE_FIELDS = {"tanggal_masuk"}

# Message labels and their severity. Run class = most severe label; order confirmed by the user
# 2026-11-05: divergensi > gagal-diam > gagal-keras > tidak-berdampak.
# "berbeda-terlapor" (D differs from S but an error was logged for that event_id) is not in the
# CLAUDE.md table; ranked between gagal-keras and gagal-diam (confirmed 2026-11-09, DECISIONS.md).
SEVERITY = {
    "ok": 0,
    "gagal-keras": 1,
    "berbeda-terlapor": 2,
    "gagal-diam": 3,
    "divergensi-tidak-diproduce": 4,
    "divergensi-gagal-konsumsi": 4,
}
RUN_CLASS = {0: "tidak-berdampak", 1: "gagal-keras", 2: "berbeda-terlapor", 3: "gagal-diam", 4: "divergensi"}

SINK_DB_EXC = re.compile(r"QueryException|PDOException|UniqueConstraint|SQLSTATE")
# Schema Registry rejects an incompatible schema with HTTP 409 / error_code 40901; the registry client
# surfaces it as 'Unknown error code "40901"'. A bare "409" is not used: Avro encode errors dump the
# record, which can contain e.g. "'id' => 409".
SR_CONFLICT = re.compile(r'error code "?409\d*|incompatible', re.I)


# ---------------------------------------------------------------------------------------------
# Loading


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        i = line.find("{")
        if i < 0:
            continue
        try:
            rows.append(json.loads(line[i:]))
        except ValueError:
            continue
    return rows


def read_csv(path: Path) -> dict[str, dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return {r["event_id"]: {k: (None if v == "\\N" else v) for k, v in r.items()} for r in csv.DictReader(f)}


def read_logs(run: Path) -> list[dict]:
    """Application log lines of every pod. Non-JSON lines (php -S access log) are skipped."""
    lines = []
    for f in sorted((run / "logs").glob("*.log")):
        pod = f.stem
        app = pod.split("-", 1)[0]
        for d in read_jsonl(f):
            level = str(d.get("level") or d.get("level_name") or "").lower()
            lines.append({**d, "_pod": pod, "_app": app, "_level": level})
    return lines


# ---------------------------------------------------------------------------------------------
# Comparison


def norm(field: str, v):
    if v is None:
        return None
    if field in NUMERIC_FIELDS:
        try:
            return Decimal(str(v))
        except InvalidOperation:
            return str(v)
    if field in DATE_FIELDS:
        return str(v)[:10]
    return str(v)


def source_v1(row: dict, req: dict | None, source_columns: dict) -> dict:
    """v1 view of a db-source row; a dropped column falls back to the request body."""
    out = {}
    for f in V1_FIELDS:
        col = source_columns.get(f, f)
        if col is None:
            out[f] = (req or {}).get(f) if f != "id" else row.get("id")
        else:
            out[f] = row.get(col)
    return out


def diff(a: dict, b: dict, fields: list[str]) -> list[str]:
    return [f for f in fields if norm(f, a.get(f)) != norm(f, b.get(f))]


# ---------------------------------------------------------------------------------------------
# Analysis


def label_events(run: Path, manifest: dict) -> tuple[list[dict], dict]:
    cell = manifest["cell_def"]
    src_cols = cell["change_def"].get("source_columns", {})
    sink_cols = cell["change_def"].get("sink_columns", {})
    # A column dropped from db-sink (sink_columns: null) no longer holds the field for any row,
    # so that field is not compared (DECISIONS.md 2026-11-09, langkah 7).
    compared = [f for f in V1_FIELDS if sink_cols.get(f, f) is not None]

    lg = {r["event_id"]: r for r in read_jsonl(run / "loadgen.jsonl")}
    S = read_csv(run / "source.csv")
    D = read_csv(run / "sink.csv")
    T: dict[str, dict] = {}
    t_count = Counter()
    for m in read_jsonl(run / "topic.jsonl"):
        eid = m["headers"].get("x-event-id") or (m.get("value") or {}).get("event_id")
        t_count[eid] += 1
        T.setdefault(eid, m)

    logs = read_logs(run)
    err_by_event = defaultdict(list)
    for line in logs:
        if line["_level"] in ("error", "critical", "alert", "emergency") and line.get("event_id"):
            err_by_event[line["event_id"]].append(line)

    events = []
    for eid in sorted(set(lg) | set(S) | set(T) | set(D)):
        r = lg.get(eid)
        status = r["status"] if r else None
        failed = r is not None and (status is None or status >= 500)
        s, t, d = eid in S, eid in T, eid in D
        mismatch: list[str] = []
        errors = err_by_event.get(eid, [])
        logged = bool(errors) or failed

        if s and t and d:
            sv = source_v1(S[eid], r and r.get("req"), src_cols)
            dv = {f: D[eid].get(sink_cols[f] if f in sink_cols else f) for f in compared}
            mismatch = diff(sv, dv, compared)
            label = "ok" if not mismatch else ("berbeda-terlapor" if logged else "gagal-diam")
        elif s and not t:
            label = "divergensi-tidak-diproduce"
        elif s and t and not d:
            label = "divergensi-gagal-konsumsi"
        elif failed and not s:
            label = "gagal-keras"
        else:
            label = "anomali"  # e.g. 201 without a source row, or T/D without S: harness bug
        events.append({
            "event_id": eid, "label": label, "status": status, "error": (r or {}).get("error"),
            "S": int(s), "T": int(t), "D": int(d), "t_msgs": t_count.get(eid, 0),
            "mismatch": ",".join(mismatch), "t_sched": (r or {}).get("t_sched"), "t_done": (r or {}).get("t_done"),
            "logged_errors": len(errors),
        })
    return events, {"logs": logs, "loadgen": lg, "topic_by_event": T}


SIGNALS = ("loadgen_http_5xx", "producer_log", "sr_409", "consumer_log", "db_sink_error", "lag_sustained")
# Sustained lag carries no event_id: it means messages are not being consumed, so it is attributed
# to the label of unconsumed messages.
LAG_LABELS = {"divergensi-gagal-konsumsi"}


def signal_hits(run: Path, manifest: dict, ctx: dict) -> list[tuple[str, int, str | None]]:
    """Every detection signal (point, ts, event_id) at or after the injection started."""
    cfg = manifest["config"]
    t0 = manifest["phases"]["t_inject"]
    hits = []
    for r in ctx["loadgen"].values():
        if r["status"] is None or r["status"] >= 500:
            hits.append(("loadgen_http_5xx", r["t_done"], r["event_id"]))
    for line in ctx["logs"]:
        if line["_level"] not in ("error", "critical", "alert", "emergency"):
            continue
        text = f"{line.get('error', '')} {line.get('message', '')}"
        if line["_app"] == "producer":
            point = "sr_409" if SR_CONFLICT.search(text) else "producer_log"
        elif line["_app"] == "consumer":
            exc = f"{line.get('exception', '')} {text}"
            point = "db_sink_error" if SINK_DB_EXC.search(exc) else "consumer_log"
        else:
            continue
        hits.append((point, line.get("ts"), line.get("event_id")))

    thr, sustain = cfg["detection"]["lag_threshold"], cfg["detection"]["lag_sustain_s"] * 1000
    above_since = None
    for s in read_jsonl(run / "lag.jsonl"):
        if "lag" not in s:
            continue
        if s["lag"] > thr:
            above_since = above_since if above_since is not None else s["ts"]
            if s["ts"] - above_since >= sustain:
                hits.append(("lag_sustained", s["ts"], None))
                break
        else:
            above_since = None
    return [h for h in hits if h[1] is not None and h[1] >= t0]


def first_signal(hits: list[tuple[str, int, str | None]], manifest: dict) -> dict:
    """First signal per detection point (CLAUDE.md section 9); censored at the end of observation."""
    ph = manifest["phases"]
    t_inject = ph["t_inject"]
    first: dict[str, int | None] = {k: None for k in SIGNALS}
    for point, ts, _ in hits:
        if first[point] is None or ts < first[point]:
            first[point] = ts
    seen = {k: v for k, v in first.items() if v is not None}
    if seen:
        point = min(seen, key=seen.get)
        return {"first_point": point, "first_ts": seen[point], "ttd_ms": seen[point] - t_inject,
                "censored": False, "signals": {k: (v - t_inject if v else None) for k, v in first.items()}}
    return {"first_point": "tidak-terdeteksi", "first_ts": None, "ttd_ms": ph["t_observe_end"] - t_inject,
            "censored": True, "signals": {k: None for k in first}}


def detection(run: Path, manifest: dict, ctx: dict, events: list[dict], worst: int) -> dict:
    """Time-to-detect per label, confirmed 2026-11-10 (DECISIONS.md): a label is detected only by
    signals of its own events. The run's detection is that of the labels of its run class, so a
    gagal-diam run whose only signals come from transient gagal-keras requests is not detected.
    "incident" keeps the first signal of any kind, for reference."""
    label_of = {e["event_id"]: e["label"] for e in events}
    hits = signal_hits(run, manifest, ctx)

    def of(labels: set[str]) -> list:
        return [h for h in hits if label_of.get(h[2]) in labels or (h[2] is None and h[0] == "lag_sustained"
                                                                    and labels & LAG_LABELS)]

    present = {e["label"] for e in events if e["label"] != "ok"}
    by_label = {lab: first_signal(of({lab}), manifest) for lab in sorted(present)}
    class_labels = {lab for lab in present if SEVERITY.get(lab) == worst}
    primary = first_signal(of(class_labels), manifest) if class_labels else first_signal(hits, manifest)
    # Signals without an event_id, or of an event that ended ok (e.g. a retry that later succeeded).
    unattributed = Counter(p for p, _, eid in hits if p != "lag_sustained" and label_of.get(eid, "ok") == "ok")
    return {**primary, "labels": sorted(class_labels), "incident": first_signal(hits, manifest),
            "by_label": by_label, "unattributed_signals": dict(unattributed)}


def mixed_windows(run: Path, ctx: dict, manifest: dict) -> dict:
    """Mixed-version window two ways: from x-schema-version headers in the topic, and from the
    producer pods of different ReplicaSets that were Ready at the same time (V1a/V1c changes do
    not change the schema version, so the second view is the informative one there)."""
    by_version: dict[str, list[int]] = defaultdict(list)
    for m in ctx["topic_by_event"].values():
        v = m["headers"].get("x-schema-version")
        ts = m["headers"].get("x-produced-at")
        if v and ts:
            by_version[v].append(int(ts))
    versions = {v: {"messages": len(ts), "first": min(ts), "last": max(ts)} for v, ts in by_version.items()}
    header_window = None
    base = manifest["baseline"]["contract"]
    new = [v for v in versions if v != base]
    if base in versions and new:
        first_new = min(versions[v]["first"] for v in new)
        header_window = max(0, versions[base]["last"] - first_new)

    mixed_ms, start, prev, rs_sets = 0, None, None, set()
    for snap in read_jsonl(run / "pods.jsonl"):
        if "pods" not in snap:
            continue
        ready_rs = {p["rs"] for p in snap["pods"] if p["app"] == "producer" and p["ready"] and not p["deleting"]}
        rs_sets |= ready_rs
        mixed = len(ready_rs) > 1
        if mixed and start is None:
            start = snap["ts"]
        if not mixed and start is not None:
            mixed_ms += snap["ts"] - start
            start = None
        prev = snap["ts"]
    if start is not None and prev is not None:
        mixed_ms += prev - start

    rollout = None
    for ev in manifest.get("injection", []):
        if ev.get("t_rollout_done"):
            rollout = ev["t_rollout_done"] - ev["t_start"]
    return {"header_window_ms": header_window, "versions": versions,
            "producer_pods_mixed_ms": mixed_ms, "producer_replicasets_seen": len(rs_sets),
            "rollout_ms": rollout}


def lag_stats(run: Path) -> dict:
    samples = [s for s in read_jsonl(run / "lag.jsonl") if "lag" in s]
    if not samples:
        return {"max": None, "max_ts": None, "samples": 0}
    top = max(samples, key=lambda s: s["lag"])
    return {"max": top["lag"], "max_ts": top["ts"], "samples": len(samples),
            "sample_errors": sum(1 for s in read_jsonl(run / "lag.jsonl") if "error" in s)}


def recovery(events: list[dict], manifest: dict) -> dict:
    """Confirmed 2026-11-09 (DECISIONS.md): time from t_inject to the request time of the last
    affected event, if the failure stopped at least 30 s before the load ended; else censored."""
    ph = manifest["phases"]
    bad = [e["t_sched"] for e in events if e["label"] != "ok" and e["t_sched"] and e["t_sched"] >= ph["t_inject"]]
    if not bad:
        return {"recovery_ms": 0, "censored": False}
    last = max(bad)
    if last <= ph["t_load_end"] - 30_000:
        return {"recovery_ms": last - ph["t_inject"], "censored": False}
    return {"recovery_ms": ph["t_load_end"] - ph["t_inject"], "censored": True}


def analyze(run: Path | str) -> dict:
    run = Path(run)
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    events, ctx = label_events(run, manifest)
    t_inject = manifest["phases"]["t_inject"]

    labels = Counter(e["label"] for e in events)
    # Sanity check: requests that completed before the injection started must all be ok.
    pre = Counter(e["label"] for e in events if e["label"] != "ok" and e["t_done"] and e["t_done"] < t_inject)
    ranked = [SEVERITY[e["label"]] for e in events if e["label"] in SEVERITY]
    worst = max(ranked, default=0)
    affected = [e for e in events if e["label"] != "ok"]
    times = defaultdict(list)
    for e in affected:
        if e["t_sched"]:
            times[e["label"]].append(e["t_sched"])

    result = {
        "run_id": manifest["run_id"], "cell": manifest["cell"], "rep": manifest["rep"],
        "run_class": RUN_CLASS[worst],
        "labels": dict(labels),
        "affected": len(affected),
        "affected_by_label_window": {k: {"first_ms": min(v) - t_inject, "last_ms": max(v) - t_inject}
                                     for k, v in times.items()},
        "mismatch_fields": dict(Counter(f for e in events for f in e["mismatch"].split(",") if f)),
        "pre_inject_not_ok": dict(pre),
        "detection": detection(run, manifest, ctx, events, worst),
        "mixed_version": mixed_windows(run, ctx, manifest),
        "lag": lag_stats(run),
        "recovery": recovery(events, manifest),
        "drain": manifest.get("drain"),
        "counts": {"requests": len(ctx["loadgen"]), "S": sum(e["S"] for e in events),
                   "T": sum(e["T"] for e in events), "D": sum(e["D"] for e in events),
                   "duplicate_messages": sum(max(0, e["t_msgs"] - 1) for e in events)},
        "warnings": [],
    }
    if labels.get("anomali"):
        result["warnings"].append(f"{labels['anomali']} event(s) labelled anomali (check harness)")
    if pre:
        result["warnings"].append(f"not-ok events before t_inject: {dict(pre)}")
    if manifest.get("reset_over_limit"):
        result["warnings"].append(f"reset took {manifest.get('reset_s')} s (> reset_max)")
    if manifest.get("drain") and not manifest["drain"]["drained"]:
        result["warnings"].append(f"drain limit reached, lag left {manifest['drain']['lag_left']}")

    with open(run / "labels.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(events[0].keys()) if events else ["event_id"])
        w.writeheader()
        w.writerows(events)
    (run / "oracle.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return result


def print_summary(r: dict) -> None:
    det = r["detection"]
    mv = r["mixed_version"]
    print(f"run {r['run_id']}")
    print(f"  class: {r['run_class']}   labels: {r['labels']}   affected: {r['affected']}")
    print(f"  counts: {r['counts']}")
    print(f"  affected windows (ms after t_inject): {r['affected_by_label_window']}")
    print(f"  mismatch fields: {r['mismatch_fields']}")
    inc = det["incident"]
    print(f"  detection ({','.join(det['labels']) or 'any'}): first={det['first_point']} ttd_ms={det['ttd_ms']}"
          f" censored={det['censored']}")
    print(f"    signals (ms after t_inject): {det['signals']}")
    print(f"    incident: first={inc['first_point']} ttd_ms={inc['ttd_ms']}   per label: "
          f"{ {k: v['ttd_ms'] if not v['censored'] else 'censored' for k, v in det['by_label'].items()} }")
    if det["unattributed_signals"]:
        print(f"    unattributed signals: {det['unattributed_signals']}")
    print(f"  mixed version: header={mv['header_window_ms']} producer_pods_mixed_ms={mv['producer_pods_mixed_ms']}"
          f" rollout_ms={mv['rollout_ms']} replicasets={mv['producer_replicasets_seen']}")
    print(f"  lag: {r['lag']}   recovery: {r['recovery']}   drain: {r['drain']}")
    for w in r["warnings"]:
        print(f"  WARNING: {w}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: oracle.py results/<run_id>")
    print_summary(analyze(sys.argv[1]))

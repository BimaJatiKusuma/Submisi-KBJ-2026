"""Paper figures from results/analysis/runs.csv (run harness/analyze.py first).

Writes PDF (for the paper) and PNG (for review) to results/analysis/fig/:
    fig1-outcome-by-change      worst message label per run and change type, divergence split by subtype (RQ1)
    fig2-detection-by-change    first observable signal per change type (RQ2)
    fig3-time-to-detect         time to first signal per signal type (RQ2)

    .venv/bin/python harness/figures.py

Colours: categorical slots of the dataviz reference palette in their validated order; every segment also
carries its count and silent failure / "no signal" is hatched, so identity never rests on colour alone.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common import ROOT

ANALYSIS = ROOT / "results" / "analysis"
FIG = ANALYSIS / "fig"

BLUE, ORANGE, AQUA, YELLOW, RED = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e34948"
GREY, INK, INK2, GRID = "#c3c2b7", "#0b0b0b", "#52514e", "#e4e3df"

CHANGES = [
    ("a-rename", "V1a", "rename column"), ("a-drop", "V1a", "drop column"), ("a-type", "V1a", "change type"),
    ("b-rename-field", "V1b", "rename field"), ("b-drop-field", "V1b", "drop field"),
    ("b-add-required", "V1b", "add required field"), ("b-change-type", "V1b", "change type"),
    ("b-change-meaning", "V1b", "change meaning"),
    ("c-rename", "V1c", "rename column"), ("c-drop-written", "V1c", "drop column"),
    ("c-add-notnull", "V1c", "add NOT NULL"), ("c-change-type", "V1c", "narrow type"),
]

# (value in runs.csv, legend label, colour, hatch)
CLASSES = [("div-np", "divergence: never produced", BLUE, None),
           ("div-cf", "divergence: consumption failure", AQUA, None),
           ("div-both", "divergence: both", YELLOW, None),
           ("gagal-diam", "silent failure", ORANGE, "///"), ("tidak-berdampak", "no impact", GREY, None)]
POINTS = [("sr_409", "Schema Registry 409", BLUE, None), ("producer_log", "producer log", ORANGE, None),
          ("db_sink_error", "sink DB error", AQUA, None), ("consumer_log", "consumer log", YELLOW, None),
          ("undetected", "no signal (silent failure)", RED, "///"), ("no-impact", "no impact", GREY, None)]

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8, "axes.edgecolor": INK2, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False,
    "hatch.linewidth": 0.6, "pdf.fonttype": 42,
})


def row_positions() -> tuple[list[float], list[str]]:
    """Rows top to bottom with a gap between change groups."""
    ys, labels, y, prev = [], [], 0.0, None
    for change, group, name in CHANGES:
        if prev and group != prev:
            y += 0.6
        ys.append(-y)
        labels.append(f"{group}  {name}")
        y, prev = y + 1, group
    return ys, labels


def stacked(ax, counts: pd.DataFrame, cats: list[tuple]) -> None:
    """100 % horizontal stacked bars, one per change, with the run count in each segment."""
    ys, labels = row_positions()
    for y, (change, _, _) in zip(ys, CHANGES):
        row = counts.loc[change] if change in counts.index else pd.Series(dtype=float)
        total, left = row.sum(), 0.0
        for key, _, colour, hatch in cats:
            n = int(row.get(key, 0))
            if not n:
                continue
            width = n / total
            ax.barh(y, width, left=left, height=0.72, color=colour, alpha=0.9 if hatch else 0.75,
                    hatch=hatch, edgecolor="white", linewidth=1.0)
            if width > 0.05:
                box = dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85) if hatch else None
                ax.text(left + width / 2, y, str(n), ha="center", va="center", color=INK, fontsize=7.5, bbox=box)
            left += width
        ax.text(1.01, y, f"n={int(total)}", va="center", color=INK2, fontsize=7)
    ax.set_yticks(ys, labels)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def legend(fig, ax, cats: list[tuple], ncol: int) -> None:
    handles = [matplotlib.patches.Patch(facecolor=c, alpha=0.9 if h else 0.75, hatch=h, edgecolor="white", label=l)
               for _, l, c, h in cats]
    ax.legend(handles=handles, ncol=ncol, frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0),
              handlelength=1.4, columnspacing=1.2, fontsize=7.5)


def save(fig, name: str) -> None:
    for ext in ("pdf", "png"):
        fig.savefig(FIG / f"{name}.{ext}", dpi=200, bbox_inches="tight")
    plt.close(fig)


def run_category(df: pd.DataFrame) -> pd.Series:
    """Run class, with divergence split by where events were lost."""
    np_ = df["n_divergensi-tidak-diproduce"] > 0
    cf = df["n_divergensi-gagal-konsumsi"] > 0
    sub = np.where(np_ & cf, "div-both", np.where(np_, "div-np", "div-cf"))
    return df.run_class.where(df.run_class != "divergensi", pd.Series(sub, index=df.index))


def fig1(df: pd.DataFrame) -> None:
    counts = pd.crosstab(df.change, run_category(df))
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    stacked(ax, counts, CLASSES)
    legend(fig, ax, CLASSES, ncol=3)
    ax.set_xlabel("share of runs per change type, by worst message label")
    save(fig, "fig1-outcome-by-change")


def fig2(df: pd.DataFrame) -> None:
    point = df.first_point.where(df.first_point != "tidak-terdeteksi", "undetected")
    point = point.where(df.run_class != "tidak-berdampak", "no-impact")
    counts = pd.crosstab(df.change, point)
    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    stacked(ax, counts, POINTS)
    legend(fig, ax, POINTS, ncol=3)
    ax.set_xlabel("share of runs per change type, by first observable signal")
    save(fig, "fig2-detection-by-change")


def fig3(df: pd.DataFrame) -> None:
    det = df[~df.censored.astype(bool)]
    floor_s = 0.01
    rows = [(k, l) for k, l, _, _ in POINTS if k in set(det.first_point)]
    fig, ax = plt.subplots(figsize=(6.5, 2.2))
    rng = np.random.default_rng(20261104)
    for i, (key, label) in enumerate(rows):
        t = det[det.first_point == key].ttd_ms.to_numpy() / 1000
        y = -i + rng.uniform(-0.18, 0.18, len(t))
        ax.scatter(np.maximum(t, floor_s), y, s=12, color=BLUE, alpha=0.55, linewidths=0)
        med = np.median(t)
        ax.plot([max(med, floor_s)] * 2, [-i - 0.3, -i + 0.3], color=INK, linewidth=1.2)
        shown = f"{med * 1000:.0f} ms" if med < 1 else f"{med:.1f} s"
        ax.text(1100, -i, f"n={len(t)}, median {shown}", va="center", color=INK2, fontsize=7)
    ax.set_yticks([-i for i in range(len(rows))], [l for _, l in rows])
    ax.set_xscale("log")
    ax.set_xlim(floor_s * 0.7, 1000)
    ax.set_xticks([0.01, 0.1, 1, 10, 100, 1000], ["≤0.01", "0.1", "1", "10", "100", "1000"])
    ax.axvline(180, color=GREY, linewidth=0.8, linestyle="--")
    ax.text(180, 0.55, "deploy gap 180 s", color=INK2, fontsize=7, ha="center")
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_xlabel("time to first signal after injection (s, log scale; dot = run, bar = median)")
    save(fig, "fig3-time-to-detect")


def main() -> None:
    df = pd.read_csv(ANALYSIS / "runs.csv")
    FIG.mkdir(exist_ok=True)
    fig1(df)
    fig2(df)
    fig3(df)
    print(f"figures -> {FIG}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Publication-Grade Visualization for Campaign 4: Workload Robustness & Sequence Invariance
Analyzes 5 Factorial Protocols across MOT20 Sequence Permutations:
- default (MOT20-01 -> 02 -> 03 -> 05)
- reverse (MOT20-05 -> 03 -> 02 -> 01)
- random  (Deterministic shuffled frames, seeds 42/43)

Also plots 100ms time-series recovery, CPU, and flat RAM footprint across all 5 protocols
under the worst-case reverse crowd-density burst on 4G LTE (20 Mbps, 15ms RTT).

Designed at exact 1:1 IEEE full-page width (7.04 in) so every label renders at >= 9.0 pt
(>= 90% of the 10 pt IEEE paragraph font) without downscaling.
"""

import argparse
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from paths import DEFAULT_FIGURES_DIR, resolve_data_file, resolve_timeseries_file

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "font.size": 9.5,
    "axes.labelsize": 9.6,
    "axes.titlesize": 10.0,
    "xtick.labelsize": 9.1,
    "ytick.labelsize": 9.2,
    "legend.fontsize": 9.0,
    "axes.grid": True,
    "grid.alpha": 0.35,
    "grid.linestyle": "--",
})

PROTO_ORDER = ["MQTT_JSON", "MQTT_PROTO", "REST_JSON", "REST_PROTO", "GRPC_PROTO"]
SEQ_ORDER = ["default", "random", "reverse"]
SEQ_LABELS = {
    "default": "Default\n(~116k BL)",
    "random": "Random\n(~256k BL)",
    "reverse": "Reverse\n(~344k BL)",
}

PROTO_COLORS = {
    "MQTT_JSON": "#e41a1c",
    "MQTT_PROTO": "#ff7f00",
    "REST_JSON": "#984ea3",
    "REST_PROTO": "#4daf4a",
    "GRPC_PROTO": "#377eb8",
}

PROTO_LABELS = {
    "MQTT_JSON": "MQTT v5 (JSON)",
    "MQTT_PROTO": "MQTT v5 (Protobuf)",
    "REST_JSON": "HTTP/1.1 REST (JSON)",
    "REST_PROTO": "HTTP/1.1 REST (Protobuf)",
    "GRPC_PROTO": "gRPC HTTP/2 (Protobuf)",
}


def plot_robustness_5way(data_dir=None, figures_dir=DEFAULT_FIGURES_DIR):
    csv_path = resolve_data_file("results_matrix_workload_robustness.csv", data_dir=data_dir)
    if not csv_path or not os.path.exists(csv_path):
        raise FileNotFoundError("Missing results_matrix_workload_robustness.csv")

    df = pd.read_csv(csv_path)
    os.makedirs(figures_dir, exist_ok=True)

    fig, axes = plt.subplots(2, 2, figsize=(7.04, 5.65), dpi=300)
    x = np.arange(len(SEQ_ORDER))
    width = 0.165
    x_labels = [SEQ_LABELS[s] for s in SEQ_ORDER]
    handles_shared, labels_shared = [], []

    # Panel (a): Drain Throughput (rows/s ± SD)
    ax = axes[0, 0]
    for idx, proto in enumerate(PROTO_ORDER):
        means, stds = [], []
        for seq in SEQ_ORDER:
            r = df[(df["protocol"] == proto) & (df["sequence_order"] == seq)].iloc[0]
            means.append(float(r["drain_throughput_rows_per_s_mean"]) / 1000.0)
            stds.append(float(r["drain_throughput_rows_per_s_std"]) / 1000.0)
        pos = x + (idx - 2.0) * width
        bars = ax.bar(
            pos, means, width, yerr=stds, capsize=2.0,
            color=PROTO_COLORS[proto], edgecolor="black", linewidth=0.55,
            error_kw={"elinewidth": 0.9, "ecolor": "#111111"},
            label=PROTO_LABELS[proto],
        )
        handles_shared.append(bars)
        labels_shared.append(PROTO_LABELS[proto])
        for b, m, sd in zip(bars, means, stds):
            ax.text(b.get_x() + b.get_width() / 2.0, m + sd + 0.5, f"{m:.1f}k",
                    ha="center", va="bottom", fontsize=9.0, fontweight="bold", rotation=90)

    ax.set_xticks(x)
    ax.set_xticklabels(x_labels, fontweight="bold")
    ax.set_ylabel("Drain Rate ($10^3$ rows/s)", fontweight="bold")
    ax.set_ylim(0, 26.5)
    ax.set_title("(a) Drain Rate Across Sequences", fontweight="bold", pad=5)

    # Panel (b): Recovery Latency (s ± SD)
    ax = axes[0, 1]
    for idx, proto in enumerate(PROTO_ORDER):
        means, stds = [], []
        for seq in SEQ_ORDER:
            r = df[(df["protocol"] == proto) & (df["sequence_order"] == seq)].iloc[0]
            means.append(float(r["recovery_latency_s_mean"]))
            stds.append(float(r["recovery_latency_s_std"]))
        pos = x + (idx - 2.0) * width
        bars = ax.bar(
            pos, means, width, yerr=stds, capsize=2.0,
            color=PROTO_COLORS[proto], edgecolor="black", linewidth=0.55,
            error_kw={"elinewidth": 0.9, "ecolor": "#111111"},
        )
        for b, m, sd in zip(bars, means, stds):
            ax.text(b.get_x() + b.get_width() / 2.0, m + sd + 1.2, f"{m:.1f}s",
                    ha="center", va="bottom", fontsize=9.0, fontweight="bold", rotation=90)

    cap_line = ax.axhline(60.0, color="#dc2626", linestyle="--", linewidth=1.3, label="60s P3 Limit")
    ax.set_xticks(x)
    ax.set_xticklabels(x_labels, fontweight="bold")
    ax.set_ylabel("Recovery Latency $T_{\\mathrm{rec}}$ (s)", fontweight="bold")
    ax.set_ylim(0, 74.0)
    ax.set_title("(b) Latency vs. Backlog Depth", fontweight="bold", pad=5)
    ax.legend(handles=[cap_line], loc="upper left", frameon=True, framealpha=0.95, fontsize=9.0, borderpad=0.25)

    # Panel (c): Wire Bytes per Record
    ax = axes[1, 0]
    for idx, proto in enumerate(PROTO_ORDER):
        means, stds = [], []
        for seq in SEQ_ORDER:
            r = df[(df["protocol"] == proto) & (df["sequence_order"] == seq)].iloc[0]
            means.append(float(r["bytes_per_row_wire_mean"]))
            stds.append(float(r["bytes_per_row_wire_std"]))
        pos = x + (idx - 2.0) * width
        bars = ax.bar(
            pos, means, width, yerr=stds, capsize=2.0,
            color=PROTO_COLORS[proto], edgecolor="black", linewidth=0.55,
            error_kw={"elinewidth": 0.9, "ecolor": "#111111"},
        )
        for b, m in zip(bars, means):
            ax.text(b.get_x() + b.get_width() / 2.0, m + 3.5, f"{m:.0f}B",
                    ha="center", va="bottom", fontsize=9.0, fontweight="bold", rotation=90)

    ax.set_xticks(x)
    ax.set_xticklabels(x_labels, fontweight="bold")
    ax.set_ylabel("Wire Bytes / Row (B)", fontweight="bold")
    ax.set_ylim(0, 220)
    ax.set_title("(c) Per-Row Wire Footprint", fontweight="bold", pad=5)

    # Panel (d): Process Peak RSS Memory (MB)
    ax = axes[1, 1]
    for idx, proto in enumerate(PROTO_ORDER):
        means, stds = [], []
        for seq in SEQ_ORDER:
            r = df[(df["protocol"] == proto) & (df["sequence_order"] == seq)].iloc[0]
            means.append(float(r["peak_ram_mb_mean"]))
            stds.append(float(r["peak_ram_mb_std"]))
        pos = x + (idx - 2.0) * width
        bars = ax.bar(
            pos, means, width, yerr=stds, capsize=2.0,
            color=PROTO_COLORS[proto], edgecolor="black", linewidth=0.55,
            error_kw={"elinewidth": 0.9, "ecolor": "#111111"},
        )
        for b, m in zip(bars, means):
            ax.text(b.get_x() + b.get_width() / 2.0, m + 0.7, f"{m:.1f}",
                    ha="center", va="bottom", fontsize=9.0, fontweight="bold", rotation=90)

    ax.set_xticks(x)
    ax.set_xticklabels(x_labels, fontweight="bold")
    ax.set_ylabel("Peak RSS Memory (MB)", fontweight="bold")
    ax.set_ylim(0, 38.0)
    ax.set_title("(d) Flat $\\mathcal{O}(B)$ Memory (<5% Cap)", fontweight="bold", pad=5)

    fig.legend(
        handles_shared,
        labels_shared,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.996),
        ncol=3,
        frameon=True,
        framealpha=0.95,
        fontsize=9.1,
        columnspacing=1.0,
        handlelength=1.4,
        borderpad=0.35,
        labelspacing=0.25,
    )

    plt.tight_layout(rect=[0.0, 0.0, 1.0, 0.89], h_pad=0.95, w_pad=0.95)
    out_file = os.path.join(figures_dir, "fig_workload_robustness_5way.png")
    plt.savefig(out_file, dpi=300, facecolor="#ffffff")
    plt.close()
    print(f"[plotter] Saved {out_file}")


def plot_100ms_reverse_burst_5way(data_dir=None, figures_dir=DEFAULT_FIGURES_DIR):
    """
    Plots 100ms high-frequency telemetry (pending backlog, CPU %, RSS RAM MB)
    across all 5 protocols on 4G LTE during the worst-case 'reverse' crowd burst (~344k backlog).
    """
    os.makedirs(figures_dir, exist_ok=True)
    # Exact 1:1 IEEE full-width (7.04 in)
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(7.04, 5.15), sharex=True, dpi=300)

    handles_shared, labels_shared = [], []
    loaded_any = False
    for proto in PROTO_ORDER:
        ts_path = resolve_timeseries_file(f"timeseries_{proto}_b500_reverse_t1.csv", data_dir=data_dir)
        if not ts_path or not os.path.exists(ts_path):
            continue
        df = pd.read_csv(ts_path)
        loaded_any = True
        ls = "--" if "JSON" in proto else "-"
        lw = 1.8 if "PROTO" in proto else 1.5
        (l1,) = ax1.plot(df["elapsed_s"], df["pending_rows"] / 1000.0, linestyle=ls, linewidth=lw,
                         color=PROTO_COLORS[proto], label=PROTO_LABELS[proto])
        ax2.plot(df["elapsed_s"], df["cpu_pct"], linestyle=ls, linewidth=1.2, alpha=0.9, color=PROTO_COLORS[proto])
        ax3.plot(df["elapsed_s"], df["ram_mb"], linestyle=ls, linewidth=1.5, color=PROTO_COLORS[proto])
        handles_shared.append(l1)
        labels_shared.append(PROTO_LABELS[proto])

    if not loaded_any:
        print("[plotter] No reverse timeseries files found; skipping fig_workload_100ms_cpu_ram_5way.png")
        plt.close()
        return

    for ax in (ax1, ax2, ax3):
        ax.axvspan(0, 40, color="#e8f5e9", alpha=0.45)
        ax.axvspan(40, 100, color="#ffebee", alpha=0.45)
        ax.axvspan(100, 160, color="#e3f2fd", alpha=0.45)
        ax.axvline(40, color="#c62828", linestyle="--", lw=1.0)
        ax.axvline(100, color="#1565c0", linestyle="--", lw=1.0)
        ax.set_xlim(0, 160)

    ax1.set_ylabel("PENDING ($10^3$ rows)", fontweight="bold")
    ax1.set_ylim(0, 430)
    ax1.set_yticks([0, 100, 200, 300, 400])
    ax1.set_title("(a) SQLite Backlog Trajectory: 40s Normal → 60s Blackout → 60s Recovery", fontweight="bold", pad=4)
    ax1.text(20, 250, "Phase 1:\nNormal (40s)", ha="center", va="center", fontsize=9.1, fontweight="bold", color="#166534")
    ax1.text(63, 315, "Phase 2:\nBlackout (60s)", ha="center", va="center", fontsize=9.1, fontweight="bold", color="#991b1b")
    ax1.text(136, 315, "Phase 3:\nRecovery (60s)", ha="center", va="center", fontsize=9.1, fontweight="bold", color="#1e40af")

    ax2.set_ylabel("Edge CPU (%)", fontweight="bold")
    ax2.set_ylim(0, 60)
    ax2.set_yticks([0, 20, 40, 60])
    ax2.set_title("(b) 100 ms Edge CPU Profile (1.0 vCPU Capped on Core 14)", fontweight="bold", pad=4)

    ax3.set_ylabel("RSS RAM (MB)", fontweight="bold")
    ax3.set_xlabel("Experiment Elapsed Time (s)", fontweight="bold")
    ax3.set_ylim(0, 32)
    ax3.set_yticks([0, 10, 20, 30])
    ax3.set_title("(c) Flat $\\mathcal{O}(B)$ Memory Footprint (<25 MB of 512 MB Limit)", fontweight="bold", pad=4)

    fig.legend(
        handles_shared,
        labels_shared,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.996),
        ncol=3,
        frameon=True,
        framealpha=0.95,
        fontsize=9.1,
        columnspacing=1.0,
        handlelength=1.8,
        borderpad=0.35,
        labelspacing=0.25,
    )

    plt.tight_layout(rect=[0.0, 0.0, 1.0, 0.885], h_pad=0.75)
    out_file = os.path.join(figures_dir, "fig_workload_100ms_cpu_ram_5way.png")
    plt.savefig(out_file, dpi=300, facecolor="#ffffff")
    plt.close()
    print(f"[plotter] Saved {out_file}")


def main():
    parser = argparse.ArgumentParser(description="Plot Campaign 4 workload robustness & 100ms reverse burst.")
    parser.add_argument("--data-dir", type=str, default=None, help="Directory containing robustness CSV and timeseries/")
    parser.add_argument("--figures-dir", type=str, default=DEFAULT_FIGURES_DIR, help="Output directory for figures")
    args = parser.parse_args()
    plot_robustness_5way(data_dir=args.data_dir, figures_dir=args.figures_dir)
    plot_100ms_reverse_burst_5way(data_dir=args.data_dir, figures_dir=args.figures_dir)


if __name__ == "__main__":
    main()

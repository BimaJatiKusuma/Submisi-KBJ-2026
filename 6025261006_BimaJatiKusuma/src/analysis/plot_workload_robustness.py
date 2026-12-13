#!/usr/bin/env python3
"""
Publication-Grade Visualization for Campaign 4: Workload Robustness & Sequence Invariance
Analyzes 5 Factorial Protocols across MOT20 Sequence Permutations:
- default (MOT20-01 -> 02 -> 03 -> 05)
- reverse (MOT20-05 -> 03 -> 02 -> 01)
- random  (Deterministic shuffled frames, seeds 42/43)

Also plots 100ms time-series recovery, CPU, and flat RAM footprint across all 5 protocols
under the worst-case reverse crowd-density burst on 4G LTE (20 Mbps, 15ms RTT).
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
    "font.size": 10,
    "axes.labelsize": 10.5,
    "axes.titlesize": 11.5,
    "xtick.labelsize": 9.5,
    "ytick.labelsize": 9.5,
    "legend.fontsize": 8.2,
    "figure.titlesize": 13,
    "axes.grid": True,
    "grid.alpha": 0.35,
    "grid.linestyle": "--",
})

PROTO_ORDER = ["MQTT_JSON", "MQTT_PROTO", "REST_JSON", "REST_PROTO", "GRPC_PROTO"]
SEQ_ORDER = ["default", "random", "reverse"]
SEQ_LABELS = {
    "default": "Default\n(01→02→03→05\n~116k backlog)",
    "random": "Random Shuffle\n(Mixed Density\n~256k backlog)",
    "reverse": "Reverse Burst\n(05→03→02→01\n~344k backlog)",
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

    fig, axes = plt.subplots(2, 2, figsize=(14.5, 10.2), dpi=300)
    x = np.arange(len(SEQ_ORDER))
    width = 0.155
    x_labels = [SEQ_LABELS[s] for s in SEQ_ORDER]

    # Panel (a): Drain Throughput (rows/s ± SD) across sequence orders
    ax = axes[0, 0]
    for idx, proto in enumerate(PROTO_ORDER):
        means, stds = [], []
        for seq in SEQ_ORDER:
            r = df[(df["protocol"] == proto) & (df["sequence_order"] == seq)].iloc[0]
            means.append(float(r["drain_throughput_rows_per_s_mean"]) / 1000.0)
            stds.append(float(r["drain_throughput_rows_per_s_std"]) / 1000.0)
        pos = x + (idx - 2.0) * width
        bars = ax.bar(
            pos, means, width, yerr=stds, capsize=2.5,
            color=PROTO_COLORS[proto], edgecolor="black", linewidth=0.6,
            error_kw={"elinewidth": 1.1, "ecolor": "#111111"},
            label=PROTO_LABELS[proto],
        )
        for b, m, sd in zip(bars, means, stds):
            ax.text(b.get_x() + b.get_width() / 2.0, m + sd + 0.35, f"{m:.1f}k", ha="center", va="bottom", fontsize=7.0, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(x_labels, fontweight="bold")
    ax.set_ylabel("Drain Throughput ($10^3$ rows/s)", fontweight="bold")
    ax.set_ylim(0, 24.5)
    ax.set_title("(a) Synchronization Drain Rate Invariance Across MOT20 Permutations", fontweight="bold")
    ax.legend(loc="upper left", ncol=2, frameon=True, framealpha=0.95, fontsize=7.8)

    # Panel (b): Recovery Latency (s ± SD) across sequence orders
    ax = axes[0, 1]
    for idx, proto in enumerate(PROTO_ORDER):
        means, stds = [], []
        for seq in SEQ_ORDER:
            r = df[(df["protocol"] == proto) & (df["sequence_order"] == seq)].iloc[0]
            means.append(float(r["recovery_latency_s_mean"]))
            stds.append(float(r["recovery_latency_s_std"]))
        pos = x + (idx - 2.0) * width
        bars = ax.bar(
            pos, means, width, yerr=stds, capsize=2.5,
            color=PROTO_COLORS[proto], edgecolor="black", linewidth=0.6,
            error_kw={"elinewidth": 1.1, "ecolor": "#111111"},
            label=PROTO_LABELS[proto],
        )
        for b, m, sd in zip(bars, means, stds):
            ax.text(b.get_x() + b.get_width() / 2.0, m + sd + 0.9, f"{m:.1f}s", ha="center", va="bottom", fontsize=7.0, fontweight="bold")

    ax.axhline(60.0, color="#dc2626", linestyle="--", linewidth=1.4, label="60s Phase-3 Window Limit (100% Success)")
    ax.set_xticks(x)
    ax.set_xticklabels(x_labels, fontweight="bold")
    ax.set_ylabel("Recovery Latency $T_{rec}$ (seconds)", fontweight="bold")
    ax.set_ylim(0, 68.0)
    ax.set_title("(b) Recovery Latency vs. Crowd Backlog Depth (4G LTE, B=500)", fontweight="bold")
    ax.legend(loc="upper left", ncol=2, frameon=True, framealpha=0.95, fontsize=7.6)

    # Panel (c): Wire Bytes per Record Invariance (B/row)
    ax = axes[1, 0]
    for idx, proto in enumerate(PROTO_ORDER):
        means, stds = [], []
        for seq in SEQ_ORDER:
            r = df[(df["protocol"] == proto) & (df["sequence_order"] == seq)].iloc[0]
            means.append(float(r["bytes_per_row_wire_mean"]))
            stds.append(float(r["bytes_per_row_wire_std"]))
        pos = x + (idx - 2.0) * width
        bars = ax.bar(
            pos, means, width, yerr=stds, capsize=2.5,
            color=PROTO_COLORS[proto], edgecolor="black", linewidth=0.6,
            error_kw={"elinewidth": 1.1, "ecolor": "#111111"},
            label=PROTO_LABELS[proto],
        )
        for b, m in zip(bars, means):
            ax.text(b.get_x() + b.get_width() / 2.0, m + 2.5, f"{m:.0f}B", ha="center", va="bottom", fontsize=7.2, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(x_labels, fontweight="bold")
    ax.set_ylabel("Physical Wire Footprint per Row (Bytes)", fontweight="bold")
    ax.set_ylim(0, 205)
    ax.set_title("(c) Per-Record Wire Footprint Invariance Across Crowd Densities", fontweight="bold")
    ax.legend(loc="upper right", ncol=2, frameon=True, framealpha=0.95, fontsize=7.6)

    # Panel (d): Process Peak RSS Memory (MB) Boundedness (<5% of 512MB)
    ax = axes[1, 1]
    for idx, proto in enumerate(PROTO_ORDER):
        means, stds = [], []
        for seq in SEQ_ORDER:
            r = df[(df["protocol"] == proto) & (df["sequence_order"] == seq)].iloc[0]
            means.append(float(r["peak_ram_mb_mean"]))
            stds.append(float(r["peak_ram_mb_std"]))
        pos = x + (idx - 2.0) * width
        bars = ax.bar(
            pos, means, width, yerr=stds, capsize=2.5,
            color=PROTO_COLORS[proto], edgecolor="black", linewidth=0.6,
            error_kw={"elinewidth": 1.1, "ecolor": "#111111"},
            label=PROTO_LABELS[proto],
        )
        for b, m in zip(bars, means):
            ax.text(b.get_x() + b.get_width() / 2.0, m + 0.5, f"{m:.1f}", ha="center", va="bottom", fontsize=6.9, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(x_labels, fontweight="bold")
    ax.set_ylabel("Process Peak RSS Memory (MB)", fontweight="bold")
    ax.set_ylim(0, 34.0)
    ax.set_title("(d) Flat $\\mathcal{O}(B)$ Memory Footprint (<5% of 512 MB Limit)", fontweight="bold")
    ax.legend(loc="upper right", ncol=2, frameon=True, framealpha=0.95, fontsize=7.6)

    plt.suptitle("Campaign 4: MOT20 Crowd-Density Sequence Permutation Robustness (4G LTE, B=500, N=2)", fontweight="bold", y=0.995)
    plt.tight_layout(rect=[0, 0, 1, 0.97])
    out_file = os.path.join(figures_dir, "fig_workload_robustness_5way.png")
    plt.savefig(out_file, dpi=300)
    plt.close()
    print(f"[plotter] Saved {out_file}")


def plot_100ms_reverse_burst_5way(data_dir=None, figures_dir=DEFAULT_FIGURES_DIR):
    """
    Plots 100ms high-frequency telemetry (pending backlog, CPU %, RSS RAM MB)
    across all 5 protocols on 4G LTE during the worst-case 'reverse' crowd burst (~344k backlog).
    """
    os.makedirs(figures_dir, exist_ok=True)
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(12.5, 9.8), sharex=True, dpi=300)

    loaded_any = False
    for proto in PROTO_ORDER:
        ts_path = resolve_timeseries_file(f"timeseries_{proto}_b500_reverse_t1.csv", data_dir=data_dir)
        if not ts_path or not os.path.exists(ts_path):
            continue
        df = pd.read_csv(ts_path)
        loaded_any = True
        ls = "--" if "JSON" in proto else "-"
        lw = 2.0 if "PROTO" in proto else 1.7
        ax1.plot(df["elapsed_s"], df["pending_rows"] / 1000.0, linestyle=ls, linewidth=lw, color=PROTO_COLORS[proto], label=PROTO_LABELS[proto])
        ax2.plot(df["elapsed_s"], df["cpu_pct"], linestyle=ls, linewidth=1.3, alpha=0.9, color=PROTO_COLORS[proto], label=PROTO_LABELS[proto])
        ax3.plot(df["elapsed_s"], df["ram_mb"], linestyle=ls, linewidth=1.6, color=PROTO_COLORS[proto], label=PROTO_LABELS[proto])

    if not loaded_any:
        print("[plotter] No reverse timeseries files found; skipping fig_workload_100ms_cpu_ram_5way.png")
        plt.close()
        return

    for ax in (ax1, ax2, ax3):
        ax.axvspan(0, 40, color="#e8f5e9", alpha=0.45)
        ax.axvspan(40, 100, color="#ffebee", alpha=0.45)
        ax.axvspan(100, 160, color="#e3f2fd", alpha=0.45)
        ax.axvline(40, color="#c62828", linestyle="--", lw=1.1)
        ax.axvline(100, color="#1565c0", linestyle="--", lw=1.1)
        ax.set_xlim(0, 160)

    ax1.set_ylabel("PENDING Queue ($10^3$ rows)", fontweight="bold")
    ax1.set_ylim(0, 445)
    ax1.set_title("(a) SQLite Backlog Trajectory: 40s Normal → 60s Blackout → 60s Recovery (~344k Peak Backlog)", fontweight="bold")
    ax1.legend(loc="upper left", ncol=3, frameon=True, framealpha=0.95, fontsize=8.2)
    ax1.text(20, 265, "Phase 1:\nNormal (40s)", ha="center", fontsize=8.5, fontweight="bold", color="#166534")
    ax1.text(70, 265, "Phase 2:\n100% Blackout (60s)", ha="center", fontsize=8.5, fontweight="bold", color="#991b1b")
    ax1.text(130, 265, "Phase 3:\nRecovery Drain (60s)", ha="center", fontsize=8.5, fontweight="bold", color="#1e40af")

    ax2.set_ylabel("Edge Container CPU (%)", fontweight="bold")
    ax2.set_ylim(0, 62)
    ax2.set_title("(b) High-Frequency 100ms Edge CPU Utilization Profile (1.0 vCPU Capped on Core 14)", fontweight="bold")
    ax2.legend(loc="upper left", ncol=3, frameon=True, framealpha=0.95, fontsize=8.0)

    ax3.set_ylabel("Process RSS RAM (MB)", fontweight="bold")
    ax3.set_xlabel("Experiment Elapsed Time (seconds)", fontweight="bold")
    ax3.set_ylim(0, 32)
    ax3.set_title("(c) Flat $\\mathcal{O}(B)$ Memory Footprint Across All Phases (<25 MB out of 512 MB Limit)", fontweight="bold")

    plt.suptitle("5-Protocol 100ms Telemetry Under Worst-Case Reverse Crowd Burst (4G LTE, B=500, Trial 1)", fontweight="bold", y=0.995)
    plt.tight_layout(rect=[0, 0, 1, 0.97])
    out_file = os.path.join(figures_dir, "fig_workload_100ms_cpu_ram_5way.png")
    plt.savefig(out_file, dpi=300)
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

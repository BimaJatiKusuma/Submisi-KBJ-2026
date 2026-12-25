#!/usr/bin/env python3
"""
Publication-Grade Visualization for Campaign 1: Batch Size Calibration & Ablation
Analyzes 5 Protocols across Batch Sizes {100, 500, 1000, 2000} in both LAN and WAN regimes.

Designed at exact 1:1 IEEE full-page width (7.04 in) so every label renders at >= 9.0 pt
(>= 90% of the 10 pt IEEE paragraph font) without downscaling.
"""

import argparse
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from paths import DEFAULT_FIGURES_DIR, resolve_data_file

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "font.size": 9.5,
    "axes.labelsize": 9.8,
    "axes.titlesize": 10.2,
    "xtick.labelsize": 9.2,
    "ytick.labelsize": 9.2,
    "legend.fontsize": 9.0,
    "axes.grid": True,
    "grid.alpha": 0.35,
    "grid.linestyle": "--",
})

PROTO_COLORS = {
    "MQTT_JSON": "#e41a1c",   # Red
    "MQTT_PROTO": "#ff7f00",  # Orange
    "REST_JSON": "#984ea3",   # Purple
    "REST_PROTO": "#4daf4a",  # Green
    "GRPC_PROTO": "#377eb8",  # Blue
}

PROTO_LABELS = {
    "MQTT_JSON": "MQTT v5 (JSON)",
    "MQTT_PROTO": "MQTT v5 (Protobuf)",
    "REST_JSON": "HTTP/1.1 REST (JSON)",
    "REST_PROTO": "HTTP/1.1 REST (Protobuf)",
    "GRPC_PROTO": "gRPC HTTP/2 (Protobuf)",
}

PROTO_MARKERS = {
    "MQTT_JSON": "o",
    "MQTT_PROTO": "s",
    "REST_JSON": "^",
    "REST_PROTO": "v",
    "GRPC_PROTO": "D",
}


def generate_batch_ablation_figures(data_dir=None, figures_dir=DEFAULT_FIGURES_DIR):
    lan_path = resolve_data_file("results_matrix_batch_sensitivity_lan.csv", data_dir=data_dir)
    wan_path = resolve_data_file("results_matrix_batch_sensitivity_wan.csv", data_dir=data_dir)

    if not lan_path or not wan_path:
        print("[plotter] Batch sensitivity CSV files not found!", file=sys.stderr)
        sys.exit(1)

    df_lan = pd.read_csv(lan_path)
    df_wan = pd.read_csv(wan_path)

    os.makedirs(figures_dir, exist_ok=True)

    # Exact 1:1 IEEE full-width (7.04 in)
    fig, axes = plt.subplots(2, 2, figsize=(7.04, 4.95), dpi=300)

    handles_shared, labels_shared = [], []

    # Panel (a): LAN Recovery Latency
    ax = axes[0, 0]
    for proto in PROTO_LABELS.keys():
        sub = df_lan[df_lan["protocol"] == proto].sort_values("batch_size")
        (line,) = ax.plot(
            sub["batch_size"], sub["recovery_latency_s_mean"],
            marker=PROTO_MARKERS[proto], color=PROTO_COLORS[proto],
            lw=1.7, ms=4.8, label=PROTO_LABELS[proto],
        )
        handles_shared.append(line)
        labels_shared.append(PROTO_LABELS[proto])
    knee_line = ax.axvline(500, color="#444444", linestyle=":", lw=1.5, label="Pareto Knee ($B=500$)")
    handles_shared.append(knee_line)
    labels_shared.append("Pareto Knee ($B=500$)")

    ax.set_title("(a) Recovery Latency (LAN, 0 ms)", fontweight="bold", pad=5)
    ax.set_xlabel("Batch Size $B$ (rows/batch)")
    ax.set_ylabel("Recovery Latency $T_{\\mathrm{rec}}$ (s)")
    ax.set_xticks([100, 500, 1000, 2000])

    # Panel (b): WAN Recovery Latency
    ax = axes[0, 1]
    for proto in PROTO_LABELS.keys():
        sub = df_wan[df_wan["protocol"] == proto].sort_values("batch_size")
        ax.plot(
            sub["batch_size"], sub["recovery_latency_s_mean"],
            marker=PROTO_MARKERS[proto], color=PROTO_COLORS[proto],
            lw=1.7, ms=4.8,
        )
    ax.axvline(500, color="#444444", linestyle=":", lw=1.5)
    ax.set_title("(b) Recovery Latency (4G, 20M / 15ms)", fontweight="bold", pad=5)
    ax.set_xlabel("Batch Size $B$ (rows/batch)")
    ax.set_ylabel("Recovery Latency $T_{\\mathrm{rec}}$ (s)")
    ax.set_xticks([100, 500, 1000, 2000])

    # Panel (c): Drain Throughput Comparison (WAN)
    ax = axes[1, 0]
    for proto in PROTO_LABELS.keys():
        sub = df_wan[df_wan["protocol"] == proto].sort_values("batch_size")
        ax.plot(
            sub["batch_size"], sub["drain_throughput_rows_per_s_mean"] / 1000.0,
            marker=PROTO_MARKERS[proto], color=PROTO_COLORS[proto],
            lw=1.7, ms=4.8,
        )
    ax.axvline(500, color="#444444", linestyle=":", lw=1.5)
    ax.set_title("(c) 4G WAN Drain Throughput", fontweight="bold", pad=5)
    ax.set_xlabel("Batch Size $B$ (rows/batch)")
    ax.set_ylabel("Drain Throughput ($10^3$ rows/s)")
    ax.set_xticks([100, 500, 1000, 2000])

    # Panel (d): Edge CPU Utilization (LAN vs WAN)
    ax = axes[1, 1]
    lan_avg_cpu = df_lan.groupby("batch_size")["peak_cpu_pct_mean"].mean()
    wan_avg_cpu = df_wan.groupby("batch_size")["peak_cpu_pct_mean"].mean()

    ax.plot(lan_avg_cpu.index, lan_avg_cpu.values, "o--", color="#b2182b", lw=1.9, ms=5.5, label="LAN Mean Peak CPU")
    ax.plot(wan_avg_cpu.index, wan_avg_cpu.values, "s--", color="#2166ac", lw=1.9, ms=5.5, label="4G Mean Peak CPU")

    for proto in PROTO_LABELS.keys():
        sub = df_lan[df_lan["protocol"] == proto].sort_values("batch_size")
        ax.plot(sub["batch_size"], sub["peak_cpu_pct_mean"], color=PROTO_COLORS[proto], alpha=0.35, lw=1.0)

    ax.axvline(500, color="#444444", linestyle=":", lw=1.5)
    ax.axhline(100, color="red", linestyle="-.", lw=1.0, alpha=0.75, label="100% Core Cap")
    ax.set_title("(d) Edge Peak CPU vs. Batch Size", fontweight="bold", pad=5)
    ax.set_xlabel("Batch Size $B$ (rows/batch)")
    ax.set_ylabel("Peak CPU Utilization (%)")
    ax.set_xticks([100, 500, 1000, 2000])
    ax.set_ylim(20, 106)
    ax.legend(loc="center right", frameon=True, framealpha=0.94, fontsize=9.0,
              handlelength=1.8, borderpad=0.3, labelspacing=0.25)

    fig.legend(
        handles_shared,
        labels_shared,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.995),
        ncol=3,
        frameon=True,
        framealpha=0.95,
        fontsize=9.1,
        columnspacing=1.0,
        handlelength=1.8,
        borderpad=0.35,
        labelspacing=0.25,
    )

    plt.tight_layout(rect=[0.0, 0.0, 1.0, 0.875], h_pad=1.0, w_pad=1.1)
    out_file = os.path.join(figures_dir, "fig_batch_ablation_5way.png")
    plt.savefig(out_file, dpi=300, facecolor="#ffffff")
    plt.close()
    print(f"Generated {out_file} successfully (300 DPI).")


def main():
    parser = argparse.ArgumentParser(description="Plot Campaign 1 batch size ablation figure.")
    parser.add_argument("--data-dir", type=str, default=None, help="Directory containing batch sensitivity CSVs")
    parser.add_argument("--figures-dir", type=str, default=DEFAULT_FIGURES_DIR, help="Output directory for figures")
    args = parser.parse_args()
    generate_batch_ablation_figures(data_dir=args.data_dir, figures_dir=args.figures_dir)


if __name__ == "__main__":
    main()

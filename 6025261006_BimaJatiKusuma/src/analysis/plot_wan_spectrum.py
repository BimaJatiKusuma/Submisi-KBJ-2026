#!/usr/bin/env python3
"""
Publication-Grade Visualization for Campaign 3: WAN Spectrum & Dual-Regime Bottleneck Shift
Compares 5 Factorial Protocols (B=500) across:
- LAN Baseline (Uncapped, <1ms RTT) -> results_matrix_lan_main.csv
- 4G/LTE Backhaul (20 Mbps, 15ms RTT) -> results_matrix_wan_4g.csv
- Degraded 3G (10 Mbps, 30ms RTT) -> results_matrix_wan_3g.csv
- Harsh Satellite/LEO (5 Mbps, 60ms RTT) -> results_matrix_wan_sat.csv

Also plots 100ms queue divergence dynamics on 5 Mbps Satellite from t3 timeseries logs.

Designed at exact 1:1 IEEE full-page width (7.04 in) so every label renders at >= 9.0 pt
(>= 90% of the 10 pt IEEE paragraph font) without downscaling.
"""

import argparse
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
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
    "xtick.labelsize": 9.0,
    "ytick.labelsize": 9.2,
    "legend.fontsize": 9.0,
    "axes.grid": True,
    "grid.alpha": 0.35,
    "grid.linestyle": "--",
})

PROTO_ORDER = ["MQTT_JSON", "MQTT_PROTO", "REST_JSON", "REST_PROTO", "GRPC_PROTO"]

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

# Verified Phase-1+2 synced rows before Phase 3 start (t=0..180s, default MOT20 60s/120s/120s)
SYNCED_BEFORE_P3_DEFAULT = 90850.0
P3_WINDOW_S = 120.0
P3_ARRIVAL_RATE_DEFAULT = (1021531.0 - 383800.0) / P3_WINDOW_S  # ~5,314.4 rows/s live injection in t=180..300s


def load_regime(filename, name, data_dir=None):
    path = resolve_data_file(filename, data_dir=data_dir)
    if not path or not os.path.exists(path):
        raise FileNotFoundError(f"Missing {filename}")
    df = pd.read_csv(path)
    order_idx = {p: i for i, p in enumerate(PROTO_ORDER)}
    df["_ord"] = df["protocol"].map(lambda x: order_idx.get(x, 99))
    df = df.sort_values("_ord").drop(columns=["_ord"]).reset_index(drop=True)
    df["regime"] = name
    return df


def compute_effective_p3_rate(row):
    """
    When recovered within Phase 3, uses recorded recovery drain throughput.
    When capped at 120s (recovery_success_rate_pct == 0), computes true Phase-3
    synchronization rate from observed total_synced_rows minus Phase-1 synced baseline.
    """
    if float(row["recovery_success_rate_pct"]) >= 99.9:
        return float(row["drain_throughput_rows_per_s_mean"]), float(row["drain_throughput_rows_per_s_std"]), True
    net_p3_synced = max(0.0, float(row["total_synced_rows_mean"]) - SYNCED_BEFORE_P3_DEFAULT)
    std_synced = float(row.get("total_synced_rows_std", 0.0))
    return net_p3_synced / P3_WINDOW_S, std_synced / P3_WINDOW_S, False


def plot_wan_spectrum_regime_shift(data_dir=None, figures_dir=DEFAULT_FIGURES_DIR):
    df_lan = load_regime("results_matrix_lan_main.csv", "LAN", data_dir=data_dir)
    df_4g = load_regime("results_matrix_wan_4g.csv", "4G LTE", data_dir=data_dir)
    df_3g = load_regime("results_matrix_wan_3g.csv", "3G", data_dir=data_dir)
    df_sat = load_regime("results_matrix_wan_sat.csv", "LEO Sat", data_dir=data_dir)

    regimes = [df_lan, df_4g, df_3g, df_sat]
    wan_regimes = [df_4g, df_3g, df_sat]
    wan_names = ["4G LTE\n(20M/15ms)", "Degraded 3G\n(10M/30ms)", "LEO Sat\n(5M/60ms)"]
    all_names = ["LAN\n(0ms)", "4G\n(20M)", "3G\n(10M)", "Sat\n(5M)"]

    os.makedirs(figures_dir, exist_ok=True)
    # Exact 1:1 IEEE full-width (7.04 in)
    fig, axes = plt.subplots(2, 2, figsize=(7.04, 5.85), dpi=300)

    proto_handles, proto_labels = [], []

    # Panel (a): Recovery Latency across WAN profiles (120s Timeout Cap)
    ax = axes[0, 0]
    x = np.arange(len(wan_regimes))
    width = 0.165
    for idx, proto in enumerate(PROTO_ORDER):
        means, stds, recovered_flags = [], [], []
        for df_r in wan_regimes:
            row = df_r[df_r["protocol"] == proto].iloc[0]
            means.append(float(row["recovery_latency_s_mean"]))
            stds.append(float(row["recovery_latency_s_std"]))
            recovered_flags.append(float(row["recovery_success_rate_pct"]) >= 99.9)
        pos = x + (idx - 2.0) * width
        bars = ax.bar(
            pos, means, width, yerr=stds, capsize=2.0,
            color=PROTO_COLORS[proto], edgecolor="black", linewidth=0.55,
            error_kw={"elinewidth": 0.9, "ecolor": "#111111"},
            label=PROTO_LABELS[proto],
        )
        proto_handles.append(bars)
        proto_labels.append(PROTO_LABELS[proto])
        for b, m, ok in zip(bars, means, recovered_flags):
            tag = f"{m:.1f}s" if ok else "FAIL"
            col = "#111111" if ok else "#991b1b"
            ax.text(
                b.get_x() + b.get_width() / 2.0, m + 3.0, tag,
                ha="center", va="bottom", fontsize=9.0, fontweight="bold", color=col,
                rotation=90,
            )

    ax.axhline(120.0, color="#dc2626", linestyle="--", linewidth=1.4, label="120s SLA Cap")
    ax.set_xticks(x)
    ax.set_xticklabels(wan_names, fontweight="bold")
    ax.set_ylabel("Recovery Latency $T_{\\mathrm{rec}}$ (s)", fontweight="bold")
    ax.set_ylim(0, 178)
    ax.set_title("(a) Recovery Latency & SLA Cap", fontweight="bold", pad=5)
    ax.legend(handles=[ax.lines[-1]], labels=["120s SLA Cap"], loc="upper left",
              frameon=True, framealpha=0.95, fontsize=9.0, borderpad=0.25)

    # Panel (b): Micro-Latency Regime Shift (% Breakdown: SQLite I/O vs Ser vs Net)
    ax = axes[0, 1]
    x_all = np.arange(len(regimes))
    w2 = 0.36
    for g_idx, (grp_protos, offset) in enumerate([
        (["MQTT_JSON", "REST_JSON"], -w2 / 2),
        (["MQTT_PROTO", "REST_PROTO", "GRPC_PROTO"], w2 / 2),
    ]):
        io_pcts, ser_pcts, net_pcts = [], [], []
        for df_r in regimes:
            sub = df_r[df_r["protocol"].isin(grp_protos)]
            io_ms = (sub["avg_sql_read_ms_mean"] + sub["avg_sql_update_ms_mean"]).mean()
            ser_ms = sub["avg_serialize_ms_mean"].mean()
            net_ms = sub["avg_network_rtt_ms_mean"].mean()
            tot = io_ms + ser_ms + net_ms
            io_pcts.append(io_ms / tot * 100.0)
            ser_pcts.append(ser_ms / tot * 100.0)
            net_pcts.append(net_ms / tot * 100.0)

        pos = x_all + offset
        hatch = "//" if g_idx == 0 else None
        ax.bar(pos, io_pcts, w2, color="#386cb0", edgecolor="black", linewidth=0.55, hatch=hatch,
               label="SQLite I/O" if g_idx == 1 else None)
        ax.bar(pos, ser_pcts, w2, bottom=io_pcts, color="#f0027f", edgecolor="black", linewidth=0.55, hatch=hatch,
               label="Serialize" if g_idx == 1 else None)
        bot_net = [io_pcts[i] + ser_pcts[i] for i in range(len(regimes))]
        ax.bar(pos, net_pcts, w2, bottom=bot_net, color="#fdc086", edgecolor="black", linewidth=0.55, hatch=hatch,
               label="Network" if g_idx == 1 else None)

        for i in range(len(regimes)):
            tag = "J" if g_idx == 0 else "P"
            ax.text(pos[i], 101.5, tag, ha="center", va="bottom", fontsize=9.0, fontweight="bold")
            if io_pcts[i] >= 22.0:
                y_io = io_pcts[i] * (0.42 if g_idx == 0 else 0.58)
                ax.text(pos[i], y_io, f"{io_pcts[i]:.0f}%", ha="center", va="center",
                        fontsize=9.0, color="#111111", fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.04", fc="white", ec="none", alpha=0.88))
            if net_pcts[i] >= 22.0:
                y_net = bot_net[i] + net_pcts[i] * (0.58 if g_idx == 0 else 0.42)
                ax.text(pos[i], y_net, f"{net_pcts[i]:.0f}%", ha="center", va="center",
                        fontsize=9.0, color="#111111", fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.04", fc="white", ec="none", alpha=0.88))

    ax.set_xticks(x_all)
    ax.set_xticklabels(all_names, fontweight="bold")
    ax.set_ylabel("Cycle Share (%)", fontweight="bold")
    ax.set_ylim(0, 145)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_title("(b) Bottleneck Shift (J=JSON, P=Proto)", fontweight="bold", pad=5)
    ax.legend(loc="upper center", ncol=3, frameon=True, framealpha=0.95, fontsize=9.0,
              columnspacing=0.6, handlelength=1.1, handletextpad=0.35, borderpad=0.25)

    # Panel (c): True Phase-3 Sync Throughput vs Live Arrival Rate (Queue Stability)
    ax = axes[1, 0]
    for idx, proto in enumerate(PROTO_ORDER):
        tputs, tput_stds = [], []
        for df_r in wan_regimes:
            row = df_r[df_r["protocol"] == proto].iloc[0]
            tp, sd, _ = compute_effective_p3_rate(row)
            tputs.append(tp / 1000.0)
            tput_stds.append(sd / 1000.0)
        pos = x + (idx - 2.0) * width
        bars = ax.bar(
            pos, tputs, width, yerr=tput_stds, capsize=2.0,
            color=PROTO_COLORS[proto], edgecolor="black", linewidth=0.55,
            error_kw={"elinewidth": 0.9, "ecolor": "#111111"},
        )
        for b, tp, sd in zip(bars, tputs, tput_stds):
            ax.text(b.get_x() + b.get_width() / 2.0, tp + sd + 0.55, f"{tp:.1f}k",
                    ha="center", va="bottom", fontsize=9.0, fontweight="bold", rotation=90,
                    bbox=dict(boxstyle="round,pad=0.03", fc="white", ec="none", alpha=0.75))

    arr_line = ax.axhline(
        P3_ARRIVAL_RATE_DEFAULT / 1000.0, color="#b91c1c", linestyle="-.", linewidth=1.6,
        label=r"Arrival $\bar{\lambda}_{P3}\approx 5.3$k/s",
    )
    ax.set_xticks(x)
    ax.set_xticklabels(wan_names, fontweight="bold")
    ax.set_ylabel("Sync Rate ($10^3$ rows/s)", fontweight="bold")
    ax.set_ylim(0, 24.5)
    ax.set_title("(c) Effective P3 Sync Rate vs. Floor", fontweight="bold", pad=5)
    ax.legend(handles=[arr_line], loc="upper right", frameon=True, framealpha=0.95,
              fontsize=9.0, borderpad=0.25)

    # Panel (d): Unrecovered Pending Backlog at End of 120s Window (t=300s)
    ax = axes[1, 1]
    for idx, proto in enumerate(PROTO_ORDER):
        pends, pend_stds = [], []
        for df_r in wan_regimes:
            row = df_r[df_r["protocol"] == proto].iloc[0]
            pends.append(float(row["final_pending_rows_mean"]) / 1000.0)
            pend_stds.append(float(row["final_pending_rows_std"]) / 1000.0)
        pos = x + (idx - 2.0) * width
        bars = ax.bar(
            pos, pends, width, yerr=pend_stds, capsize=2.0,
            color=PROTO_COLORS[proto], edgecolor="black", linewidth=0.55,
            error_kw={"elinewidth": 0.9, "ecolor": "#111111"},
        )
        for b, p_k, sd in zip(bars, pends, pend_stds):
            txt = "0" if p_k < 0.5 else f"{p_k:.0f}k"
            ax.text(b.get_x() + b.get_width() / 2.0, p_k + sd + 14.0, txt,
                    ha="center", va="bottom", fontsize=9.0, fontweight="bold",
                    rotation=90 if p_k >= 0.5 else 0)

    init_line = ax.axhline(292.9, color="#475569", linestyle=":", linewidth=1.5,
                           label="Initial BL (~293k)")
    ax.set_xticks(x)
    ax.set_xticklabels(wan_names, fontweight="bold")
    ax.set_ylabel("Pending at 300s ($10^3$ rows)", fontweight="bold")
    ax.set_ylim(0, 645)
    ax.set_title("(d) Residual Backlog After 120s", fontweight="bold", pad=5)
    ax.legend(handles=[init_line], loc="upper left", frameon=True, framealpha=0.95,
              fontsize=9.0, borderpad=0.25)

    fig.legend(
        proto_handles,
        proto_labels,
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
    out_file = os.path.join(figures_dir, "fig_wan_spectrum_regime_shift.png")
    plt.savefig(out_file, dpi=300, facecolor="#ffffff")
    plt.close()
    print(f"[plotter] Saved {out_file}")


def plot_satellite_100ms_queue_dynamics(data_dir=None, figures_dir=DEFAULT_FIGURES_DIR):
    """
    Uses preserved 100ms Trial-3 timeseries logs from WAN-HARSH-SATELLITE (5 Mbps, 60ms RTT)
    to demonstrate queue stability (Protobuf shrinking backlog vs JSON diverging backlog).
    """
    os.makedirs(figures_dir, exist_ok=True)
    # Exact 1:1 IEEE full-width (7.04 in)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.04, 3.55), dpi=300)

    handles_shared, labels_shared = [], []
    loaded_any = False
    for proto in PROTO_ORDER:
        ts_path = resolve_timeseries_file(f"timeseries_{proto}_b500_default_t3.csv", data_dir=data_dir)
        if not ts_path or not os.path.exists(ts_path):
            continue
        df = pd.read_csv(ts_path)
        if df["elapsed_s"].max() < 250:
            continue
        loaded_any = True
        ls = "--" if "JSON" in proto else "-"
        lw = 1.9 if "PROTO" in proto else 1.6
        (l1,) = ax1.plot(df["elapsed_s"], df["pending_rows"] / 1000.0, linestyle=ls, linewidth=lw,
                         color=PROTO_COLORS[proto], label=PROTO_LABELS[proto])
        ax2.plot(df["elapsed_s"], df["synced_rows"] / 1000.0, linestyle=ls, linewidth=lw,
                 color=PROTO_COLORS[proto])
        handles_shared.append(l1)
        labels_shared.append(PROTO_LABELS[proto])

    if not loaded_any:
        print("[plotter] No 300s t3 satellite timeseries found; skipping fig_wan_sat_queue_dynamics_100ms.png")
        plt.close()
        return

    phase_handles = [
        Patch(facecolor="#e8f5e9", edgecolor="#94a3b8", linewidth=0.6),
        Patch(facecolor="#ffebee", edgecolor="#94a3b8", linewidth=0.6),
        Patch(facecolor="#e3f2fd", edgecolor="#94a3b8", linewidth=0.6),
    ]
    for ax in (ax1, ax2):
        ax.axvspan(0, 60, color="#e8f5e9", alpha=0.45)
        ax.axvspan(60, 180, color="#ffebee", alpha=0.50)
        ax.axvspan(180, 300, color="#e3f2fd", alpha=0.45)
        ax.axvline(60, color="#c62828", linestyle="--", lw=1.0)
        ax.axvline(180, color="#1565c0", linestyle="--", lw=1.0)
        ax.set_xlabel("Elapsed Time (s)", fontweight="bold")
        ax.set_xlim(0, 300)
        ax.set_xticks([0, 60, 120, 180, 240, 300])

    ax1.set_ylabel("PENDING Queue ($10^3$ rows)", fontweight="bold")
    ax1.set_ylim(-15, 530)
    ax1.set_title("(a) Queue Divergence vs. Drain (5 Mbps)", fontweight="bold", pad=5)
    ax1.annotate(
        "JSON ($\\rho>1$)\n292k $\\rightarrow$ 480k", xy=(260, 405), xytext=(15, 395),
        fontsize=9.0, fontweight="bold", color="#991b1b",
        bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#dc2626"),
        arrowprops=dict(arrowstyle="->", color="#dc2626", lw=1.1),
    )
    ax1.annotate(
        "Protobuf ($\\rho<1$)\n292k $\\rightarrow$ ~100k", xy=(270, 132), xytext=(168, 25),
        fontsize=9.0, fontweight="bold", color="#1e40af",
        bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#2563eb"),
        arrowprops=dict(arrowstyle="->", color="#2563eb", lw=1.1),
    )

    ax2.set_ylabel("Cumulative SYNCED ($10^3$ rows)", fontweight="bold")
    ax2.set_ylim(-20, 960)
    ax2.set_title("(b) Cumulative Synced Rows (300s)", fontweight="bold", pad=5)

    all_handles = handles_shared + phase_handles
    all_labels = labels_shared + ["P1: Normal (60s)", "P2: Blackout (120s)", "P3: Recovery (120s)"]
    fig.legend(
        all_handles,
        all_labels,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.995),
        ncol=4,
        frameon=True,
        framealpha=0.95,
        fontsize=9.0,
        columnspacing=0.65,
        handlelength=1.4,
        handletextpad=0.4,
        borderpad=0.3,
        labelspacing=0.22,
    )

    plt.tight_layout(rect=[0.0, 0.0, 1.0, 0.825], w_pad=1.0)
    out_file = os.path.join(figures_dir, "fig_wan_sat_queue_dynamics_100ms.png")
    plt.savefig(out_file, dpi=300, facecolor="#ffffff")
    plt.close()
    print(f"[plotter] Saved {out_file}")


def main():
    parser = argparse.ArgumentParser(description="Plot Campaign 3 WAN spectrum & Satellite queue dynamics.")
    parser.add_argument("--data-dir", type=str, default=None, help="Directory containing WAN CSVs and timeseries/")
    parser.add_argument("--figures-dir", type=str, default=DEFAULT_FIGURES_DIR, help="Output directory for figures")
    args = parser.parse_args()
    plot_wan_spectrum_regime_shift(data_dir=args.data_dir, figures_dir=args.figures_dir)
    plot_satellite_100ms_queue_dynamics(data_dir=args.data_dir, figures_dir=args.figures_dir)


if __name__ == "__main__":
    main()

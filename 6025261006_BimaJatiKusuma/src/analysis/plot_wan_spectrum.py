#!/usr/bin/env python3
"""
Publication-Grade Visualization for Campaign 3: WAN Spectrum & Dual-Regime Bottleneck Shift
Compares 5 Factorial Protocols (B=500) across:
- LAN Baseline (Uncapped, <1ms RTT) -> results_matrix_lan_main.csv
- 4G/LTE Backhaul (20 Mbps, 15ms RTT) -> results_matrix_wan_4g.csv
- Degraded 3G (10 Mbps, 30ms RTT) -> results_matrix_wan_3g.csv
- Harsh Satellite/LEO (5 Mbps, 60ms RTT) -> results_matrix_wan_sat.csv

Also plots 100ms queue divergence dynamics on 5 Mbps Satellite from t3 timeseries logs.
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
    "legend.fontsize": 8.5,
    "figure.titlesize": 13,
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
    df_lan = load_regime("results_matrix_lan_main.csv", "LAN\n(Uncapped)", data_dir=data_dir)
    df_4g = load_regime("results_matrix_wan_4g.csv", "4G LTE\n(20 Mbps, 15ms)", data_dir=data_dir)
    df_3g = load_regime("results_matrix_wan_3g.csv", "Degraded 3G\n(10 Mbps, 30ms)", data_dir=data_dir)
    df_sat = load_regime("results_matrix_wan_sat.csv", "Satellite LEO\n(5 Mbps, 60ms)", data_dir=data_dir)

    regimes = [df_lan, df_4g, df_3g, df_sat]
    wan_regimes = [df_4g, df_3g, df_sat]
    wan_names = ["4G LTE\n(20 Mbps / 15ms)", "Degraded 3G\n(10 Mbps / 30ms)", "Satellite LEO\n(5 Mbps / 60ms)"]
    all_names = ["LAN\n(Uncapped)", "4G LTE\n(20 Mbps / 15ms)", "Degraded 3G\n(10 Mbps / 30ms)", "Satellite LEO\n(5 Mbps / 60ms)"]

    os.makedirs(figures_dir, exist_ok=True)
    fig, axes = plt.subplots(2, 2, figsize=(14.5, 10.2), dpi=300)

    # Panel (a): Recovery Latency across WAN profiles (120s Timeout Cap)
    ax = axes[0, 0]
    x = np.arange(len(wan_regimes))
    width = 0.155
    for idx, proto in enumerate(PROTO_ORDER):
        means, stds, recovered_flags = [], [], []
        for df_r in wan_regimes:
            row = df_r[df_r["protocol"] == proto].iloc[0]
            means.append(float(row["recovery_latency_s_mean"]))
            stds.append(float(row["recovery_latency_s_std"]))
            recovered_flags.append(float(row["recovery_success_rate_pct"]) >= 99.9)
        pos = x + (idx - 2.0) * width
        bars = ax.bar(
            pos, means, width, yerr=stds, capsize=2.5,
            color=PROTO_COLORS[proto], edgecolor="black", linewidth=0.6,
            error_kw={"elinewidth": 1.1, "ecolor": "#111111"},
            label=PROTO_LABELS[proto],
        )
        for b, m, ok in zip(bars, means, recovered_flags):
            tag = f"{m:.1f}s" if ok else "FAIL\n(>120s)"
            col = "#111111" if ok else "#991b1b"
            ax.text(
                b.get_x() + b.get_width() / 2.0, m + 2.2, tag,
                ha="center", va="bottom", fontsize=6.8, fontweight="bold", color=col,
                rotation=90 if not ok else 0,
            )

    ax.axhline(120.0, color="#dc2626", linestyle="--", linewidth=1.6, label="120s Phase-3 Recovery SLA Cap")
    ax.set_xticks(x)
    ax.set_xticklabels(wan_names, fontweight="bold")
    ax.set_ylabel("Recovery Latency $T_{rec}$ (seconds)", fontweight="bold")
    ax.set_ylim(0, 182)
    ax.set_title("(a) Recovery Latency & SLA Breakdown Across WAN Profiles (B=500, N=3)", fontweight="bold")
    ax.legend(loc="upper left", ncol=2, frameon=True, framealpha=0.95, fontsize=7.6)

    # Panel (b): Micro-Latency Regime Shift (% Breakdown: SQLite I/O vs Ser vs Net)
    ax = axes[0, 1]
    x_all = np.arange(len(regimes))
    w2 = 0.34
    for g_idx, (grp_name, grp_protos, offset) in enumerate([
        ("JSON (MQTT/REST Avg)", ["MQTT_JSON", "REST_JSON"], -w2 / 2),
        ("Protobuf (MQTT/REST/gRPC Avg)", ["MQTT_PROTO", "REST_PROTO", "GRPC_PROTO"], w2 / 2),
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
        ax.bar(pos, io_pcts, w2, color="#386cb0", edgecolor="black", linewidth=0.6, hatch=hatch,
               label="SQLite WAL I/O ($T_{read}+T_{commit}$)" if g_idx == 1 else None)
        ax.bar(pos, ser_pcts, w2, bottom=io_pcts, color="#f0027f", edgecolor="black", linewidth=0.6, hatch=hatch,
               label="Serialization ($T_{ser}$)" if g_idx == 1 else None)
        bot_net = [io_pcts[i] + ser_pcts[i] for i in range(len(regimes))]
        ax.bar(pos, net_pcts, w2, bottom=bot_net, color="#fdc086", edgecolor="black", linewidth=0.6, hatch=hatch,
               label="Network Transport ($T_{net}$)" if g_idx == 1 else None)

        for i in range(len(regimes)):
            tag = "J" if g_idx == 0 else "P"
            ax.text(pos[i], 101.2, tag, ha="center", va="bottom", fontsize=7.8, fontweight="bold")
            if io_pcts[i] >= 12.0:
                ax.text(pos[i], io_pcts[i] / 2.0, f"{io_pcts[i]:.0f}%", ha="center", va="center",
                        fontsize=7.1, color="#111111", fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.82))
            if net_pcts[i] >= 14.0:
                ax.text(pos[i], bot_net[i] + net_pcts[i] / 2.0, f"{net_pcts[i]:.0f}%", ha="center", va="center",
                        fontsize=7.1, color="#111111", fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.82))

    ax.set_xticks(x_all)
    ax.set_xticklabels(all_names, fontweight="bold")
    ax.set_ylabel("Share of Batch Execution Cycle (%)", fontweight="bold")
    ax.set_ylim(0, 130)
    ax.set_title("(b) Dual-Regime Shift: I/O-Bound (LAN) vs. Network-Bound (WAN)", fontweight="bold")
    ax.legend(loc="upper right", ncol=2, frameon=True, framealpha=0.95, fontsize=7.6)
    ax.text(0.02, 0.90, "J = JSON Avg (hatched)\nP = Protobuf Avg (solid)", transform=ax.transAxes,
            fontsize=7.6, fontweight="bold", bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#94a3b8"))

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
            pos, tputs, width, yerr=tput_stds, capsize=2.5,
            color=PROTO_COLORS[proto], edgecolor="black", linewidth=0.6,
            error_kw={"elinewidth": 1.1, "ecolor": "#111111"},
            label=PROTO_LABELS[proto],
        )
        for b, tp in zip(bars, tputs):
            ax.text(b.get_x() + b.get_width() / 2.0, tp + 0.35, f"{tp:.1f}k", ha="center", va="bottom", fontsize=7.0, fontweight="bold")

    ax.axhline(
        P3_ARRIVAL_RATE_DEFAULT / 1000.0, color="#b91c1c", linestyle="-.", linewidth=1.8,
        label=r"Phase-3 Live Arrival Rate ($\bar{\lambda}_{P3} \approx 5.31\text{k rows/s}$)",
    )
    ax.set_xticks(x)
    ax.set_xticklabels(wan_names, fontweight="bold")
    ax.set_ylabel("Effective Phase-3 Sync Rate ($10^3$ rows/s)", fontweight="bold")
    ax.set_ylim(0, 21.5)
    ax.set_title("(c) Effective Phase-3 Drain Throughput vs. Queue Stability Floor", fontweight="bold")
    ax.legend(loc="upper right", ncol=2, frameon=True, framealpha=0.95, fontsize=7.6)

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
            pos, pends, width, yerr=pend_stds, capsize=2.5,
            color=PROTO_COLORS[proto], edgecolor="black", linewidth=0.6,
            error_kw={"elinewidth": 1.1, "ecolor": "#111111"},
            label=PROTO_LABELS[proto],
        )
        for b, p_k in zip(bars, pends):
            txt = "0" if p_k < 0.5 else f"{p_k:.0f}k"
            ax.text(b.get_x() + b.get_width() / 2.0, p_k + 8.0, txt, ha="center", va="bottom", fontsize=7.2, fontweight="bold")

    ax.axhline(292.9, color="#475569", linestyle=":", linewidth=1.6, label="Initial Outage Backlog at t=180s (~292.9k rows)")
    ax.set_xticks(x)
    ax.set_xticklabels(wan_names, fontweight="bold")
    ax.set_ylabel("Remaining Pending Backlog at t=300s ($10^3$ rows)", fontweight="bold")
    ax.set_ylim(0, 625)
    ax.set_title("(d) Unsynced Residual Backlog After 120s Recovery Window", fontweight="bold")
    ax.legend(loc="upper left", ncol=2, frameon=True, framealpha=0.95, fontsize=7.6)

    plt.suptitle("Campaign 3: WAN Impairment Spectrum & Queue Stability Threshold (5-Way Matrix, B=500, N=3)", fontweight="bold", y=0.995)
    plt.tight_layout(rect=[0, 0, 1, 0.97])
    out_file = os.path.join(figures_dir, "fig_wan_spectrum_regime_shift.png")
    plt.savefig(out_file, dpi=300)
    plt.close()
    print(f"[plotter] Saved {out_file}")


def plot_satellite_100ms_queue_dynamics(data_dir=None, figures_dir=DEFAULT_FIGURES_DIR):
    """
    Uses preserved 100ms Trial-3 timeseries logs from WAN-HARSH-SATELLITE (5 Mbps, 60ms RTT)
    to demonstrate queue stability (Protobuf shrinking backlog vs JSON diverging backlog).
    """
    os.makedirs(figures_dir, exist_ok=True)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.0, 5.4), dpi=300)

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
        lw = 2.1 if "PROTO" in proto else 1.8
        ax1.plot(df["elapsed_s"], df["pending_rows"] / 1000.0, linestyle=ls, linewidth=lw, color=PROTO_COLORS[proto], label=PROTO_LABELS[proto])
        ax2.plot(df["elapsed_s"], df["synced_rows"] / 1000.0, linestyle=ls, linewidth=lw, color=PROTO_COLORS[proto], label=PROTO_LABELS[proto])

    if not loaded_any:
        print("[plotter] No 300s t3 satellite timeseries found; skipping fig_wan_sat_queue_dynamics_100ms.png")
        plt.close()
        return

    for ax in (ax1, ax2):
        ax.axvspan(0, 60, color="#e8f5e9", alpha=0.45, label="Phase 1: Normal (60s)")
        ax.axvspan(60, 180, color="#ffebee", alpha=0.50, label="Phase 2: Blackout (120s)")
        ax.axvspan(180, 300, color="#e3f2fd", alpha=0.45, label="Phase 3: Recovery (120s)")
        ax.axvline(60, color="#c62828", linestyle="--", lw=1.1)
        ax.axvline(180, color="#1565c0", linestyle="--", lw=1.1)
        ax.set_xlabel("Experiment Elapsed Time (seconds)", fontweight="bold")
        ax.set_xlim(0, 300)

    ax1.set_ylabel("SQLite PENDING Queue Depth ($10^3$ rows)", fontweight="bold")
    ax1.set_title("(a) Queue Divergence (JSON) vs. Stable Drain (Protobuf) on 5 Mbps Satellite", fontweight="bold")
    ax1.legend(loc="upper left", fontsize=7.6, ncol=2, frameon=True, framealpha=0.95)
    ax1.annotate(
        "JSON Unstable ($\\rho > 1$):\nBacklog grows 292k $\\rightarrow$ 480k", xy=(258, 386), xytext=(183, 380),
        fontsize=8.0, fontweight="bold", color="#991b1b",
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#dc2626"),
        arrowprops=dict(arrowstyle="->", color="#dc2626", lw=1.1),
    )
    ax1.annotate(
        "Protobuf Stable ($\\rho < 1$):\nBacklog shrinks 292k $\\rightarrow$ ~100k", xy=(270, 128), xytext=(183, 35),
        fontsize=8.0, fontweight="bold", color="#1e40af",
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#2563eb"),
        arrowprops=dict(arrowstyle="->", color="#2563eb", lw=1.1),
    )

    ax2.set_ylabel("Cumulative SYNCED Rows ($10^3$ rows)", fontweight="bold")
    ax2.set_title("(b) Cumulative Synchronized Rows Over 300s on 5 Mbps Satellite", fontweight="bold")
    ax2.legend(loc="upper left", fontsize=7.6, ncol=2, frameon=True, framealpha=0.95)

    plt.suptitle("High-Resolution 100ms Queue Dynamics Under Harsh Satellite Backhaul (5 Mbps, 60ms RTT, Trial 3)", fontweight="bold", y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    out_file = os.path.join(figures_dir, "fig_wan_sat_queue_dynamics_100ms.png")
    plt.savefig(out_file, dpi=300)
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

#!/usr/bin/env python3
"""
Factorial Protocol & Serialization Analysis Tool (5-Way Matrix: 2x2 + 1)
Visualizes:
1. MQTT_JSON  (MQTT v5 QoS 1 + JSON)
2. MQTT_PROTO (MQTT v5 QoS 1 + Protobuf)
3. REST_JSON  (HTTP/1.1 Keep-Alive + JSON)
4. REST_PROTO (HTTP/1.1 Keep-Alive + Protobuf)
5. GRPC_PROTO (gRPC HTTP/2 Streaming + Protobuf)

Designed at exact 1:1 IEEE full-page width (7.04 in) so every label renders at >= 9.0 pt
(>= 90% of the 10 pt IEEE paragraph font) without downscaling.
"""

import argparse
import csv
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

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
    "xtick.labelsize": 9.1,
    "ytick.labelsize": 9.2,
    "legend.fontsize": 9.0,
    "axes.grid": True,
    "grid.alpha": 0.35,
    "grid.linestyle": "--",
})

PROTO_ORDER = ["MQTT_JSON", "MQTT_PROTO", "REST_JSON", "REST_PROTO", "GRPC_PROTO"]

LABEL_MAP = {
    "MQTT_JSON": "MQTT\n(JSON)",
    "MQTT": "MQTT\n(JSON)",
    "MQTT_PROTO": "MQTT\n(Proto)",
    "REST_JSON": "REST\n(JSON)",
    "REST": "REST\n(JSON)",
    "REST_PROTO": "REST\n(Proto)",
    "GRPC_PROTO": "gRPC\n(Proto)",
    "GRPC": "gRPC\n(Proto)",
}

PROTO_COLORS = {
    "MQTT_JSON": "#e41a1c",
    "MQTT": "#e41a1c",
    "MQTT_PROTO": "#ff7f00",
    "REST_JSON": "#984ea3",
    "REST": "#984ea3",
    "REST_PROTO": "#4daf4a",
    "GRPC_PROTO": "#377eb8",
    "GRPC": "#377eb8",
}


def load_csv(path):
    if not path or not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    order_idx = {p: i for i, p in enumerate(PROTO_ORDER)}
    rows.sort(key=lambda r: order_idx.get(r.get("protocol", "").upper(), 99))
    return rows


def get_stat(row, key, default=0.0):
    """Fetch (mean, std) supporting both aggregated (_mean/_std) and raw summary CSVs."""
    mean_key = f"{key}_mean"
    std_key = f"{key}_std"
    if mean_key in row and row[mean_key] != "":
        mean_val = float(row[mean_key])
    elif key in row and row[key] != "":
        mean_val = float(row[key])
    else:
        mean_val = float(default)

    if std_key in row and row[std_key] != "":
        std_val = float(row[std_key])
    else:
        std_val = 0.0
    return mean_val, std_val


def _draw_decomposition_panel(ax, summary_rows, panel_title, dominant_mode="io", show_ylabel=True):
    """Draw a single micro-latency stacked bar panel onto `ax`."""
    protos, t_read, t_ser, t_net, t_upd, t_tot = [], [], [], [], [], []

    for r in summary_rows:
        p_name = r.get("protocol", "").upper()
        protos.append(LABEL_MAP.get(p_name, p_name))
        r_m, _ = get_stat(r, "avg_sql_read_ms")
        s_m, _ = get_stat(r, "avg_serialize_ms")
        n_m, _ = get_stat(r, "avg_network_rtt_ms")
        u_m, _ = get_stat(r, "avg_sql_update_ms")
        tot_m, _ = get_stat(r, "avg_batch_total_ms")
        t_read.append(r_m)
        t_ser.append(s_m)
        t_net.append(n_m)
        t_upd.append(u_m)
        t_tot.append(tot_m if tot_m > 0 else (r_m + s_m + n_m + u_m))

    x = np.arange(len(protos))
    width = 0.56

    b1 = ax.bar(x, t_read, width, label="SQLite Read ($T_{\\mathrm{read}}$)", color="#386cb0", edgecolor="black", linewidth=0.55)
    b2 = ax.bar(x, t_ser, width, bottom=t_read, label="Serialization ($T_{\\mathrm{ser}}$)", color="#f0027f", edgecolor="black", linewidth=0.55)
    bottom_net = [t_read[i] + t_ser[i] for i in range(len(protos))]
    b3 = ax.bar(x, t_net, width, bottom=bottom_net, label="Network + ACK ($T_{\\mathrm{net}}$)", color="#fdc086", edgecolor="black", linewidth=0.55)
    bottom_upd = [bottom_net[i] + t_net[i] for i in range(len(protos))]
    b4 = ax.bar(x, t_upd, width, bottom=bottom_upd, label="SQLite Commit ($T_{\\mathrm{commit}}$)", color="#7fc97f", edgecolor="black", linewidth=0.55)

    max_h = max(bottom_upd[i] + t_upd[i] for i in range(len(protos)))
    ax.set_ylim(0, max_h * 1.32)
    if show_ylabel:
        ax.set_ylabel("Avg. Batch Latency (ms / 500 rows)", fontweight="bold")
    ax.set_title(panel_title, fontweight="bold", pad=6)
    ax.set_xticks(x)
    ax.set_xticklabels(protos, fontweight="bold", fontsize=9.1)
    ax.grid(axis="y", linestyle="--", alpha=0.45)

    for i in range(len(protos)):
        total_bar = bottom_upd[i] + t_upd[i]
        denom = t_tot[i] if t_tot[i] > 0 else total_bar
        if dominant_mode == "net":
            dom_label = f"{(t_net[i] / denom * 100.0) if denom > 0 else 0.0:.0f}% Net"
        else:
            dom_label = f"{((t_read[i] + t_upd[i]) / denom * 100.0) if denom > 0 else 0.0:.0f}% I/O"

        ax.text(
            x[i],
            total_bar + max_h * 0.022,
            f"{t_tot[i]:.2f} ms\n{dom_label}",
            ha="center",
            va="bottom",
            fontsize=9.0,
            fontweight="bold",
            linespacing=1.10,
        )

    return [b1, b2, b3, b4], [
        "SQLite Read ($T_{\\mathrm{read}}$)",
        "Serialization ($T_{\\mathrm{ser}}$)",
        "Network + ACK ($T_{\\mathrm{net}}$)",
        "SQLite Commit ($T_{\\mathrm{commit}}$)",
    ]


def plot_serialization_vs_transport_decomposition(
    summary_rows,
    out_path,
    title_suffix="LAN Baseline, B=500",
    wan_rows=None,
    wan_title="4G LTE WAN (20 Mbps, 15 ms)",
):
    if not summary_rows:
        return

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

    if wan_rows:
        lan_panel_title = "Uncapped LAN (0 ms, I/O-Bound)"
        fig, (ax_lan, ax_wan) = plt.subplots(1, 2, figsize=(7.04, 3.55), dpi=300)
        handles, labels = _draw_decomposition_panel(
            ax_lan,
            summary_rows,
            f"(a) {lan_panel_title}",
            dominant_mode="io",
            show_ylabel=True,
        )
        _draw_decomposition_panel(
            ax_wan,
            wan_rows,
            f"(b) {wan_title}",
            dominant_mode="net",
            show_ylabel=False,
        )
        fig.legend(
            handles,
            labels,
            loc="upper center",
            bbox_to_anchor=(0.5, 0.995),
            ncol=2,
            frameon=True,
            framealpha=0.95,
            fontsize=9.1,
            columnspacing=1.3,
            borderpad=0.35,
            labelspacing=0.25,
        )
        plt.tight_layout(rect=[0.0, 0.0, 1.0, 0.825], w_pad=1.0)
    else:
        fig, ax = plt.subplots(figsize=(7.04, 3.6), dpi=300)
        _draw_decomposition_panel(
            ax,
            summary_rows,
            f"Micro-Latency Breakdown ({title_suffix})",
            dominant_mode="io",
            show_ylabel=True,
        )
        ax.legend(loc="upper left", ncol=2, frameon=True, framealpha=0.95, fontsize=9.0)
        plt.tight_layout()

    plt.savefig(out_path, dpi=300, facecolor="#ffffff")
    plt.close()
    print(f"[plotter] Saved factorial decomposition figure to {out_path}")


def plot_goodput_ratio(summary_rows, out_path, title_suffix="LAN Baseline, B=500"):
    if not summary_rows:
        return
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    protos, payload_mb, overhead_mb, wire_mb, goodput_ratios, colors = [], [], [], [], [], []

    for r in summary_rows:
        p_name = r.get("protocol", "").upper()
        protos.append(LABEL_MAP.get(p_name, p_name))
        colors.append(PROTO_COLORS.get(p_name, "#377eb8"))
        p_mb, _ = get_stat(r, "total_payload_mb")
        w_mb, _ = get_stat(r, "total_wire_mb")
        ov_mb = max(0.0, w_mb - p_mb)
        ratio = (p_mb / w_mb) * 100.0 if w_mb > 0 else 0.0
        payload_mb.append(p_mb)
        overhead_mb.append(ov_mb)
        wire_mb.append(w_mb)
        goodput_ratios.append(ratio)

    x = np.arange(len(protos))
    width = 0.52

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.04, 3.55), dpi=300)

    ax1.bar(x, payload_mb, width, color=colors, edgecolor="black", linewidth=0.65, label="App Payload (MB)")
    ax1.bar(
        x, overhead_mb, width, bottom=payload_mb, color="#cbd5e1", edgecolor="black",
        linewidth=0.65, hatch="//", label="Protocol Overhead (MB)",
    )
    max_w = max(wire_mb) if wire_mb else 1.0
    ax1.set_ylim(0, max_w * 1.28)
    ax1.set_ylabel("Total Wire Volume (MB)", fontweight="bold")
    ax1.set_title("(a) Physical Wire Volume", fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels(protos, fontsize=9.0, fontweight="bold")
    ax1.legend(loc="upper right", frameon=True, framealpha=0.95, fontsize=9.0)
    ax1.grid(axis="y", linestyle="--", alpha=0.45)

    for i, w in enumerate(wire_mb):
        ax1.text(x[i], w + max_w * 0.02, f"{w:.0f}", ha="center", va="bottom", fontsize=9.0, fontweight="bold")

    bars2 = ax2.bar(x, goodput_ratios, width, color=colors, edgecolor="black", linewidth=0.65)
    ax2.set_ylabel("Goodput Ratio (%)", fontweight="bold")
    ax2.set_title("(b) Goodput Efficiency", fontweight="bold")
    ax2.set_xticks(x)
    ax2.set_xticklabels(protos, fontsize=9.0, fontweight="bold")
    ax2.set_ylim(80, 103)
    ax2.grid(axis="y", linestyle="--", alpha=0.45)

    for bar, ratio in zip(bars2, goodput_ratios):
        yval = bar.get_height()
        ax2.text(
            bar.get_x() + bar.get_width() / 2.0,
            yval + 0.5,
            f"{ratio:.1f}%",
            ha="center",
            va="bottom",
            fontsize=9.0,
            fontweight="bold",
        )

    plt.tight_layout()
    plt.savefig(out_path, dpi=300, facecolor="#ffffff")
    plt.close()
    print(f"[plotter] Saved goodput ratio figure to {out_path}")


def plot_drain_rate(summary_rows, out_path, title_suffix="LAN Baseline, B=500, N=3"):
    if not summary_rows:
        return
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    protos, drain_means, drain_stds, colors = [], [], [], []

    for r in summary_rows:
        p_name = r.get("protocol", "").upper()
        protos.append(LABEL_MAP.get(p_name, p_name))
        colors.append(PROTO_COLORS.get(p_name, "#377eb8"))
        m, s = get_stat(r, "drain_throughput_rows_per_s")
        drain_means.append(m)
        drain_stds.append(s)

    x = np.arange(len(protos))
    width = 0.52

    fig, ax = plt.subplots(figsize=(7.04, 3.6), dpi=300)
    bars = ax.bar(
        x, drain_means, width, yerr=drain_stds, capsize=4,
        error_kw={"elinewidth": 1.3, "ecolor": "#111111"},
        color=colors, edgecolor="black", linewidth=0.75,
    )
    max_top = max(m + s for m, s in zip(drain_means, drain_stds)) if drain_means else 1.0
    ax.set_ylim(0, max_top * 1.22)
    ax.set_ylabel("Post-Outage Drain Rate (rows/s)", fontweight="bold")
    ax.set_title(f"Recovery Drain Throughput ({title_suffix})", fontweight="bold", pad=8)
    ax.set_xticks(x)
    ax.set_xticklabels(protos, fontweight="bold")
    ax.grid(axis="y", linestyle="--", alpha=0.45)

    for bar, rate, sd in zip(bars, drain_means, drain_stds):
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            rate + sd + max_top * 0.02,
            f"{rate / 1000:.1f}k",
            ha="center", va="bottom", fontsize=9.0, fontweight="bold",
        )

    plt.tight_layout()
    plt.savefig(out_path, dpi=300, facecolor="#ffffff")
    plt.close()
    print(f"[plotter] Saved drain rate figure to {out_path}")


def plot_time_to_consistency(summary_rows, out_path, title_suffix="LAN Baseline, B=500, N=3"):
    if not summary_rows:
        return
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    protos, ttc_means, ttc_stds, colors = [], [], [], []

    for r in summary_rows:
        p_name = r.get("protocol", "").upper()
        protos.append(LABEL_MAP.get(p_name, p_name))
        colors.append(PROTO_COLORS.get(p_name, "#377eb8"))
        m, s = get_stat(r, "recovery_latency_s")
        ttc_means.append(m)
        ttc_stds.append(s)

    x = np.arange(len(protos))
    width = 0.52

    fig, ax = plt.subplots(figsize=(7.04, 3.6), dpi=300)
    bars = ax.bar(
        x, ttc_means, width, yerr=ttc_stds, capsize=4,
        error_kw={"elinewidth": 1.3, "ecolor": "#111111"},
        color=colors, edgecolor="black", linewidth=0.75,
    )
    max_top = max(m + s for m, s in zip(ttc_means, ttc_stds)) if ttc_means else 1.0
    ax.set_ylim(0, max_top * 1.22)
    ax.set_ylabel("Time-to-Consistency (s)", fontweight="bold")
    ax.set_title(f"Time to Flush 804.7k Outage Backlog ({title_suffix})", fontweight="bold", pad=8)
    ax.set_xticks(x)
    ax.set_xticklabels(protos, fontweight="bold")
    ax.grid(axis="y", linestyle="--", alpha=0.45)

    for bar, ttc, sd in zip(bars, ttc_means, ttc_stds):
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            ttc + sd + max_top * 0.02,
            f"{ttc:.2f} s",
            ha="center", va="bottom", fontsize=9.0, fontweight="bold",
        )

    plt.tight_layout()
    plt.savefig(out_path, dpi=300, facecolor="#ffffff")
    plt.close()
    print(f"[plotter] Saved time to consistency figure to {out_path}")


def plot_resource_tradeoff(summary_rows, out_path, title_suffix="LAN Baseline, B=500, N=3"):
    if not summary_rows:
        return
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

    fig, ax = plt.subplots(figsize=(7.04, 4.0), dpi=300)

    offsets = {
        "MQTT_JSON": (-14, 14),
        "REST_JSON": (-14, -22),
        "MQTT_PROTO": (16, 16),
        "REST_PROTO": (20, -4),
        "GRPC_PROTO": (14, -30),
    }

    xs, ys = [], []
    for r in summary_rows:
        p_name = r.get("protocol", "").upper()
        label = LABEL_MAP.get(p_name, p_name).replace("\n", " ")
        color = PROTO_COLORS.get(p_name, "#377eb8")
        cpu, _ = get_stat(r, "avg_cpu_drain_pct")
        if cpu == 0.0:
            cpu, _ = get_stat(r, "peak_cpu_pct")
        wire_mb, _ = get_stat(r, "total_wire_mb")
        drain_rate, _ = get_stat(r, "drain_throughput_rows_per_s", 1000.0)
        size = max(100, min(550, drain_rate / 160.0))

        xs.append(wire_mb)
        ys.append(cpu)
        ax.scatter(
            wire_mb, cpu, s=size, color=color, alpha=0.82, edgecolors="black",
            linewidth=1.1, label=f"{label} ({drain_rate / 1000:.1f}k r/s)",
        )
        dx, dy = offsets.get(p_name, (0, 12))
        ax.annotate(
            f"{label} ({wire_mb:.0f} MB, {cpu:.1f}%)",
            (wire_mb, cpu),
            textcoords="offset points",
            xytext=(dx, dy),
            ha="center" if dx == 0 else ("left" if dx > 0 else "right"),
            fontsize=9.0,
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.20", fc="white", ec=color, alpha=0.92),
            arrowprops=dict(arrowstyle="->", color="#475569", lw=0.9),
        )

    x_min, x_max = min(xs), max(xs)
    y_min, y_max = min(ys), max(ys)
    ax.set_xlim(x_min - 28, x_max + 32)
    ax.set_ylim(y_min - 6.0, y_max + 5.0)
    ax.set_xlabel("Total Network Wire Footprint (MB)", fontweight="bold")
    ax.set_ylabel("Avg. Edge CPU During Drain (%)", fontweight="bold")
    ax.set_title(f"Edge CPU vs. Wire Footprint ({title_suffix})", fontweight="bold", pad=8)
    ax.grid(True, linestyle="--", alpha=0.45)

    plt.tight_layout()
    plt.savefig(out_path, dpi=300, facecolor="#ffffff")
    plt.close()
    print(f"[plotter] Saved resource tradeoff figure to {out_path}")


def main():
    parser = argparse.ArgumentParser(description="Plot 5-way factorial protocol & serialization figures.")
    parser.add_argument("--csv", type=str, default="results_matrix_lan_main.csv", help="Path or filename for 5-way summary CSV")
    parser.add_argument("--wan-csv", type=str, default="results_matrix_wan_4g.csv", help="Optional 4G LTE CSV for dual-panel decomposition")
    parser.add_argument("--title-suffix", type=str, default="LAN Baseline, B=500, N=3", help="Title context suffix")
    parser.add_argument("--wan-title", type=str, default="4G LTE WAN (20 Mbps, 15 ms)", help="4G panel title for decomposition")
    parser.add_argument("--data-dir", type=str, default=None, help="Directory containing summary CSVs")
    parser.add_argument("--figures-dir", type=str, default=DEFAULT_FIGURES_DIR, help="Output directory for figures")
    args = parser.parse_args()

    csv_file = resolve_data_file(args.csv, data_dir=args.data_dir)
    if not csv_file:
        for fallback in ("results_matrix_lan_main.csv", "results_multi_trial.csv", "results.csv"):
            csv_file = resolve_data_file(fallback, data_dir=args.data_dir)
            if csv_file:
                break

    wan_csv = resolve_data_file(args.wan_csv, data_dir=args.data_dir) if args.wan_csv else None
    if not wan_csv and csv_file and args.wan_csv:
        sibling_wan = os.path.join(os.path.dirname(os.path.abspath(csv_file)), os.path.basename(args.wan_csv))
        if os.path.exists(sibling_wan):
            wan_csv = sibling_wan

    print(f"[plotter] Loading factorial matrix summary from {csv_file}")
    rows = load_csv(csv_file)
    wan_rows = []
    if wan_csv and os.path.exists(wan_csv) and os.path.abspath(wan_csv) != os.path.abspath(csv_file or ""):
        print(f"[plotter] Loading 4G LTE WAN comparison summary from {wan_csv}")
        wan_rows = load_csv(wan_csv)

    if rows:
        plot_serialization_vs_transport_decomposition(
            rows,
            out_path=os.path.join(args.figures_dir, "fig_factorial_decomposition.png"),
            title_suffix=args.title_suffix,
            wan_rows=wan_rows,
            wan_title=args.wan_title,
        )
        plot_goodput_ratio(
            rows,
            out_path=os.path.join(args.figures_dir, "fig_factorial_goodput.png"),
            title_suffix=args.title_suffix,
        )
        plot_drain_rate(
            rows,
            out_path=os.path.join(args.figures_dir, "fig_factorial_drain_rate.png"),
            title_suffix=args.title_suffix,
        )
        plot_time_to_consistency(
            rows,
            out_path=os.path.join(args.figures_dir, "fig_factorial_time_to_consistency.png"),
            title_suffix=args.title_suffix,
        )
        plot_resource_tradeoff(
            rows,
            out_path=os.path.join(args.figures_dir, "fig_factorial_resource_tradeoff.png"),
            title_suffix=args.title_suffix,
        )
    else:
        print(f"[plotter] No summary CSV found for {args.csv}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

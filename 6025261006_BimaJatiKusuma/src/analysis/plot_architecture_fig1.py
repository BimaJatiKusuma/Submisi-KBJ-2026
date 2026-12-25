#!/usr/bin/env python3
"""
Generate Fig. 1: Decoupled Five-Container Architecture Diagram (Black & White / Grayscale)
for the IEEE Manuscript:
"Comparative Study of Offline-First Edge Telemetry Recovery Across MQTT, gRPC, and HTTP REST"

Designed at exact 1:1 IEEE full-page width (7.12 in) so every label renders at >= 9.0 pt
(>= 90% of the 10 pt IEEE paragraph font) without downscaling.
"""

import argparse
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, FancyArrowPatch, FancyBboxPatch, Rectangle

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from paths import DEFAULT_FIGURES_DIR

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Calibri", "Arial", "DejaVu Sans"],
    "mathtext.fontset": "stixsans",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def rounded_box(ax, x, y, w, h, fc="#ffffff", ec="#111111", lw=1.0,
                radius=0.06, ls="-", zorder=2, alpha=1.0):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.0,rounding_size={radius}",
        facecolor=fc, edgecolor=ec, linewidth=lw, linestyle=ls,
        zorder=zorder, alpha=alpha,
    )
    ax.add_patch(patch)
    return patch


def pill(ax, x, y, w, h, text, fc="#ececec", ec="#444444", tc="#000000",
         fontsize=9.0, weight="bold", lw=0.75, zorder=6):
    rounded_box(ax, x, y, w, h, fc=fc, ec=ec, lw=lw, radius=min(h * 0.42, 0.08), zorder=zorder)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            fontsize=fontsize, fontweight=weight, color=tc, zorder=zorder + 1)


def arrow(ax, x1, y1, x2, y2, color="#000000", lw=1.35, style="-|>",
          ms=9.5, ls="-", rad=0.0, zorder=5):
    arr = FancyArrowPatch(
        (x1, y1), (x2, y2),
        arrowstyle=style,
        mutation_scale=ms,
        color=color,
        linewidth=lw,
        linestyle=ls,
        connectionstyle=f"arc3,rad={rad}",
        zorder=zorder,
    )
    ax.add_patch(arr)
    return arr


def draw_cylinder(ax, x, y, w, h, fc="#ffffff", top_fc="#e0e0e0",
                  ec="#000000", lw=1.1, zorder=3):
    """Draw a clean monochrome vector database cylinder for SQLite3 WAL."""
    ry = 0.16
    body_h = h - ry
    bottom = Ellipse((x + w / 2, y + ry / 2), w, ry,
                     facecolor=fc, edgecolor=ec, linewidth=lw, zorder=zorder)
    ax.add_patch(bottom)
    rect = Rectangle((x, y + ry / 2), w, body_h,
                     facecolor=fc, edgecolor="none", zorder=zorder + 0.1)
    ax.add_patch(rect)
    ax.plot([x, x], [y + ry / 2, y + ry / 2 + body_h],
            color=ec, linewidth=lw, zorder=zorder + 0.2)
    ax.plot([x + w, x + w], [y + ry / 2, y + ry / 2 + body_h],
            color=ec, linewidth=lw, zorder=zorder + 0.2)
    top = Ellipse((x + w / 2, y + ry / 2 + body_h), w, ry,
                  facecolor=top_fc, edgecolor=ec, linewidth=lw, zorder=zorder + 0.3)
    ax.add_patch(top)


def build_figure(out_dir):
    # Exact 1:1 physical inches matching IEEE full-width figure (7.12 in)
    W, H = 7.12, 5.20
    fig = plt.figure(figsize=(W, H), dpi=300)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    fig.patch.set_facecolor("#ffffff")

    # =========================================================================
    # OUTER HOST BOUNDARY
    # =========================================================================
    rounded_box(ax, 0.03, 0.03, W - 0.06, H - 0.06, fc="#ffffff", ec="#555555",
                lw=0.95, radius=0.09, ls="--", zorder=0)

    rounded_box(ax, 0.09, H - 0.36, W - 0.18, 0.27, fc="#000000", ec="#000000",
                lw=0.7, radius=0.05, zorder=1)
    ax.text(
        W / 2, H - 0.225,
        "Kernel-Shielded Host | Ubuntu Linux (i7-13650HX, performance) | Docker Bridge",
        ha="center", va="center", fontsize=9.6, fontweight="bold", color="#ffffff", zorder=2,
    )

    # Tier vertical bounds
    tier_y = 1.08
    tier_h = 3.68
    hdr_h = 0.44

    # =========================================================================
    # ZONE 1: EDGE TIER (Kernel-Shielded Gracemont E-Cores)
    # =========================================================================
    ex, ew = 0.09, 3.04
    rounded_box(ax, ex, tier_y, ew, tier_h, fc="#f5f5f5", ec="#111111",
                lw=1.2, radius=0.07, zorder=1)
    rounded_box(ax, ex, tier_y + tier_h - hdr_h, ew, hdr_h, fc="#1f1f1f", ec="#1f1f1f",
                lw=0.7, radius=0.07, zorder=2)
    ax.add_patch(Rectangle((ex, tier_y + tier_h - hdr_h), ew, 0.12, fc="#1f1f1f", ec="none", zorder=2))
    ax.text(ex + ew / 2, tier_y + tier_h - 0.14,
            "EDGE TIER — Shielded E-Cores",
            ha="center", va="center", fontsize=9.6, fontweight="bold", color="#ffffff", zorder=3)
    ax.text(ex + ew / 2, tier_y + tier_h - 0.33,
            "isolcpus / nohz_full / rcu_nocbs = 14,16",
            ha="center", va="center", fontsize=9.0, color="#e5e5e5", zorder=3)

    # --- Container 1: data-generator ---
    gx, gy, gw, gh = ex + 0.07, 3.04, 1.28, 1.20
    rounded_box(ax, gx, gy, gw, gh, fc="#ffffff", ec="#111111", lw=1.05, radius=0.06, zorder=3)
    ax.text(gx + gw / 2, gy + gh - 0.14, "C1: data-generator",
            ha="center", va="center", fontsize=9.1, fontweight="bold", color="#000000", zorder=4)
    pill(ax, gx + 0.05, gy + gh - 0.44, gw - 0.10, 0.21,
         "cpuset 16 (E-Core)", fc="#eaeaea", ec="#444444", tc="#000000", fontsize=9.0, zorder=5)
    ax.text(gx + gw / 2, gy + 0.39,
            "MOT20 (RAM)\n01, 02, 03, 05\n25 FPS (40 ms)",
            ha="center", va="center", fontsize=9.0, color="#111111", linespacing=1.22, zorder=4)

    # --- Shared Persistent Store: SQLite3 WAL ---
    sx, sy, sw, sh = ex + 1.69, 3.02, 1.28, 1.23
    draw_cylinder(ax, sx, sy, sw, sh, fc="#ffffff", top_fc="#dfdfdf", ec="#000000", lw=1.05, zorder=3)
    ax.text(sx + sw / 2, sy + sh - 0.08, "SQLite3 WAL",
            ha="center", va="center", fontsize=9.1, fontweight="bold", color="#000000", zorder=5)
    ax.text(sx + sw / 2, sy + 0.54,
            "edge_buffer.db\nWAL • 1-conn\nidx(status, id)\n0% data loss",
            ha="center", va="center", fontsize=9.0, color="#111111", linespacing=1.22, zorder=5)

    # Arrow: data-generator -> SQLite3 WAL
    arrow(ax, gx + gw + 0.02, gy + 0.52, sx - 0.02, gy + 0.52, color="#000000", lw=1.4, ms=9.5)
    ax.text((gx + gw + sx) / 2, gy + 0.80, "25\nFPS",
            ha="center", va="center", fontsize=9.0, fontweight="bold", color="#000000",
            linespacing=1.05, zorder=6)

    # --- Container 2: edge-daemon (Go 1.23) ---
    dx, dy, dw, dh = ex + 0.07, 1.16, ew - 0.14, 1.46
    rounded_box(ax, dx, dy, dw, dh, fc="#ffffff", ec="#111111", lw=1.15, radius=0.06, zorder=3)
    ax.text(dx + 0.08, dy + dh - 0.14, "C2: edge-daemon (Go 1.23)",
            ha="left", va="center", fontsize=9.3, fontweight="bold", color="#000000", zorder=4)
    pill(ax, dx + 0.07, dy + dh - 0.43, dw - 0.14, 0.21,
         "cpuset 14  •  Hard Cgroup: 1.0 vCPU / 512 MB",
         fc="#e0e0e0", ec="#222222", tc="#000000", fontsize=9.0, lw=0.9, zorder=5)

    # Sub-module A: ACK-Gated Loop
    rounded_box(ax, dx + 0.07, dy + 0.07, 1.38, 0.90, fc="#fafafa", ec="#555555", lw=0.85, radius=0.04, zorder=4)
    ax.text(dx + 0.76, dy + 0.84, "ACK-Gated Loop",
            ha="center", va="center", fontsize=9.0, fontweight="bold", color="#000000", zorder=5)
    ax.text(dx + 0.76, dy + 0.41,
            "• Poll ≤ B rows\n• O(B) Go heap\n• 2s ACK / 50ms",
            ha="center", va="center", fontsize=9.0, color="#111111", linespacing=1.22, zorder=5)

    # Sub-module B: Equalized 2x2+1 Drivers
    rounded_box(ax, dx + 1.51, dy + 0.07, 1.32, 0.90, fc="#fafafa", ec="#555555", lw=0.85, radius=0.04, zorder=4)
    ax.text(dx + 2.17, dy + 0.84, "2×2+1 Drivers",
            ha="center", va="center", fontsize=9.0, fontweight="bold", color="#000000", zorder=5)
    ax.text(dx + 2.17, dy + 0.41,
            "MQTT (JSON/Proto)\nREST (JSON/Proto)\ngRPC (Proto/H2)",
            ha="center", va="center", fontsize=9.0, color="#111111", linespacing=1.22, zorder=5)

    # Vertical arrows between SQLite3 WAL and edge-daemon
    mid_y = (sy + dy + dh) / 2
    arrow(ax, sx + 0.28, sy - 0.01, sx + 0.28, dy + dh + 0.01, color="#000000", lw=1.35, ms=9.0)
    ax.text(sx + 0.19, mid_y, "LIMIT B", ha="right", va="center", fontsize=9.0, fontweight="bold",
            color="#000000", zorder=6)
    arrow(ax, sx + 0.96, dy + dh + 0.01, sx + 0.96, sy - 0.01, color="#000000", lw=1.35, ms=9.0, ls="--")
    ax.text(sx + 1.03, mid_y, "ACK", ha="left", va="center", fontsize=9.0, fontweight="bold",
            color="#000000", zorder=6)

    # =========================================================================
    # ZONE 2: NETWORK IMPAIRMENT PROXY TIER (P-Core 1)
    # =========================================================================
    px, pw = 3.55, 1.56
    rounded_box(ax, px, tier_y, pw, tier_h, fc="#f5f5f5", ec="#111111",
                lw=1.2, radius=0.07, zorder=1)
    rounded_box(ax, px, tier_y + tier_h - hdr_h, pw, hdr_h, fc="#1f1f1f", ec="#1f1f1f",
                lw=0.7, radius=0.07, zorder=2)
    ax.add_patch(Rectangle((px, tier_y + tier_h - hdr_h), pw, 0.12, fc="#1f1f1f", ec="none", zorder=2))
    ax.text(px + pw / 2, tier_y + tier_h - 0.14,
            "NETWORK PROXY",
            ha="center", va="center", fontsize=9.4, fontweight="bold", color="#ffffff", zorder=3)
    ax.text(px + pw / 2, tier_y + tier_h - 0.33,
            "P-Core 1 • L4 Shaping",
            ha="center", va="center", fontsize=9.0, color="#e5e5e5", zorder=3)

    # --- Container 3: Toxiproxy v2.9.0 ---
    tx, ty, tw, th = px + 0.07, 1.16, pw - 0.14, 3.08
    rounded_box(ax, tx, ty, tw, th, fc="#ffffff", ec="#111111", lw=1.1, radius=0.06, zorder=3)
    ax.text(tx + tw / 2, ty + th - 0.14, "C3: Toxiproxy v2.9",
            ha="center", va="center", fontsize=9.1, fontweight="bold", color="#000000", zorder=4)
    pill(ax, tx + 0.06, ty + th - 0.43, tw - 0.12, 0.21,
         "cpuset 2 • :8474", fc="#eaeaea", ec="#444444", tc="#000000", fontsize=9.0, zorder=5)

    rounded_box(ax, tx + 0.06, ty + 1.66, tw - 0.12, 0.92, fc="#fafafa", ec="#555555", lw=0.85, radius=0.04, zorder=4)
    ax.text(tx + tw / 2, ty + 2.45, "Fault Cycle",
            ha="center", va="center", fontsize=9.0, fontweight="bold", color="#000000", zorder=5)
    ax.text(tx + tw / 2, ty + 2.02,
            "P1: Online\nP2: 0 kbps Drop\nP3: Storm Drain",
            ha="center", va="center", fontsize=9.0, color="#111111", linespacing=1.22, zorder=5)

    rounded_box(ax, tx + 0.06, ty + 0.56, tw - 0.12, 1.03, fc="#fafafa", ec="#555555", lw=0.85, radius=0.04, zorder=4)
    ax.text(tx + tw / 2, ty + 1.46, "Link Profiles",
            ha="center", va="center", fontsize=9.0, fontweight="bold", color="#000000", zorder=5)
    ax.text(tx + tw / 2, ty + 0.96,
            "LAN: 0 ms\n4G: 20M, 15ms\n3G: 10M, 30ms\nSat: 5M, 60ms",
            ha="center", va="center", fontsize=9.0, color="#111111", linespacing=1.18, zorder=5)

    rounded_box(ax, tx + 0.06, ty + 0.07, tw - 0.12, 0.42, fc="#f2f2f2", ec="#555555", lw=0.85, radius=0.04, zorder=4)
    ax.text(tx + tw / 2, ty + 0.28,
            ":1884 | :8081\n:50052 (L4)",
            ha="center", va="center", fontsize=9.0, color="#111111", linespacing=1.15, zorder=5)

    # =========================================================================
    # ZONE 3: CLOUD TIER (Dedicated Raptor Cove P-Cores)
    # =========================================================================
    cx, cw = 5.51, 1.52
    rounded_box(ax, cx, tier_y, cw, tier_h, fc="#f5f5f5", ec="#111111",
                lw=1.2, radius=0.07, zorder=1)
    rounded_box(ax, cx, tier_y + tier_h - hdr_h, cw, hdr_h, fc="#1f1f1f", ec="#1f1f1f",
                lw=0.7, radius=0.07, zorder=2)
    ax.add_patch(Rectangle((cx, tier_y + tier_h - hdr_h), cw, 0.12, fc="#1f1f1f", ec="none", zorder=2))
    ax.text(cx + cw / 2, tier_y + tier_h - 0.14,
            "CLOUD TIER",
            ha="center", va="center", fontsize=9.4, fontweight="bold", color="#ffffff", zorder=3)
    ax.text(cx + cw / 2, tier_y + tier_h - 0.33,
            "Dedicated P-Cores",
            ha="center", va="center", fontsize=9.0, color="#e5e5e5", zorder=3)

    # --- Container 4: Mosquitto v2 Broker ---
    mx, my, mw, mh = cx + 0.07, 2.94, cw - 0.14, 1.30
    rounded_box(ax, mx, my, mw, mh, fc="#ffffff", ec="#111111", lw=1.1, radius=0.06, zorder=3)
    ax.text(mx + mw / 2, my + mh - 0.14, "C4: Mosquitto v2",
            ha="center", va="center", fontsize=9.1, fontweight="bold", color="#000000", zorder=4)
    pill(ax, mx + 0.06, my + mh - 0.43, mw - 0.12, 0.21,
         "cpuset 6 • :1883", fc="#eaeaea", ec="#444444", tc="#000000", fontsize=9.0, zorder=5)
    ax.text(mx + mw / 2, my + 0.44,
            "MQTT v5 (QoS 1)\nJSON / Protobuf\nACK: PUBACK",
            ha="center", va="center", fontsize=9.0, color="#111111", linespacing=1.22, zorder=4)

    # --- Container 5: Cloud Go Server ---
    gx2, gy2, gw2, gh2 = cx + 0.07, 1.16, cw - 0.14, 1.68
    rounded_box(ax, gx2, gy2, gw2, gh2, fc="#ffffff", ec="#111111", lw=1.1, radius=0.06, zorder=3)
    ax.text(gx2 + gw2 / 2, gy2 + gh2 - 0.14, "C5: Cloud Go",
            ha="center", va="center", fontsize=9.1, fontweight="bold", color="#000000", zorder=4)
    pill(ax, gx2 + 0.06, gy2 + gh2 - 0.43, gw2 - 0.12, 0.21,
         "cpuset 4 (P-Core)", fc="#eaeaea", ec="#444444", tc="#000000", fontsize=9.0, zorder=5)

    rounded_box(ax, gx2 + 0.06, gy2 + 0.66, gw2 - 0.12, 0.52, fc="#fafafa", ec="#555555", lw=0.85, radius=0.04, zorder=4)
    ax.text(gx2 + gw2 / 2, gy2 + 0.92,
            "REST (:8080)\nPOST + 200 ACK",
            ha="center", va="center", fontsize=9.0, color="#111111", linespacing=1.18, zorder=5)

    rounded_box(ax, gx2 + 0.06, gy2 + 0.07, gw2 - 0.12, 0.52, fc="#fafafa", ec="#555555", lw=0.85, radius=0.04, zorder=4)
    ax.text(gx2 + gw2 / 2, gy2 + 0.33,
            "gRPC (:50051)\nH2 Bidi + ACK",
            ha="center", va="center", fontsize=9.0, color="#111111", linespacing=1.18, zorder=5)

    # =========================================================================
    # INTER-TIER ARROWS
    # =========================================================================
    y_fwd = 2.02
    y_ack = 1.54
    arrow(ax, dx + dw + 0.02, y_fwd, tx - 0.02, y_fwd, color="#000000", lw=1.45, ms=9.5)
    ax.text(3.34, y_fwd + 0.18, "Batch", ha="center", va="center", fontsize=9.0, fontweight="bold",
            color="#000000", zorder=7)
    arrow(ax, tx - 0.02, y_ack, dx + dw + 0.02, y_ack, color="#222222", lw=1.25, ms=8.5, ls="--")
    ax.text(3.34, y_ack - 0.18, "ACK", ha="center", va="center", fontsize=9.0, fontweight="bold",
            color="#222222", zorder=7)

    y_mqtt = 3.55
    arrow(ax, tx + tw + 0.02, y_mqtt, mx - 0.02, y_mqtt, color="#000000", lw=1.45, ms=9.0, style="<|-|>")
    ax.text(5.31, y_mqtt + 0.19, "MQTT", ha="center", va="center", fontsize=9.0, fontweight="bold",
            color="#000000", zorder=7)

    y_rest = 2.08
    arrow(ax, tx + tw + 0.02, y_rest, gx2 - 0.02, y_rest, color="#000000", lw=1.45, ms=9.0, style="<|-|>")
    ax.text(5.31, y_rest + 0.19, "REST", ha="center", va="center", fontsize=9.0, fontweight="bold",
            color="#000000", zorder=7)

    y_grpc = 1.49
    arrow(ax, tx + tw + 0.02, y_grpc, gx2 - 0.02, y_grpc, color="#000000", lw=1.45, ms=9.0, style="<|-|>")
    ax.text(5.31, y_grpc - 0.19, "gRPC", ha="center", va="center", fontsize=9.0, fontweight="bold",
            color="#000000", zorder=7)

    # =========================================================================
    # BOTTOM OBSERVABILITY & ORCHESTRATION STRIP
    # =========================================================================
    rounded_box(ax, 0.09, 0.11, 3.04, 0.72, fc="#f5f5f5", ec="#222222", lw=0.95, radius=0.05, zorder=2)
    ax.text(1.61, 0.67, "Host Telemetry Profiler (Non-Intrusive)",
            ha="center", va="center", fontsize=9.2, fontweight="bold", color="#000000", zorder=3)
    ax.text(1.61, 0.34,
            "/proc & cgroup @ 100 ms (P3) • 250 ms (P1–2)\nMicro-latencies: $T_{\\mathrm{read}}$, $T_{\\mathrm{ser}}$, $T_{\\mathrm{net}}$, $T_{\\mathrm{upd}}$",
            ha="center", va="center", fontsize=9.0, color="#111111", linespacing=1.22, zorder=3)
    arrow(ax, 1.61, 1.15, 1.61, 0.84, color="#222222", lw=1.2, ms=8.5, ls=":")
    ax.text(1.69, 0.96, "100 ms", ha="left", va="center", fontsize=9.0, color="#222222", style="italic", zorder=6)

    rounded_box(ax, 3.55, 0.11, 3.48, 0.72, fc="#f5f5f5", ec="#222222", lw=0.95, radius=0.05, zorder=2)
    ax.text(5.29, 0.67, "Automated Orchestrator (main.py)",
            ha="center", va="center", fontsize=9.2, fontweight="bold", color="#000000", zorder=3)
    ax.text(5.29, 0.34,
            "Two-Stage Factorial Design (175 Runs: C0–C4)\nBlackout & Link Shaping via Toxiproxy API :8474",
            ha="center", va="center", fontsize=9.0, color="#111111", linespacing=1.22, zorder=3)
    arrow(ax, 4.33, 0.84, 4.33, 1.15, color="#222222", lw=1.2, ms=8.5, ls=":")
    ax.text(4.41, 0.96, "API :8474", ha="left", va="center", fontsize=9.0, color="#222222", style="italic", zorder=6)

    os.makedirs(out_dir, exist_ok=True)
    png_path = os.path.join(out_dir, "fig1_decoupled_architecture.png")
    pdf_path = os.path.join(out_dir, "fig1_decoupled_architecture.pdf")
    plt.savefig(png_path, dpi=300, facecolor="#ffffff")
    plt.savefig(pdf_path, facecolor="#ffffff")
    plt.close(fig)
    print(f"Saved: {png_path}")
    print(f"Saved: {pdf_path}")


def main():
    parser = argparse.ArgumentParser(description="Generate Fig. 1 decoupled five-container architecture diagram (B&W).")
    parser.add_argument("--figures-dir", type=str, default=DEFAULT_FIGURES_DIR, help="Output directory for figures")
    args = parser.parse_args()
    build_figure(args.figures_dir)


if __name__ == "__main__":
    main()

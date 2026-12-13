#!/usr/bin/env python3
"""
Generate Fig. 1: Decoupled Five-Container Architecture Diagram
for the IEEE Manuscript:
"Post-Blackout Telemetry Synchronization Across the Edge-Cloud Continuum"

Outputs publication-ready 300 DPI PNG and vector PDF into <figures-dir> (default: src/figures/).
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
    "font.family": "DejaVu Sans",
    "mathtext.fontset": "dejavusans",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def rounded_box(ax, x, y, w, h, fc="#ffffff", ec="#334155", lw=1.2,
                radius=0.8, ls="-", zorder=2, alpha=1.0):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.0,rounding_size={radius}",
        facecolor=fc, edgecolor=ec, linewidth=lw, linestyle=ls,
        zorder=zorder, alpha=alpha
    )
    ax.add_patch(patch)
    return patch


def pill(ax, x, y, w, h, text, fc="#e2e8f0", ec="none", tc="#0f172a",
         fontsize=6.6, weight="bold", lw=0.85, zorder=6):
    rounded_box(ax, x, y, w, h, fc=fc, ec=ec, lw=lw, radius=h * 0.44, zorder=zorder)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            fontsize=fontsize, fontweight=weight, color=tc, zorder=zorder + 1)


def arrow(ax, x1, y1, x2, y2, color="#334155", lw=1.6, style="-|>",
          ms=11, ls="-", rad=0.0, zorder=5):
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


def draw_cylinder(ax, x, y, w, h, fc="#f0fdf4", top_fc="#bbf7d0",
                  ec="#15803d", lw=1.35, zorder=3):
    """Draw a clean vector database cylinder for SQLite3 WAL."""
    ry = 1.65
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
    fig, ax = plt.subplots(figsize=(14.6, 6.8), dpi=300)
    ax.set_xlim(0, 128)
    ax.set_ylim(0, 58)
    ax.axis("off")
    fig.patch.set_facecolor("#ffffff")

    # =========================================================================
    # OUTER HOST BOUNDARY
    # =========================================================================
    rounded_box(ax, 0.8, 0.8, 126.4, 56.4, fc="#fafbfd", ec="#94a3b8",
                lw=1.1, radius=1.2, ls="--", zorder=0)

    rounded_box(ax, 2.0, 52.8, 124.0, 3.2, fc="#0f172a", ec="#0f172a",
                lw=0.8, radius=0.65, zorder=1)
    ax.text(
        64.0, 54.4,
        "Kernel-Shielded Testbed Host  |  Ubuntu Linux (Intel Core i7-13650HX, performance governor)  |  Docker Bridge: poc_edge_cloud_net",
        ha="center", va="center", fontsize=8.8, fontweight="bold", color="#f8fafc", zorder=2
    )

    # =========================================================================
    # ZONE 1: EDGE TIER (Kernel-Shielded Gracemont E-Cores)
    # =========================================================================
    ex, ey, ew, eh = 2.0, 9.0, 52.0, 42.2
    rounded_box(ax, ex, ey, ew, eh, fc="#f0f9ff", ec="#0284c7",
                lw=1.5, radius=1.0, zorder=1)
    rounded_box(ax, ex, ey + eh - 4.6, ew, 4.6, fc="#0369a1", ec="#0369a1",
                lw=0.8, radius=0.95, zorder=2)
    ax.add_patch(Rectangle((ex, ey + eh - 4.6), ew, 1.3, fc="#0369a1", ec="none", zorder=2))
    ax.text(ex + ew / 2, ey + eh - 1.65,
            "EDGE TIER — Kernel-Shielded Gracemont E-Cores",
            ha="center", va="center", fontsize=9.1, fontweight="bold", color="#ffffff", zorder=3)
    ax.text(ex + ew / 2, ey + eh - 3.55,
            "Boot isolation: isolcpus=14,16   nohz_full=14,16   rcu_nocbs=14,16",
            ha="center", va="center", fontsize=7.2, color="#bae6fd", family="DejaVu Sans Mono", zorder=3)

    # --- Container 1: data-generator ---
    gx, gy, gw, gh = 3.5, 32.8, 22.0, 12.2
    rounded_box(ax, gx, gy, gw, gh, fc="#ffffff", ec="#0369a1", lw=1.35, radius=0.75, zorder=3)
    ax.text(gx + gw / 2, gy + gh - 1.35, "Container 1: data-generator",
            ha="center", va="center", fontsize=8.0, fontweight="bold", color="#0c4a6e", zorder=4)
    pill(ax, gx + 1.1, gy + gh - 4.0, gw - 2.2, 1.85,
         "cpuset 16 • E-Core Cluster 2 L2",
         fc="#e0f2fe", ec="#7dd3fc", tc="#0369a1", fontsize=6.4, zorder=5)
    ax.text(gx + gw / 2, gy + 4.35,
            "MOT20 Crowd Telemetry (RAM)\n(MOT20-01, 02, 03, 05)\nDeterministic 25.0 FPS Injector\n(1 frame tx / 40 ms)",
            ha="center", va="center", fontsize=6.9, color="#334155", linespacing=1.42, zorder=4)

    # --- Shared Persistent Store: SQLite3 WAL ---
    sx, sy, sw, sh = 31.2, 32.4, 21.3, 12.8
    draw_cylinder(ax, sx, sy, sw, sh, fc="#f0fdf4", top_fc="#bbf7d0", ec="#15803d", lw=1.35, zorder=3)
    ax.text(sx + sw / 2, sy + sh - 0.85, "SQLite3 WAL Buffer",
            ha="center", va="center", fontsize=7.5, fontweight="bold", color="#14532d", zorder=5)
    ax.text(sx + sw / 2, sy + 9.65, "/data/edge_buffer.db",
            ha="center", va="center", fontsize=6.5, color="#166534", family="DejaVu Sans Mono", zorder=5)
    ax.text(sx + sw / 2, sy + 5.15,
            "Table: telemetry_buffer\njournal_mode=WAL • sync=NORMAL\nMaxOpenConns=1 • idx(status, id)\nPENDING → SYNCED (0% loss)",
            ha="center", va="center", fontsize=6.25, color="#1e293b", linespacing=1.45, zorder=5)

    # Arrow: data-generator -> SQLite3 WAL
    arrow(ax, gx + gw + 0.15, gy + 6.1, sx - 0.15, gy + 6.1, color="#15803d", lw=1.7, ms=12)
    ax.text((gx + gw + sx) / 2, gy + 7.9, "Append\n25 FPS",
            ha="center", va="center", fontsize=6.8, fontweight="bold", color="#15803d", zorder=6)

    # --- Container 2: edge-daemon (Go 1.23) ---
    dx, dy, dw, dh = 3.5, 10.6, 49.0, 16.0
    rounded_box(ax, dx, dy, dw, dh, fc="#ffffff", ec="#0369a1", lw=1.5, radius=0.8, zorder=3)
    ax.text(dx + 1.4, dy + dh - 1.45, "Container 2: edge-daemon (Go 1.23)",
            ha="left", va="center", fontsize=8.3, fontweight="bold", color="#0c4a6e", zorder=4)
    pill(ax, dx + 1.4, dy + dh - 4.05, 22.8, 1.85,
         "cpuset 14 • E-Core Cluster 1 L2",
         fc="#e0f2fe", ec="#7dd3fc", tc="#0369a1", fontsize=6.5, zorder=5)
    pill(ax, dx + 25.0, dy + dh - 4.05, 22.6, 1.85,
         "Hard Cgroup: 1.0 vCPU / 512 MB RAM",
         fc="#fee2e2", ec="#fca5a5", tc="#991b1b", fontsize=6.5, zorder=5)

    # Sub-module A inside edge-daemon: ACK-Gated Loop
    rounded_box(ax, dx + 1.2, dy + 1.2, 22.6, 9.9, fc="#f8fafc", ec="#cbd5e1", lw=1.0, radius=0.5, zorder=4)
    ax.text(dx + 12.5, dy + 9.8, "ACK-Gated Bounded-Batch Loop",
            ha="center", va="center", fontsize=7.2, fontweight="bold", color="#1e293b", zorder=5)
    ax.text(dx + 12.5, dy + 5.1,
            "• Poll ≤ B oldest PENDING rows\n• Heap strictly bounded to $\\mathcal{O}(B)$\n• 2 s publish / RPC timeout\n• 50 ms retry + socket reset",
            ha="center", va="center", fontsize=6.6, color="#334155", linespacing=1.45, zorder=5)

    # Sub-module B inside edge-daemon: Equalized 2x2+1 Drivers
    rounded_box(ax, dx + 24.8, dy + 1.2, 23.0, 9.9, fc="#f8fafc", ec="#cbd5e1", lw=1.0, radius=0.5, zorder=4)
    ax.text(dx + 36.3, dy + 9.8, "Equalized 2×2+1 Protocol Drivers",
            ha="center", va="center", fontsize=7.2, fontweight="bold", color="#1e293b", zorder=5)

    pill(ax, dx + 25.8, dy + 6.6, 10.1, 1.95, "MQTT_JSON",
         fc="#fee2e2", ec="#e41a1c", tc="#991b1b", fontsize=6.7, lw=1.0, zorder=6)
    pill(ax, dx + 36.7, dy + 6.6, 10.1, 1.95, "MQTT_PROTO",
         fc="#ffedd5", ec="#ff7f00", tc="#9a3412", fontsize=6.7, lw=1.0, zorder=6)
    pill(ax, dx + 25.8, dy + 4.15, 10.1, 1.95, "REST_JSON",
         fc="#f3e8ff", ec="#984ea3", tc="#581c87", fontsize=6.7, lw=1.0, zorder=6)
    pill(ax, dx + 36.7, dy + 4.15, 10.1, 1.95, "REST_PROTO",
         fc="#dcfce7", ec="#4daf4a", tc="#14532d", fontsize=6.7, lw=1.0, zorder=6)
    pill(ax, dx + 28.4, dy + 1.7, 15.8, 1.95, "GRPC_PROTO (HTTP/2)",
         fc="#dbeafe", ec="#377eb8", tc="#1e3a8a", fontsize=6.7, lw=1.0, zorder=6)

    # Vertical arrows between SQLite3 WAL and edge-daemon
    mid_y = (sy + dy + dh) / 2
    arrow(ax, sx + 4.5, sy - 0.12, sx + 4.5, dy + dh + 0.12, color="#0369a1", lw=1.65, ms=11)
    ax.text(sx + 3.8, mid_y, "ORDER BY id ASC\nLIMIT B (Read)",
            ha="right", va="center", fontsize=6.5, fontweight="bold", color="#0369a1",
            bbox=dict(boxstyle="round,pad=0.22", fc="#f0f9ff", ec="none", alpha=0.95), zorder=6)
    arrow(ax, sx + 12.6, dy + dh + 0.12, sx + 12.6, sy - 0.12, color="#15803d", lw=1.65, ms=11)
    ax.text(sx + 13.3, mid_y, "SET 'SYNCED'\n(Post-ACK)",
            ha="left", va="center", fontsize=6.5, fontweight="bold", color="#15803d",
            bbox=dict(boxstyle="round,pad=0.22", fc="#f0f9ff", ec="none", alpha=0.95), zorder=6)

    # =========================================================================
    # ZONE 2: NETWORK IMPAIRMENT PROXY TIER (P-Core 1)
    # =========================================================================
    px, py, pw, ph = 62.0, 9.0, 26.0, 42.2
    rounded_box(ax, px, py, pw, ph, fc="#fffbeb", ec="#d97706",
                lw=1.5, radius=1.0, zorder=1)
    rounded_box(ax, px, py + ph - 4.6, pw, 4.6, fc="#b45309", ec="#b45309",
                lw=0.8, radius=0.95, zorder=2)
    ax.add_patch(Rectangle((px, py + ph - 4.6), pw, 1.3, fc="#b45309", ec="none", zorder=2))
    ax.text(px + pw / 2, py + ph - 1.65,
            "NETWORK PROXY — P-Core 1",
            ha="center", va="center", fontsize=8.9, fontweight="bold", color="#ffffff", zorder=3)
    ax.text(px + pw / 2, py + ph - 3.55,
            "Layer-4 Traffic & Fault Shaping",
            ha="center", va="center", fontsize=7.2, color="#fde68a", zorder=3)

    # --- Container 3: Toxiproxy v2.9.0 ---
    tx, ty, tw, th = px + 1.4, 10.6, pw - 2.8, 34.4
    rounded_box(ax, tx, ty, tw, th, fc="#ffffff", ec="#d97706", lw=1.45, radius=0.8, zorder=3)
    ax.text(tx + tw / 2, ty + th - 1.5, "Container 3: Toxiproxy v2.9.0",
            ha="center", va="center", fontsize=8.0, fontweight="bold", color="#78350f", zorder=4)
    pill(ax, tx + 1.1, ty + th - 4.1, tw - 2.2, 1.85,
         "cpuset 2  •  Control API :8474",
         fc="#fef3c7", ec="#fcd34d", tc="#92400e", fontsize=6.5, zorder=5)

    rounded_box(ax, tx + 1.1, ty + 21.8, tw - 2.2, 7.1, fc="#fef2f2", ec="#fca5a5", lw=1.0, radius=0.5, zorder=4)
    ax.text(tx + tw / 2, ty + 27.55, "Blackout & Recovery Cycle",
            ha="center", va="center", fontsize=7.2, fontweight="bold", color="#991b1b", zorder=5)
    ax.text(tx + tw / 2, ty + 24.4,
            "P1: Steady Online Flow\nP2: 0 kbps Complete Blackout\nP3: Post-Outage Storm Drain",
            ha="center", va="center", fontsize=6.7, color="#7f1d1d", linespacing=1.45, zorder=5)

    rounded_box(ax, tx + 1.1, ty + 8.0, tw - 2.2, 12.6, fc="#fffbeb", ec="#fcd34d", lw=1.0, radius=0.5, zorder=4)
    ax.text(tx + tw / 2, ty + 19.25, "Emulated Link Profiles",
            ha="center", va="center", fontsize=7.2, fontweight="bold", color="#78350f", zorder=5)
    ax.text(tx + tw / 2, ty + 13.3,
            "• Uncapped LAN (0 ms RTT)\n• 4G LTE: 20 Mbps, 15±3 ms\n• Degraded 3G: 10 Mbps, 30±6 ms\n• Satellite LEO: 5 Mbps, 60±12 ms",
            ha="center", va="center", fontsize=6.6, color="#451a03", linespacing=1.62, zorder=5)

    rounded_box(ax, tx + 1.1, ty + 1.2, tw - 2.2, 5.6, fc="#f8fafc", ec="#cbd5e1", lw=1.0, radius=0.5, zorder=4)
    ax.text(tx + tw / 2, ty + 5.5, "L4 Proxy Forwarders",
            ha="center", va="center", fontsize=7.0, fontweight="bold", color="#334155", zorder=5)
    ax.text(tx + tw / 2, ty + 3.0,
            ":1884 (MQTT) | :8081 (REST)\n:50052 (gRPC HTTP/2)",
            ha="center", va="center", fontsize=6.5, color="#1e293b", family="DejaVu Sans Mono", linespacing=1.42, zorder=5)

    # =========================================================================
    # ZONE 3: CLOUD TIER (Dedicated Raptor Cove P-Cores)
    # =========================================================================
    cx, cy, cw, ch = 97.4, 9.0, 28.6, 42.2
    rounded_box(ax, cx, cy, cw, ch, fc="#eef2ff", ec="#4338ca",
                lw=1.5, radius=1.0, zorder=1)
    rounded_box(ax, cx, cy + ch - 4.6, cw, 4.6, fc="#3730a3", ec="#3730a3",
                lw=0.8, radius=0.95, zorder=2)
    ax.add_patch(Rectangle((cx, cy + ch - 4.6), cw, 1.3, fc="#3730a3", ec="none", zorder=2))
    ax.text(cx + cw / 2, cy + ch - 1.65,
            "CLOUD TIER — Dedicated P-Cores",
            ha="center", va="center", fontsize=8.9, fontweight="bold", color="#ffffff", zorder=3)
    ax.text(cx + cw / 2, cy + ch - 3.55,
            "Raptor Cove P-Cores (Cloud Ingestion)",
            ha="center", va="center", fontsize=7.2, color="#c7d2fe", zorder=3)

    # --- Container 4: Mosquitto v2 Broker ---
    mx, my, mw, mh = cx + 1.4, 30.8, cw - 2.8, 14.2
    rounded_box(ax, mx, my, mw, mh, fc="#ffffff", ec="#ea580c", lw=1.45, radius=0.8, zorder=3)
    ax.text(mx + mw / 2, my + mh - 1.5, "Container 4: Mosquitto v2 Broker",
            ha="center", va="center", fontsize=8.0, fontweight="bold", color="#9a3412", zorder=4)
    pill(ax, mx + 1.1, my + mh - 4.1, mw - 2.2, 1.85,
         "cpuset 6 • P-Core 3 • Port :1883",
         fc="#ffedd5", ec="#fdba74", tc="#9a3412", fontsize=6.4, zorder=5)
    ax.text(mx + mw / 2, my + 4.9,
            "MQTT v5 TCP Broker (QoS 1)\nPayloads: JSON & Binary Protobuf\nApp-Layer ACK: PUBACK\n(ReasonCode < 0x80)",
            ha="center", va="center", fontsize=6.9, color="#334155", linespacing=1.45, zorder=4)

    # --- Container 5: Cloud Go Server ---
    gx2, gy2, gw2, gh2 = cx + 1.4, 10.6, cw - 2.8, 18.2
    rounded_box(ax, gx2, gy2, gw2, gh2, fc="#ffffff", ec="#2563eb", lw=1.45, radius=0.8, zorder=3)
    ax.text(gx2 + gw2 / 2, gy2 + gh2 - 1.5, "Container 5: Cloud Go Server",
            ha="center", va="center", fontsize=8.0, fontweight="bold", color="#1e3a8a", zorder=4)
    pill(ax, gx2 + 1.1, gy2 + gh2 - 4.1, gw2 - 2.2, 1.85,
         "cpuset 4  •  P-Core 2",
         fc="#dbeafe", ec="#93c5fd", tc="#1e3a8a", fontsize=6.5, zorder=5)

    rounded_box(ax, gx2 + 1.1, gy2 + 7.4, gw2 - 2.2, 5.5, fc="#f0fdf4", ec="#86efac", lw=1.0, radius=0.5, zorder=4)
    ax.text(gx2 + gw2 / 2, gy2 + 11.5, "HTTP/1.1 REST  (:8080)",
            ha="center", va="center", fontsize=7.2, fontweight="bold", color="#14532d", zorder=5)
    ax.text(gx2 + gw2 / 2, gy2 + 9.05, "POST Keep-Alive (JSON / Protobuf)\nApp-Layer ACK: HTTP 200 OK + Ack",
            ha="center", va="center", fontsize=6.5, color="#1e293b", linespacing=1.40, zorder=5)

    rounded_box(ax, gx2 + 1.1, gy2 + 1.2, gw2 - 2.2, 5.5, fc="#eff6ff", ec="#93c5fd", lw=1.0, radius=0.5, zorder=4)
    ax.text(gx2 + gw2 / 2, gy2 + 5.3, "gRPC HTTP/2 Stream  (:50051)",
            ha="center", va="center", fontsize=7.2, fontweight="bold", color="#1e3a8a", zorder=5)
    ax.text(gx2 + gw2 / 2, gy2 + 2.85, "Bidi StreamBatches (Protobuf)\nApp-Layer ACK: TelemetryAck",
            ha="center", va="center", fontsize=6.5, color="#1e293b", linespacing=1.40, zorder=5)

    # =========================================================================
    # INTER-TIER ARROWS
    # =========================================================================
    y_fwd = 19.8
    y_ack = 16.0
    arrow(ax, dx + dw + 0.15, y_fwd, tx - 0.15, y_fwd, color="#0f172a", lw=1.85, ms=12)
    ax.text(58.0, y_fwd + 2.4, "Batched\nTelemetry",
            ha="center", va="center", fontsize=6.8, fontweight="bold", color="#0f172a",
            bbox=dict(boxstyle="round,pad=0.25", fc="#ffffff", ec="#cbd5e1", lw=0.8), zorder=7)
    arrow(ax, tx - 0.15, y_ack, dx + dw + 0.15, y_ack, color="#475569", lw=1.45, ms=10, ls="--")
    ax.text(58.0, y_ack - 2.3, "App-Layer\nACKs",
            ha="center", va="center", fontsize=6.7, fontweight="bold", color="#475569",
            bbox=dict(boxstyle="round,pad=0.25", fc="#ffffff", ec="#cbd5e1", lw=0.8), zorder=7)

    y_mqtt = 37.8
    arrow(ax, tx + tw + 0.15, y_mqtt, mx - 0.15, y_mqtt, color="#ea580c", lw=1.85, ms=12, style="<|-|>")
    ax.text(92.7, y_mqtt + 2.45, "MQTT v5 QoS 1\n:1884 → :1883",
            ha="center", va="center", fontsize=6.05, fontweight="bold", color="#9a3412",
            bbox=dict(boxstyle="round,pad=0.20", fc="#fff7ed", ec="#fdba74", lw=0.8), zorder=7)

    y_rest = 20.8
    arrow(ax, tx + tw + 0.15, y_rest, gx2 - 0.15, y_rest, color="#16a34a", lw=1.85, ms=12, style="<|-|>")
    ax.text(92.7, y_rest + 2.45, "HTTP/1.1 REST\n:8081 → :8080",
            ha="center", va="center", fontsize=6.05, fontweight="bold", color="#166534",
            bbox=dict(boxstyle="round,pad=0.20", fc="#f0fdf4", ec="#86efac", lw=0.8), zorder=7)

    y_grpc = 14.5
    arrow(ax, tx + tw + 0.15, y_grpc, gx2 - 0.15, y_grpc, color="#2563eb", lw=1.85, ms=12, style="<|-|>")
    ax.text(92.7, y_grpc - 2.55, "gRPC HTTP/2\n:50052 → :50051",
            ha="center", va="center", fontsize=6.05, fontweight="bold", color="#1e40af",
            bbox=dict(boxstyle="round,pad=0.20", fc="#eff6ff", ec="#93c5fd", lw=0.8), zorder=7)

    # =========================================================================
    # BOTTOM OBSERVABILITY & ORCHESTRATION STRIP
    # =========================================================================
    rounded_box(ax, 2.0, 2.0, 52.0, 4.9, fc="#f1f5f9", ec="#64748b", lw=1.1, radius=0.65, zorder=2)
    ax.text(28.0, 5.75,
            "High-Resolution Telemetry Profiler (Host-Side, Non-Intrusive)",
            ha="center", va="center", fontsize=7.5, fontweight="bold", color="#0f172a", zorder=3)
    ax.text(28.0, 3.6,
            "/proc & Docker cgroup @ 100 ms (10 Hz, Phase 3) • 250 ms (Phases 1–2)\n"
            "Per-batch micro-latencies: $T_{\\mathrm{read}}$, $T_{\\mathrm{ser}}$, $T_{\\mathrm{net}}$, $T_{\\mathrm{upd}}$",
            ha="center", va="center", fontsize=6.55, color="#334155", linespacing=1.38, zorder=3)
    arrow(ax, 28.0, 10.55, 28.0, 6.95, color="#475569", lw=1.4, ms=10, ls=":")
    ax.text(28.7, 8.0, "100 ms sample", ha="left", va="center", fontsize=6.1, color="#475569", style="italic", zorder=6)

    rounded_box(ax, 62.0, 2.0, 64.0, 4.9, fc="#f1f5f9", ec="#64748b", lw=1.1, radius=0.65, zorder=2)
    ax.text(94.0, 5.75,
            "Automated Experiment Orchestrator (main.py)",
            ha="center", va="center", fontsize=7.5, fontweight="bold", color="#0f172a", zorder=3)
    ax.text(94.0, 3.6,
            "Two-Stage Sequential Design (175 Controlled Runs: C0–C4) • Fixed Seeds (42–44)\n"
            "Programmatic Blackout & Link Shaping Control via Toxiproxy REST API (:8474)",
            ha="center", va="center", fontsize=6.55, color="#334155", linespacing=1.38, zorder=3)
    arrow(ax, 75.0, 6.95, 75.0, 10.55, color="#b45309", lw=1.4, ms=10, ls=":")
    ax.text(75.7, 8.0, "API :8474", ha="left", va="center", fontsize=6.1, color="#92400e", style="italic", zorder=6)

    os.makedirs(out_dir, exist_ok=True)
    png_path = os.path.join(out_dir, "fig1_decoupled_architecture.png")
    pdf_path = os.path.join(out_dir, "fig1_decoupled_architecture.pdf")
    plt.savefig(png_path, dpi=300, bbox_inches="tight", pad_inches=0.14, facecolor="#ffffff")
    plt.savefig(pdf_path, bbox_inches="tight", pad_inches=0.14, facecolor="#ffffff")
    plt.close(fig)
    print(f"Saved: {png_path}")
    print(f"Saved: {pdf_path}")


def main():
    parser = argparse.ArgumentParser(description="Generate Fig. 1 decoupled five-container architecture diagram.")
    parser.add_argument("--figures-dir", type=str, default=DEFAULT_FIGURES_DIR, help="Output directory for figures")
    args = parser.parse_args()
    build_figure(args.figures_dir)


if __name__ == "__main__":
    main()

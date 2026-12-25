#!/usr/bin/env python3
import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns

DATE_SUFFIX = "07-11-2026"
RAW_CSV = f"results/benchmark_raw_{DATE_SUFFIX}.csv"
AGG_CSV = f"results/benchmark_aggregated_{DATE_SUFFIX}.csv"
OUTPUT_DIR = "paper/figures"

os.makedirs(OUTPUT_DIR, exist_ok=True)

df_raw = pd.read_csv(RAW_CSV)
df_agg = pd.read_csv(AGG_CSV)

df_raw['Protocol'] = df_raw['protocol'].str.upper().replace({'REST': 'REST', 'GRAPHQL': 'GraphQL', 'GRPC': 'gRPC'})
df_raw['Network'] = df_raw['network'].str.capitalize()

summary_df = df_agg.copy()
summary_df['Protocol'] = summary_df['protocol'].str.upper().replace({'REST': 'REST', 'GRAPHQL': 'GraphQL', 'GRPC': 'gRPC'})
summary_df['Network'] = summary_df['network'].str.capitalize()
summary_df['mean_success_rate'] = 100.0 - summary_df['mean_error_rate']

ORDER_NET = ["Baseline", "Medium", "Poor"]
ORDER_PROTO = ["REST", "GraphQL", "gRPC"]
PALETTE = {"REST": "#0284c7", "GraphQL": "#c026d3", "gRPC": "#16a34a"}

# Exact 1:1 IEEE \textwidth = 7.16 inches so >= 9pt fonts render at >= 90% of 10pt IEEE body text
FIG_W = 7.16
FIG_H = 2.75
TITLE_FS = 10.5
LABEL_FS = 10.0
TICK_FS = 9.5
LEGEND_FS = 9.2
ANNOT_FS = 9.0

sns.set_theme(style="whitegrid")
plt.rcParams['font.sans-serif'] = 'Helvetica, Arial, DejaVu Sans'
plt.rcParams['pdf.fonttype'] = 42
plt.rcParams['ps.fonttype'] = 42
plt.rcParams['axes.titlesize'] = TITLE_FS
plt.rcParams['axes.labelsize'] = LABEL_FS
plt.rcParams['xtick.labelsize'] = TICK_FS
plt.rcParams['ytick.labelsize'] = TICK_FS
plt.rcParams['legend.fontsize'] = LEGEND_FS
plt.rcParams['legend.title_fontsize'] = LEGEND_FS

def style_axes(ax, title, ylabel, xlabel):
    ax.set_title(title, fontsize=TITLE_FS, fontweight='bold', pad=8)
    ax.set_ylabel(ylabel, fontsize=LABEL_FS)
    ax.set_xlabel(xlabel, fontsize=LABEL_FS)
    ax.tick_params(axis='both', labelsize=TICK_FS)

def add_top_legend(fig, ax, ncol=3):
    handles, labels = ax.get_legend_handles_labels()
    for a in fig.axes:
        if a.get_legend() is not None:
            a.get_legend().remove()
    fig.legend(handles, labels, loc='upper center', bbox_to_anchor=(0.5, 1.04),
               ncol=ncol, frameon=True, fontsize=LEGEND_FS)

# 1. Latency
fig, axes = plt.subplots(1, 2, figsize=(FIG_W, FIG_H))
for idx, scen in enumerate(['flat', 'nested']):
    sns.barplot(
        data=df_raw[df_raw['scenario'] == scen],
        x='Network', y='latency_avg_ms', hue='Protocol',
        order=ORDER_NET, hue_order=ORDER_PROTO, palette=PALETTE,
        errorbar=None, ax=axes[idx]
    )
    style_axes(axes[idx], f"Mean Latency: {scen.capitalize()}", "Mean Response Time (ms)", "Network Condition")
    max_h = max([p.get_height() for p in axes[idx].patches if not np.isnan(p.get_height())] or [1])
    axes[idx].set_ylim(0, max_h * 1.22)
    for p in axes[idx].patches:
        h = p.get_height()
        if not np.isnan(h) and h > 0:
            lbl = f"{h/1000:.1f}k" if h >= 1000 else f"{h:.0f}"
            axes[idx].annotate(lbl, (p.get_x() + p.get_width() / 2., h + max_h * 0.025),
                               ha='center', va='bottom', fontsize=ANNOT_FS, fontweight='bold')
add_top_legend(fig, axes[0], ncol=3)
plt.tight_layout(rect=[0, 0, 1, 0.93], w_pad=1.6)
fig.savefig(os.path.join(OUTPUT_DIR, "fig_latency.pdf"), format='pdf', bbox_inches='tight')
fig.savefig(os.path.join(OUTPUT_DIR, "fig_latency.png"), format='png', dpi=300, bbox_inches='tight')
plt.close()

# 2. Throughput
fig, axes = plt.subplots(1, 2, figsize=(FIG_W, FIG_H + 0.25))
for idx, scen in enumerate(['flat', 'nested']):
    sns.lineplot(
        data=summary_df[summary_df['scenario'] == scen],
        x='concurrent_requests', y='mean_rps', hue='Protocol', style='Network',
        hue_order=ORDER_PROTO, style_order=ORDER_NET, palette=PALETTE,
        markers=True, dashes=False, linewidth=2.0, markersize=7, ax=axes[idx]
    )
    style_axes(axes[idx], f"Throughput Scalability: {scen.capitalize()}", "Throughput (RPS)", "Concurrent Requests")
    axes[idx].set_xticks([100, 500, 1000])
add_top_legend(fig, axes[0], ncol=4)
plt.tight_layout(rect=[0, 0, 1, 0.88], w_pad=1.6)
fig.savefig(os.path.join(OUTPUT_DIR, "fig_throughput.pdf"), format='pdf', bbox_inches='tight')
fig.savefig(os.path.join(OUTPUT_DIR, "fig_throughput.png"), format='png', dpi=300, bbox_inches='tight')
plt.close()

# 3. Payload Size
payload_data = {
    'flat': [
        {"Protocol": "REST", "Payload_KB": 23.80},
        {"Protocol": "GraphQL", "Payload_KB": 23.80},
        {"Protocol": "gRPC", "Payload_KB": 10.40},
    ],
    'nested': [
        {"Protocol": "REST", "Payload_KB": 85.20},
        {"Protocol": "GraphQL", "Payload_KB": 85.20},
        {"Protocol": "gRPC", "Payload_KB": 36.80},
    ]
}
fig, axes = plt.subplots(1, 2, figsize=(FIG_W, FIG_H - 0.15))
for idx, scen in enumerate(['flat', 'nested']):
    p_df = pd.DataFrame(payload_data[scen])
    sns.barplot(
        data=p_df, x="Protocol", y="Payload_KB", hue="Protocol",
        order=ORDER_PROTO, hue_order=ORDER_PROTO, palette=PALETTE, legend=False, ax=axes[idx]
    )
    style_axes(axes[idx], f"Payload Size: {scen.capitalize()}", "Wire Payload Size (KB)", "Protocol")
    max_val = p_df["Payload_KB"].max()
    axes[idx].set_ylim(0, max_val * 1.28)
    for p in axes[idx].patches:
        h = p.get_height()
        if h > 0:
            proto = ORDER_PROTO[int(round(p.get_x() + p.get_width() / 2.0))]
            if proto == "gRPC":
                reduc = "-56.3%" if scen == 'flat' else "-56.8%"
                label = f"{h:.1f} KB\n({reduc})"
            else:
                label = f"{h:.1f} KB"
            axes[idx].annotate(label, (p.get_x() + p.get_width() / 2., h + max_val * 0.03),
                               ha='center', va='bottom', fontweight='bold', fontsize=ANNOT_FS)
plt.tight_layout(w_pad=1.6)
fig.savefig(os.path.join(OUTPUT_DIR, "fig_payload.pdf"), format='pdf', bbox_inches='tight')
fig.savefig(os.path.join(OUTPUT_DIR, "fig_payload.png"), format='png', dpi=300, bbox_inches='tight')
plt.close()

# 4. Success Rate (Poor)
fig, axes = plt.subplots(1, 2, figsize=(FIG_W, FIG_H))
for idx, scen in enumerate(['flat', 'nested']):
    sub_data = summary_df[(summary_df['network'] == 'poor') & (summary_df['scenario'] == scen)]
    sns.barplot(
        data=sub_data,
        x='concurrent_requests', y='mean_success_rate', hue='Protocol',
        hue_order=ORDER_PROTO, palette=PALETTE, errorbar=None, ax=axes[idx]
    )
    style_axes(axes[idx], f"Success Rate: {scen.capitalize()} (Poor)", "Success Rate (%)", "Concurrent Requests")
    axes[idx].set_ylim(0, 120)
    for p in axes[idx].patches:
        h = p.get_height()
        if not np.isnan(h) and h > 0:
            axes[idx].annotate(f"{h:.0f}", (p.get_x() + p.get_width() / 2., h + 2.2),
                               ha='center', va='bottom', fontsize=ANNOT_FS, fontweight='bold')
add_top_legend(fig, axes[0], ncol=3)
plt.tight_layout(rect=[0, 0, 1, 0.93], w_pad=1.6)
fig.savefig(os.path.join(OUTPUT_DIR, "fig_success_rate.pdf"), format='pdf', bbox_inches='tight')
fig.savefig(os.path.join(OUTPUT_DIR, "fig_success_rate.png"), format='png', dpi=300, bbox_inches='tight')
plt.close()

# 5. Server CPU Usage
fig, axes = plt.subplots(1, 2, figsize=(FIG_W, FIG_H))
for idx, scen in enumerate(['flat', 'nested']):
    sub_raw = df_raw[df_raw['scenario'] == scen]
    sns.barplot(
        data=sub_raw, x="Network", y="cpu_mean_pct", hue="Protocol",
        order=ORDER_NET, hue_order=ORDER_PROTO, palette=PALETTE, errorbar=None, ax=axes[idx]
    )
    style_axes(axes[idx], f"Server CPU: {scen.capitalize()}", "Mean CPU Usage (%)", "Network Condition")
    axes[idx].set_ylim(0, 42 if scen == 'flat' else 82)
    for p in axes[idx].patches:
        h = p.get_height()
        if not np.isnan(h) and h > 0:
            axes[idx].annotate(f"{h:.1f}", (p.get_x() + p.get_width() / 2., h + (1.0 if scen == 'flat' else 2.0)),
                               ha='center', va='bottom', fontsize=ANNOT_FS, fontweight='bold')
add_top_legend(fig, axes[0], ncol=3)
plt.tight_layout(rect=[0, 0, 1, 0.93], w_pad=1.6)
fig.savefig(os.path.join(OUTPUT_DIR, "fig_cpu_usage.pdf"), format='pdf', bbox_inches='tight')
fig.savefig(os.path.join(OUTPUT_DIR, "fig_cpu_usage.png"), format='png', dpi=300, bbox_inches='tight')
plt.close()

# 6. Consistency (CV%)
fig, axes = plt.subplots(1, 2, figsize=(FIG_W, FIG_H + 0.1))
for idx, scen in enumerate(['flat', 'nested']):
    sub_agg = summary_df[summary_df['scenario'] == scen]
    sns.barplot(
        data=sub_agg, x="Network", y="cv_latency_pct", hue="Protocol",
        order=ORDER_NET, hue_order=ORDER_PROTO, palette=PALETTE, errorbar=None, ax=axes[idx]
    )
    axes[idx].axhline(20, color='#dc2626', linestyle='--', linewidth=1.3, label='Limit (20%)')
    axes[idx].axhline(10, color='#16a34a', linestyle=':', linewidth=1.3, label='Low (10%)')
    style_axes(axes[idx], f"Consistency (CV%): {scen.capitalize()}", "Mean Latency CV (%)", "Network Condition")
    axes[idx].set_ylim(0, 160 if scen == 'flat' else 75)
    for p in axes[idx].patches:
        h = p.get_height()
        if not np.isnan(h) and h > 0:
            axes[idx].annotate(f"{h:.0f}", (p.get_x() + p.get_width() / 2., h + (3.0 if scen == 'flat' else 1.5)),
                               ha='center', va='bottom', fontsize=ANNOT_FS, fontweight='bold')
add_top_legend(fig, axes[0], ncol=5)
plt.tight_layout(rect=[0, 0, 1, 0.92], w_pad=1.6)
fig.savefig(os.path.join(OUTPUT_DIR, "fig_consistency.pdf"), format='pdf', bbox_inches='tight')
fig.savefig(os.path.join(OUTPUT_DIR, "fig_consistency.png"), format='png', dpi=300, bbox_inches='tight')
plt.close()

print("Regenerated all 6 publication figures cleanly with top-centered legends and >= 9pt fonts!")

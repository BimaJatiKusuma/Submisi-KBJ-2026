#!/usr/bin/env python3
import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import statsmodels.api as sm
from statsmodels.formula.api import ols
from statsmodels.stats.multicomp import pairwise_tukeyhsd

DATE_SUFFIX = os.environ.get("DATE_SUFFIX", "07-11-2026")
RAW_CSV = f"results/benchmark_raw_{DATE_SUFFIX}.csv"
AGG_CSV = f"results/benchmark_aggregated_{DATE_SUFFIX}.csv"
FIG_DIR = "analysis/figures"

if not os.path.exists(RAW_CSV):
    DATE_SUFFIX = "01-11-2026"
    RAW_CSV = f"results/benchmark_raw_{DATE_SUFFIX}.csv"
    AGG_CSV = f"results/benchmark_aggregated_{DATE_SUFFIX}.csv"

os.makedirs(FIG_DIR, exist_ok=True)

df_raw = pd.read_csv(RAW_CSV)
df_agg = pd.read_csv(AGG_CSV)

sns.set_theme(style="whitegrid", font_scale=1.1)
order_net = ["baseline", "medium", "poor"]
palette = {"rest": "#0284c7", "graphql": "#c026d3", "grpc": "#16a34a"}

fig, ax = plt.subplots(figsize=(10, 5))
sns.barplot(
    data=df_agg,
    x="network", y="cv_latency_pct", hue="protocol",
    order=order_net, palette=palette, ax=ax
)
ax.axhline(20, color='#dc2626', linestyle='--', linewidth=1.5, label='Max CV Tolerance Threshold (20%)')
ax.axhline(10, color='#16a34a', linestyle=':', linewidth=1.5, label='High Consistency Threshold (10%)')
ax.set_title("Replication Consistency: CV (%) [With Error Bars]", fontweight='bold')
ax.set_ylabel("Coefficient of Variation (%)")
ax.set_xlabel("Network Profile")
ax.legend(loc='upper right')
plt.tight_layout()
fig1a_path = os.path.join(FIG_DIR, f"cv_consistency_with_bars_{DATE_SUFFIX}.png")
plt.savefig(fig1a_path, dpi=300)
plt.close()

fig, ax = plt.subplots(figsize=(10, 5))
sns.barplot(
    data=df_agg,
    x="network", y="cv_latency_pct", hue="protocol",
    order=order_net, palette=palette, errorbar=None, ax=ax
)
ax.axhline(20, color='#dc2626', linestyle='--', linewidth=1.5, label='Max CV Tolerance Threshold (20%)')
ax.axhline(10, color='#16a34a', linestyle=':', linewidth=1.5, label='High Consistency Threshold (10%)')
ax.set_title("Replication Consistency: CV (%) [Clean]", fontweight='bold')
ax.set_ylabel("Mean Coefficient of Variation (%)")
ax.set_xlabel("Network Profile")
ax.legend(loc='upper right')
for p in ax.patches:
    h = p.get_height()
    if not np.isnan(h) and h > 0:
        ax.annotate(f"{h:.1f}%", (p.get_x() + p.get_width() / 2., h + 0.3),
                    ha='center', va='bottom', fontsize=9, fontweight='bold')
plt.tight_layout()
fig1b_path = os.path.join(FIG_DIR, f"cv_consistency_clean_{DATE_SUFFIX}.png")
plt.savefig(fig1b_path, dpi=300)
plt.close()

fig, axes = plt.subplots(1, 2, figsize=(16, 6))
sns.barplot(
    data=df_raw[df_raw['scenario'] == 'flat'],
    x="network", y="latency_avg_ms", hue="protocol",
    order=order_net, palette=palette, errorbar='sd', capsize=0.1, ax=axes[0]
)
axes[0].set_title("Latency: Flat Scenario (Mean ± StdDev)", fontweight='bold')
axes[0].set_ylabel("Mean Latency (ms)")
axes[0].set_xlabel("Network Profile")

sns.barplot(
    data=df_raw[df_raw['scenario'] == 'nested'],
    x="network", y="latency_avg_ms", hue="protocol",
    order=order_net, palette=palette, errorbar='sd', capsize=0.1, ax=axes[1]
)
axes[1].set_title("Latency: Nested Scenario (Mean ± StdDev)", fontweight='bold')
axes[1].set_ylabel("Mean Latency (ms)")
axes[1].set_xlabel("Network Profile")
plt.tight_layout()
fig2a_path = os.path.join(FIG_DIR, f"latency_comparison_with_sd_{DATE_SUFFIX}.png")
plt.savefig(fig2a_path, dpi=300)
plt.close()

fig, axes = plt.subplots(1, 2, figsize=(16, 6))
sns.barplot(
    data=df_raw[df_raw['scenario'] == 'flat'],
    x="network", y="latency_avg_ms", hue="protocol",
    order=order_net, palette=palette, errorbar=None, ax=axes[0]
)
axes[0].set_title("Latency: Flat Scenario [Clean]", fontweight='bold')
axes[0].set_ylabel("Mean Latency (ms)")
axes[0].set_xlabel("Network Profile")
for p in axes[0].patches:
    h = p.get_height()
    if not np.isnan(h) and h > 0:
        axes[0].annotate(f"{h:.0f} ms", (p.get_x() + p.get_width() / 2., h + 50),
                         ha='center', va='bottom', fontsize=8, fontweight='bold')

sns.barplot(
    data=df_raw[df_raw['scenario'] == 'nested'],
    x="network", y="latency_avg_ms", hue="protocol",
    order=order_net, palette=palette, errorbar=None, ax=axes[1]
)
axes[1].set_title("Latency: Nested Scenario [Clean]", fontweight='bold')
axes[1].set_ylabel("Mean Latency (ms)")
axes[1].set_xlabel("Network Profile")
for p in axes[1].patches:
    h = p.get_height()
    if not np.isnan(h) and h > 0:
        axes[1].annotate(f"{h:.0f} ms", (p.get_x() + p.get_width() / 2., h + 100),
                         ha='center', va='bottom', fontsize=8, fontweight='bold')
plt.tight_layout()
fig2b_path = os.path.join(FIG_DIR, f"latency_comparison_clean_{DATE_SUFFIX}.png")
plt.savefig(fig2b_path, dpi=300)
plt.close()

print(f"Figures generated cleanly in {FIG_DIR} for suffix {DATE_SUFFIX}")

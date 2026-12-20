"""
Main Execution Script for Fase 5: Evaluasi dan Ablation Study.
1. Trains Early-Telemetry-Only model (LightGBM) to complete triangular RQ4 ablation.
2. Evaluates all 12 models across 4 targets.
3. Computes Wilcoxon signed-rank tests and Bootstrap 95% CIs.
4. Performs Workload Segmentation (CPU vs GPU) & Cluster-level breakdown.
5. Performs HPC Operational Simulation (OOM risk, Slack Ratio, Reclaimed Capacity).
6. Generates 6 summary CSV tables and 7 publication-grade figures (PNG + PDF).
"""

import os
import sys
import time
import argparse
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.multioutput import MultiOutputRegressor
import lightgbm as lgb

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
REPO_ROOT = os.path.abspath(os.path.join(SRC_DIR, ".."))

sys.path.insert(0, SCRIPT_DIR)
sys.path.insert(0, os.path.join(SRC_DIR, "03_multi_output_prediction"))

from eval_utils import (
    setup_plotting_theme,
    pinball_loss_vector,
    compute_target_metrics,
    evaluate_predictions_df,
    calculate_wilcoxon_test,
    bootstrap_metrics,
    compute_hpc_operational_metrics,
    TARGET_NAMES,
    TARGET_LABELS
)
from model_utils import (
    load_and_split_data,
    EARLY_TELEMETRY,
    TARGET_COLS,
    save_predictions
)

DEFAULT_CLUSTERS_DATA = os.path.join(REPO_ROOT, "results", "02_job_grouping", "selected_best_clusters.csv")
DEFAULT_PRED_DIR = os.path.join(REPO_ROOT, "results", "03_multi_output_prediction")
DEFAULT_OUT_DIR = os.path.join(REPO_ROOT, "results", "04_evaluation_and_ablation")


def ensure_early_telemetry_model(data_dir, df_train, df_val, df_test):
    """
    Checks if pred_early_telemetry_only.csv exists. If not, trains it via LightGBM.
    """
    out_path = os.path.join(data_dir, "pred_early_telemetry_only.csv")
    if os.path.exists(out_path):
        print(f"[Check] Found existing {out_path}")
        return pd.read_csv(out_path)

    print("\n[Train] Training Early-Telemetry-Only LightGBM (RQ4 Triangular Ablation)...")
    X_train = df_train[EARLY_TELEMETRY].fillna(0.0).values
    X_test = df_test[EARLY_TELEMETRY].fillna(0.0).values
    y_train = df_train[TARGET_COLS].values.astype(np.float32)

    model = MultiOutputRegressor(lgb.LGBMRegressor(
        objective='quantile',
        alpha=0.95,
        n_estimators=100,
        learning_rate=0.08,
        num_leaves=31,
        random_state=42,
        n_jobs=-1,
        verbose=-1
    ))
    t0 = time.time()
    model.fit(X_train, y_train)
    fit_time = time.time() - t0
    print(f"[Train] Early-Telemetry-Only model trained in {fit_time:.2f}s")

    y_pred = model.predict(X_test)
    save_predictions(y_pred, df_test, out_path, model_name="Early_Telemetry_Only")
    return pd.read_csv(out_path)


def load_all_predictions(pred_dir, eval_out_dir):
    """
    Loads all 12 model prediction CSVs (11 from Stage 3 pred_dir + Early-Telemetry-Only from eval_out_dir).
    """
    model_configs = [
        # LightGBM
        ("LightGBM", "Baseline_Unclustered", "pred_lightgbm_baseline.csv", pred_dir),
        ("LightGBM", "Paradigm_B_Conditioned", "pred_lightgbm_paradigm_b.csv", pred_dir),
        ("LightGBM", "Paradigm_C_TwoTier", "pred_lightgbm_paradigm_c.csv", pred_dir),
        # XGBoost
        ("XGBoost", "Baseline_Unclustered", "pred_xgboost_baseline.csv", pred_dir),
        ("XGBoost", "Paradigm_B_Conditioned", "pred_xgboost_paradigm_b.csv", pred_dir),
        ("XGBoost", "Paradigm_C_TwoTier", "pred_xgboost_paradigm_c.csv", pred_dir),
        # CatBoost
        ("CatBoost", "Baseline_Unclustered", "pred_catboost_baseline.csv", pred_dir),
        ("CatBoost", "Paradigm_B_Conditioned", "pred_catboost_paradigm_b.csv", pred_dir),
        ("CatBoost", "Paradigm_C_TwoTier", "pred_catboost_paradigm_c.csv", pred_dir),
        # Controls
        ("LightGBM", "Control_Mean_Regression_MSE", "pred_mean_regression.csv", pred_dir),
        ("LightGBM", "Control_Scheduler_Only", "pred_scheduler_only.csv", pred_dir),
        ("LightGBM", "Control_Early_Telemetry_Only", "pred_early_telemetry_only.csv", eval_out_dir),
    ]

    preds = {}
    for algo, para, filename, folder in model_configs:
        path = os.path.join(folder, filename)
        if not os.path.exists(path):
            raise FileNotFoundError(f"Missing prediction file: {path}")
        df = pd.read_csv(path)
        key = f"{algo}__{para}"
        preds[key] = {
            'algo': algo,
            'paradigm': para,
            'df': df,
            'filename': filename
        }
        print(f"Loaded {key:38s} | Rows: {len(df):,}")

    return preds


def run_overall_and_statistical_evaluation(preds, df_full_test):
    """
    Computes overall performance, Wilcoxon paired tests, and HPC operational metrics.
    """
    print("\n[Evaluation] Computing Overall Metrics, Wilcoxon Tests, and Operational Metrics...")
    results = []

    # Identify baselines for Wilcoxon testing
    lgb_base_loss = None
    xgb_base_loss = None
    cb_base_loss = None
    lgb_pb_loss = None
    xgb_pb_loss = None
    cb_pb_loss = None

    # First pass: evaluate all
    evaluated_dict = {}
    for key, data in preds.items():
        m = evaluate_predictions_df(data['df'], tau=0.95)
        hpc_m = compute_hpc_operational_metrics(data['df'], df_full_test)
        evaluated_dict[key] = {**m, **hpc_m, 'algo': data['algo'], 'paradigm': data['paradigm']}

    lgb_base_loss = evaluated_dict["LightGBM__Baseline_Unclustered"]['composite_loss_vec']
    xgb_base_loss = evaluated_dict["XGBoost__Baseline_Unclustered"]['composite_loss_vec']
    cb_base_loss = evaluated_dict["CatBoost__Baseline_Unclustered"]['composite_loss_vec']

    lgb_pb_loss = evaluated_dict["LightGBM__Paradigm_B_Conditioned"]['composite_loss_vec']
    xgb_pb_loss = evaluated_dict["XGBoost__Paradigm_B_Conditioned"]['composite_loss_vec']
    cb_pb_loss = evaluated_dict["CatBoost__Paradigm_B_Conditioned"]['composite_loss_vec']

    # Second pass: compute Wilcoxon vs Baseline and vs Paradigm B
    for key, m in evaluated_dict.items():
        algo = m['algo']
        para = m['paradigm']
        curr_loss = m['composite_loss_vec']

        # Determine reference baseline
        if algo == "LightGBM":
            base_ref = lgb_base_loss
            pb_ref = lgb_pb_loss
        elif algo == "XGBoost":
            base_ref = xgb_base_loss
            pb_ref = xgb_pb_loss
        elif algo == "CatBoost":
            base_ref = cb_base_loss
            pb_ref = cb_pb_loss
        else:
            base_ref = lgb_base_loss
            pb_ref = lgb_pb_loss

        # Wilcoxon vs Baseline
        w_stat_b, p_val_b, sig_b = calculate_wilcoxon_test(curr_loss, base_ref)
        # Wilcoxon vs Paradigm B
        w_stat_pb, p_val_pb, sig_pb = calculate_wilcoxon_test(curr_loss, pb_ref)

        row = {
            'Algorithm': algo,
            'Paradigm': para,
            'mean_pinball_loss': m['mean_pinball_loss'],
            'mean_qcp': m['mean_qcp'],
            'mean_upr': m['mean_upr'],
            'cpu_util_pinball_loss': m['cpu_util_pinball_loss'],
            'cpu_util_qcp': m['cpu_util_qcp'],
            'cpu_util_upr': m['cpu_util_upr'],
            'rss_kb_pinball_loss': m['rss_kb_pinball_loss'],
            'rss_kb_qcp': m['rss_kb_qcp'],
            'rss_kb_upr': m['rss_kb_upr'],
            'gpu_util_pinball_loss': m['gpu_util_pinball_loss'],
            'gpu_util_qcp': m['gpu_util_qcp'],
            'gpu_util_upr': m['gpu_util_upr'],
            'gpu_mem_pinball_loss': m['gpu_mem_pinball_loss'],
            'gpu_mem_qcp': m['gpu_mem_qcp'],
            'gpu_mem_upr': m['gpu_mem_upr'],
            # Wilcoxon statistics
            'wilcoxon_w_vs_baseline': w_stat_b,
            'p_value_vs_baseline': p_val_b,
            'significance_vs_baseline': sig_b,
            'wilcoxon_w_vs_paradigm_b': w_stat_pb,
            'p_value_vs_paradigm_b': p_val_pb,
            'significance_vs_paradigm_b': sig_pb,
            # HPC Operational Simulation
            'oom_risk_pct': m['oom_risk_pct'],
            'slack_ratio_pct': m['slack_ratio_pct'],
            'capacity_savings_pct': m['capacity_savings_pct'],
            'total_reclaimed_gb': m['total_reclaimed_gb'],
            'slurm_slack_ratio_pct': m['slurm_slack_ratio_pct'],
            'slurm_oom_risk_pct': m['slurm_oom_risk_pct']
        }
        results.append(row)

    df_overall = pd.DataFrame(results)
    return df_overall, evaluated_dict


def run_bootstrap_ci_evaluation(preds, n_boot=1000):
    """
    Computes 95% Bootstrap Confidence Intervals for all 12 models.
    """
    print(f"\n[Bootstrap] Running 95% Bootstrap CIs (N_boot={n_boot})...")
    boot_records = []
    for key, data in preds.items():
        t0 = time.time()
        ci = bootstrap_metrics(data['df'], n_boot=n_boot, seed=42, tau=0.95)
        dur = time.time() - t0
        print(f"  Bootstrap done for {key:35s} ({dur:.1f}s)")
        boot_records.append({
            'Algorithm': data['algo'],
            'Paradigm': data['paradigm'],
            **ci
        })
    df_boot = pd.DataFrame(boot_records)
    return df_boot


def run_segmentation_evaluation(preds):
    """
    Evaluates performance on CPU-only jobs (N=47,885) vs GPU jobs (N=13,923).
    """
    print("\n[Segmentation] Evaluating Workload Segmentation (CPU-only vs GPU)...")
    records = []
    for key, data in preds.items():
        df = data['df']
        for segment_name, mask in [('CPU_Only', df['is_gpu_job'] == 0), ('GPU_Workload', df['is_gpu_job'] == 1)]:
            df_sub = df[mask].reset_index(drop=True)
            m = evaluate_predictions_df(df_sub, tau=0.95)
            records.append({
                'Algorithm': data['algo'],
                'Paradigm': data['paradigm'],
                'Segment': segment_name,
                'n_jobs': len(df_sub),
                'mean_pinball_loss': m['mean_pinball_loss'],
                'mean_qcp': m['mean_qcp'],
                'mean_upr': m['mean_upr'],
                'cpu_util_upr': m['cpu_util_upr'],
                'rss_kb_upr': m['rss_kb_upr'],
                'gpu_util_upr': m['gpu_util_upr'] if segment_name == 'GPU_Workload' else 0.0,
                'gpu_mem_upr': m['gpu_mem_upr'] if segment_name == 'GPU_Workload' else 0.0,
                'cpu_util_pinball': m['cpu_util_pinball_loss'],
                'rss_kb_pinball': m['rss_kb_pinball_loss'],
                'gpu_util_pinball': m['gpu_util_pinball_loss'] if segment_name == 'GPU_Workload' else 0.0,
                'gpu_mem_pinball': m['gpu_mem_pinball_loss'] if segment_name == 'GPU_Workload' else 0.0,
            })
    return pd.DataFrame(records)


def run_cluster_level_evaluation(preds):
    """
    Detailed performance breakdown per cluster (0 to 9) for all models.
    """
    print("\n[Clusters] Evaluating Performance per Cluster (k=0..9)...")
    records = []
    for key, data in preds.items():
        df = data['df']
        for cluster_id in sorted(df['selected_cluster_id'].unique()):
            df_c = df[df['selected_cluster_id'] == cluster_id].reset_index(drop=True)
            m = evaluate_predictions_df(df_c, tau=0.95)
            records.append({
                'Algorithm': data['algo'],
                'Paradigm': data['paradigm'],
                'cluster_id': int(cluster_id),
                'n_jobs': len(df_c),
                'mean_pinball_loss': m['mean_pinball_loss'],
                'mean_qcp': m['mean_qcp'],
                'mean_upr': m['mean_upr'],
                'cpu_util_upr': m['cpu_util_upr'],
                'rss_kb_upr': m['rss_kb_upr'],
                'gpu_util_upr': m['gpu_util_upr'],
                'gpu_mem_upr': m['gpu_mem_upr'],
            })
    return pd.DataFrame(records)


def run_hpc_tradeoff_simulation(preds, df_full_test):
    """
    Simulates memory allocation policies with safety margins (alpha in [0.85, 1.40])
    to produce the Pareto curve data for OOM Kill Risk vs Slack Ratio.
    """
    print("\n[Simulation] Running HPC Safety Margin Trade-off Simulation...")
    sim_records = []
    alphas = [0.85, 0.90, 0.95, 1.00, 1.05, 1.10, 1.15, 1.20, 1.25, 1.30, 1.35, 1.40]

    true_rss = df_full_test['p95_rss_kb'].values
    slurm_req_mb = df_full_test['mem_req_tres'].fillna(170000.0).values
    slurm_req_kb = np.where(slurm_req_mb > 0, slurm_req_mb * 1024.0, 170000.0 * 1024.0)

    # Slurm baseline (static)
    slurm_oom = float(np.mean(true_rss > slurm_req_kb) * 100.0)
    slurm_slack = float(np.mean(np.maximum(0.0, slurm_req_kb - true_rss) / slurm_req_kb) * 100.0)
    sim_records.append({
        'Model': 'Slurm User Request (Static)',
        'alpha': 1.0,
        'oom_risk_pct': slurm_oom,
        'slack_ratio_pct': slurm_slack,
        'capacity_savings_pct': 0.0
    })

    # For key models:
    selected_keys = [
        ("LightGBM__Baseline_Unclustered", "LightGBM Baseline"),
        ("LightGBM__Paradigm_B_Conditioned", "LightGBM Paradigm B"),
        ("LightGBM__Paradigm_C_TwoTier", "LightGBM Paradigm C"),
        ("XGBoost__Paradigm_C_TwoTier", "XGBoost Paradigm C"),
        ("CatBoost__Paradigm_B_Conditioned", "CatBoost Paradigm B"),
        ("LightGBM__Control_Mean_Regression_MSE", "Mean Regression MSE"),
        ("LightGBM__Control_Scheduler_Only", "Scheduler-Only (Ablation)"),
        ("LightGBM__Control_Early_Telemetry_Only", "Early-Telemetry-Only (Ablation)"),
    ]

    total_slurm_req = np.sum(slurm_req_kb)

    for key, display_name in selected_keys:
        pred_base = preds[key]['df']['pred_p95_rss_kb'].values
        for a in alphas:
            alloc = np.maximum(pred_base * a, 1024.0)
            oom = float(np.mean(true_rss > alloc) * 100.0)
            slack = float(np.mean(np.maximum(0.0, alloc - true_rss) / alloc) * 100.0)
            savings = float(((total_slurm_req - np.sum(alloc)) / total_slurm_req) * 100.0)
            sim_records.append({
                'Model': display_name,
                'alpha': a,
                'oom_risk_pct': oom,
                'slack_ratio_pct': slack,
                'capacity_savings_pct': savings
            })

    return pd.DataFrame(sim_records)


def run_quantile_calibration_data(preds):
    """
    Computes calibration curve data: for deciles of predicted values,
    computes empirical coverage vs predicted quantile.
    """
    print("\n[Calibration] Computing Quantile Calibration Reliability Data...")
    records = []
    tau = 0.95

    for key in ["LightGBM__Baseline_Unclustered", "LightGBM__Paradigm_B_Conditioned",
                "LightGBM__Paradigm_C_TwoTier", "CatBoost__Paradigm_B_Conditioned",
                "LightGBM__Control_Mean_Regression_MSE"]:
        df = preds[key]['df']
        algo = preds[key]['algo']
        para = preds[key]['paradigm']

        # Evaluate across the 4 targets
        targets = [
            ('p95_cpu_util', df['true_p95_cpu_util'].values, df['pred_p95_cpu_util'].values),
            ('p95_rss_kb', df['true_p95_rss_kb'].values, df['pred_p95_rss_kb'].values),
        ]
        is_gpu = (df['is_gpu_job'].values == 1)
        if np.sum(is_gpu) > 0:
            targets.extend([
                ('p95_gpu_util', df.loc[is_gpu, 'true_p95_gpu_util'].values, df.loc[is_gpu, 'pred_p95_gpu_util'].values),
                ('p95_gpu_mem_mib', df.loc[is_gpu, 'true_p95_gpu_mem_mib'].values, df.loc[is_gpu, 'pred_p95_gpu_mem_mib'].values),
            ])

        for t_name, y_t, y_p in targets:
            # 10 deciles
            deciles = pd.qcut(y_p, q=10, labels=False, duplicates='drop')
            for dec in sorted(np.unique(deciles)):
                idx = (deciles == dec)
                emp_cov = float(np.mean(y_t[idx] <= y_p[idx]) * 100.0)
                mean_pred = float(np.mean(y_p[idx]))
                mean_true = float(np.mean(y_t[idx]))
                records.append({
                    'Algorithm': algo,
                    'Paradigm': para,
                    'Target': t_name,
                    'Decile': int(dec) + 1,
                    'Mean_Predicted': mean_pred,
                    'Mean_True': mean_true,
                    'Empirical_Coverage_Pct': emp_cov,
                    'Nominal_Quantile_Pct': 95.0
                })

    return pd.DataFrame(records)


# ==============================================================================
# PUBLICATION FIGURES GENERATOR
# ==============================================================================

def generate_all_figures(df_overall, df_boot, df_seg, df_cluster, df_sim, df_calib, fig_dir):
    """
    Generates 7 publication-grade figures in PNG (300 DPI) and PDF vector format
    at exact IEEEtran 1:1 print widths using sleek 9.0 pt Times-serif typography
    (90% of 10 pt IEEEtran body font, matching manuscript font family).
    """
    setup_plotting_theme()
    os.makedirs(fig_dir, exist_ok=True)
    print(f"\n[Figures] Generating 7 IEEE 1:1 9pt Times-Serif Figures into: {fig_dir}...")

    PARADIGM_ORDER = ['Baseline_Unclustered', 'Paradigm_B_Conditioned', 'Paradigm_C_TwoTier']
    PARADIGM_COLORS = ['#4C72B0', '#55A868', '#C44E52']
    PARADIGM_SHORT = {
        'Baseline_Unclustered': 'Baseline',
        'Paradigm_B_Conditioned': 'Paradigm B',
        'Paradigm_C_TwoTier': 'Paradigm C',
    }
    ALGO_ORDER = ['LightGBM', 'XGBoost', 'CatBoost']

    # --------------------------------------------------------------------------
    # FIG 1 (Paper Fig. 2): Paradigm Comparison Pinball Loss — Single Column (3.50 in)
    # --------------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(3.50, 2.70))
    df_p = df_overall[df_overall['Paradigm'].isin(PARADIGM_ORDER)].copy()
    df_p['Pinball_Million'] = df_p['mean_pinball_loss'] / 1e6

    x = np.arange(len(ALGO_ORDER))
    bar_w = 0.26
    offsets = [-bar_w, 0.0, bar_w]

    for idx, para in enumerate(PARADIGM_ORDER):
        vals = [
            df_p.loc[(df_p['Algorithm'] == a) & (df_p['Paradigm'] == para), 'Pinball_Million'].values[0]
            for a in ALGO_ORDER
        ]
        bars = ax.bar(
            x + offsets[idx], vals, width=bar_w,
            color=PARADIGM_COLORS[idx], edgecolor='black', linewidth=0.65,
            label=PARADIGM_SHORT[para], zorder=3
        )
        for bar in bars:
            h = bar.get_height()
            ax.annotate(
                f'{h:.2f}',
                (bar.get_x() + bar.get_width() / 2.0, h),
                ha='center', va='bottom', fontsize=9.0,
                rotation=90, xytext=(0, 3), textcoords='offset points'
            )

    ax.set_xticks(x)
    ax.set_xticklabels(ALGO_ORDER, fontsize=9.0)
    ax.set_ylabel(r'Mean Pinball Loss ($\times 10^6$)', fontsize=9.0)
    ax.set_xlabel('GBDT Algorithm', fontsize=9.0)
    ax.set_ylim(0, 2.45)
    ax.set_yticks([0.0, 0.5, 1.0, 1.5, 2.0, 2.5])
    ax.tick_params(axis='both', labelsize=9.0)
    ax.grid(axis='x', visible=False)
    ax.legend(
        loc='upper center', bbox_to_anchor=(0.48, 1.19),
        ncol=3, frameon=True, facecolor='white', framealpha=0.95,
        fontsize=9.0, handlelength=1.1, handletextpad=0.35, columnspacing=0.65,
        borderpad=0.30
    )

    fig.subplots_adjust(left=0.17, right=0.98, top=0.84, bottom=0.17)
    fig.savefig(os.path.join(fig_dir, "fig1_paradigm_comparison_pinball_loss.png"))
    fig.savefig(os.path.join(fig_dir, "fig1_paradigm_comparison_pinball_loss.pdf"))
    plt.close(fig)
    print("  -> Saved Fig 1: fig1_paradigm_comparison_pinball_loss (.png & .pdf)")

    # --------------------------------------------------------------------------
    # FIG 2 (Paper Fig. 3): Coverage and UPR Safety — Single Column (3.50 in, 2x1)
    # --------------------------------------------------------------------------
    fig, axes = plt.subplots(2, 1, figsize=(3.50, 4.70), sharex=True)
    df_upr = df_overall[df_overall['Paradigm'].isin(PARADIGM_ORDER)].copy()

    panel_specs = [
        (axes[0], 'rss_kb_upr', '(a) RAM RSS UPR (Host OOM Risk)', 62.0, [0, 15, 30, 45, 60]),
        (axes[1], 'gpu_mem_upr', '(b) GPU VRAM UPR (GPU OOM Risk)', 33.0, [0, 10, 20, 30]),
    ]

    for ax, col, title, ymax, yticks in panel_specs:
        for idx, para in enumerate(PARADIGM_ORDER):
            vals = [
                df_upr.loc[(df_upr['Algorithm'] == a) & (df_upr['Paradigm'] == para), col].values[0]
                for a in ALGO_ORDER
            ]
            bars = ax.bar(
                x + offsets[idx], vals, width=bar_w,
                color=PARADIGM_COLORS[idx], edgecolor='black', linewidth=0.65,
                label=PARADIGM_SHORT[para], zorder=3
            )
            for bar in bars:
                h = bar.get_height()
                ax.annotate(
                    f'{h:.2f}%',
                    (bar.get_x() + bar.get_width() / 2.0, h),
                    ha='center', va='bottom', fontsize=9.0,
                    rotation=90, xytext=(0, 3), textcoords='offset points'
                )
        ax.axhline(5.0, color='#D62728', linestyle='--', linewidth=1.3, label='Target (5.0%)', zorder=4)
        ax.set_title(title, fontsize=9.2, fontweight='bold', pad=4)
        ax.set_ylabel('UPR (%)', fontsize=9.0)
        ax.set_ylim(0, ymax)
        ax.set_yticks(yticks)
        ax.tick_params(axis='both', labelsize=9.0)
        ax.grid(axis='x', visible=False)

    axes[1].set_xticks(x)
    axes[1].set_xticklabels(ALGO_ORDER, fontsize=9.0)
    axes[1].set_xlabel('GBDT Algorithm', fontsize=9.0)

    handles, leg_labels = axes[0].get_legend_handles_labels()
    bar_order = [1, 2, 3, 0] if 'Target' in leg_labels[0] else [0, 1, 2, 3]
    handles = [handles[i] for i in bar_order]
    leg_labels = [leg_labels[i] for i in bar_order]
    fig.legend(
        handles, leg_labels, loc='upper center', bbox_to_anchor=(0.54, 0.995),
        ncol=2, frameon=True, facecolor='white', framealpha=0.95,
        fontsize=9.0, handlelength=1.3, handletextpad=0.35, columnspacing=1.0,
        borderpad=0.30
    )

    fig.subplots_adjust(left=0.15, right=0.98, top=0.84, bottom=0.10, hspace=0.25)
    fig.savefig(os.path.join(fig_dir, "fig2_coverage_and_upr_safety.png"))
    fig.savefig(os.path.join(fig_dir, "fig2_coverage_and_upr_safety.pdf"))
    plt.close(fig)
    print("  -> Saved Fig 2: fig2_coverage_and_upr_safety (.png & .pdf)")

    # --------------------------------------------------------------------------
    # FIG 3 (Paper Fig. 5): Mean Regression (MSE) vs Quantile — Single Column (3.50 in, 2x1)
    # --------------------------------------------------------------------------
    fig, axes = plt.subplots(2, 1, figsize=(3.50, 4.75), gridspec_kw={'height_ratios': [1.18, 1.0]})

    comp_models = df_overall[
        df_overall['Paradigm'].isin(['Control_Mean_Regression_MSE', 'Baseline_Unclustered'])
        & (df_overall['Algorithm'] == 'LightGBM')
    ].copy()
    row_mse = comp_models[comp_models['Paradigm'] == 'Control_Mean_Regression_MSE'].iloc[0]
    row_qr = comp_models[comp_models['Paradigm'] == 'Baseline_Unclustered'].iloc[0]

    target_cols = ['cpu_util_upr', 'rss_kb_upr', 'gpu_util_upr', 'gpu_mem_upr']
    target_names = ['CPU\nUtil', 'RAM\nRSS', 'GPU\nUtil', 'VRAM\nMem']
    mse_vals = [row_mse[c] for c in target_cols]
    qr_vals = [row_qr[c] for c in target_cols]

    x4 = np.arange(len(target_names))
    w2 = 0.36
    b_mse = axes[0].bar(
        x4 - w2 / 2, mse_vals, width=w2, color='#C85A17',
        edgecolor='black', linewidth=0.65, label='Mean Reg. (MSE)', zorder=3
    )
    b_qr = axes[0].bar(
        x4 + w2 / 2, qr_vals, width=w2, color='#1B8A6B',
        edgecolor='black', linewidth=0.65, label=r'Quantile ($\tau=0.95$)', zorder=3
    )
    for bar in list(b_mse) + list(b_qr):
        h = bar.get_height()
        axes[0].annotate(
            f'{h:.1f}%',
            (bar.get_x() + bar.get_width() / 2.0, h),
            ha='center', va='bottom', fontsize=9.0,
            rotation=90, xytext=(0, 3), textcoords='offset points'
        )

    axes[0].axhline(5.0, color='#D62728', linestyle='--', linewidth=1.3, label='Target (5.0%)', zorder=4)
    axes[0].axhline(50.0, color='#666666', linestyle=':', linewidth=1.3, label='Mean Ref. (50%)', zorder=4)
    axes[0].set_title('(a) Per-Target Under-Prediction Rate', fontsize=9.2, fontweight='bold', pad=4)
    axes[0].set_xticks(x4)
    axes[0].set_xticklabels(target_names, fontsize=9.0)
    axes[0].set_ylabel('UPR (%)', fontsize=9.0)
    axes[0].set_ylim(0, 95)
    axes[0].set_yticks([0, 25, 50, 75])
    axes[0].tick_params(axis='both', labelsize=9.0)
    axes[0].grid(axis='x', visible=False)

    # Bottom: Aggregate 4-Target Mean UPR
    agg_labels = ['Mean Reg. (MSE)', r'Quantile ($\tau=0.95$)']
    agg_vals = [row_mse['mean_upr'], row_qr['mean_upr']]
    bars_agg = axes[1].bar(
        [0, 1], agg_vals, width=0.46,
        color=['#C85A17', '#1B8A6B'], edgecolor='black', linewidth=0.65, zorder=3
    )
    for bar in bars_agg:
        h = bar.get_height()
        axes[1].annotate(
            f'{h:.2f}%',
            (bar.get_x() + bar.get_width() / 2.0, h),
            ha='center', va='bottom', fontsize=9.0,
            xytext=(0, 3), textcoords='offset points'
        )
    axes[1].axhline(5.0, color='#D62728', linestyle='--', linewidth=1.3, zorder=4)
    axes[1].set_title('(b) Aggregate 4-Target Mean UPR', fontsize=9.2, fontweight='bold', pad=4)
    axes[1].set_xticks([0, 1])
    axes[1].set_xticklabels(agg_labels, fontsize=9.0)
    axes[1].set_xlim(-0.55, 1.55)
    axes[1].set_ylabel('Avg. UPR (%)', fontsize=9.0)
    axes[1].set_ylim(0, 60)
    axes[1].set_yticks([0, 20, 40, 60])
    axes[1].tick_params(axis='both', labelsize=9.0)
    axes[1].grid(axis='x', visible=False)

    handles, leg_labels = axes[0].get_legend_handles_labels()
    leg_order = [2, 3, 0, 1] if 'Target' in leg_labels[0] else [0, 1, 2, 3]
    handles = [handles[i] for i in leg_order]
    leg_labels = [leg_labels[i] for i in leg_order]
    fig.legend(
        handles, leg_labels, loc='upper center', bbox_to_anchor=(0.54, 0.995),
        ncol=2, frameon=True, facecolor='white', framealpha=0.95,
        fontsize=9.0, handlelength=1.3, handletextpad=0.35, columnspacing=0.8,
        borderpad=0.30
    )

    fig.subplots_adjust(left=0.15, right=0.98, top=0.84, bottom=0.08, hspace=0.43)
    fig.savefig(os.path.join(fig_dir, "fig3_rq3_mean_vs_quantile_disaster.png"))
    fig.savefig(os.path.join(fig_dir, "fig3_rq3_mean_vs_quantile_disaster.pdf"))
    plt.close(fig)
    print("  -> Saved Fig 3: fig3_rq3_mean_vs_quantile_disaster (.png & .pdf)")

    # --------------------------------------------------------------------------
    # FIG 4 (Paper Fig. 4): Feature Attribution Ablation — Single Column (3.50 in, 2x1)
    # --------------------------------------------------------------------------
    fig, axes = plt.subplots(2, 1, figsize=(3.50, 4.15), sharex=True)

    tri_order = ['Control_Scheduler_Only', 'Control_Early_Telemetry_Only', 'Baseline_Unclustered']
    tri_labels = ['Scheduler\n(15 Feat.)', 'Telemetry\n(22 Feat.)', 'Full Hybrid\n(37 Feat.)']
    tri_colors = ['#7570B3', '#E7298A', '#66A61E']
    lgb_rows = df_overall[df_overall['Algorithm'] == 'LightGBM']

    pinball_vals = [
        lgb_rows.loc[lgb_rows['Paradigm'] == p, 'mean_pinball_loss'].values[0] / 1e6
        for p in tri_order
    ]
    vram_vals = [
        lgb_rows.loc[lgb_rows['Paradigm'] == p, 'gpu_mem_upr'].values[0]
        for p in tri_order
    ]

    x3 = np.arange(3)
    bars_l = axes[0].bar(x3, pinball_vals, width=0.48, color=tri_colors, edgecolor='black', linewidth=0.65, zorder=3)
    for bar in bars_l:
        h = bar.get_height()
        axes[0].annotate(
            f'{h:.2f}M',
            (bar.get_x() + bar.get_width() / 2.0, h),
            ha='center', va='bottom', fontsize=9.0,
            xytext=(0, 3), textcoords='offset points'
        )
    axes[0].set_title('(a) Mean Pinball Loss (Lower is Better)', fontsize=9.2, fontweight='bold', pad=4)
    axes[0].set_ylabel(r'Pinball ($\times 10^6$)', fontsize=9.0)
    axes[0].set_ylim(0, 2.20)
    axes[0].set_yticks([0.0, 0.5, 1.0, 1.5, 2.0])
    axes[0].tick_params(axis='both', labelsize=9.0)
    axes[0].grid(axis='x', visible=False)

    bars_r = axes[1].bar(x3, vram_vals, width=0.48, color=tri_colors, edgecolor='black', linewidth=0.65, zorder=3)
    for bar in bars_r:
        h = bar.get_height()
        axes[1].annotate(
            f'{h:.2f}%',
            (bar.get_x() + bar.get_width() / 2.0, h),
            ha='center', va='bottom', fontsize=9.0,
            xytext=(0, 3), textcoords='offset points'
        )
    axes[1].axhline(5.0, color='#D62728', linestyle='--', linewidth=1.3, label='Target (5.0%)', zorder=4)
    axes[1].set_title('(b) VRAM UPR (GPU OOM Risk)', fontsize=9.2, fontweight='bold', pad=4)
    axes[1].set_xticks(x3)
    axes[1].set_xticklabels(tri_labels, fontsize=9.0)
    axes[1].set_ylabel('VRAM UPR (%)', fontsize=9.0)
    axes[1].set_ylim(0, 25.5)
    axes[1].set_yticks([0, 5, 10, 15, 20, 25])
    axes[1].tick_params(axis='both', labelsize=9.0)
    axes[1].grid(axis='x', visible=False)
    axes[1].legend(loc='upper right', frameon=True, facecolor='white', framealpha=0.95, fontsize=9.0)

    fig.subplots_adjust(left=0.16, right=0.98, top=0.93, bottom=0.12, hspace=0.26)
    fig.savefig(os.path.join(fig_dir, "fig4_rq4_triangular_ablation.png"))
    fig.savefig(os.path.join(fig_dir, "fig4_rq4_triangular_ablation.pdf"))
    plt.close(fig)
    print("  -> Saved Fig 4: fig4_rq4_triangular_ablation (.png & .pdf)")

    # --------------------------------------------------------------------------
    # FIG 5 (Supplemental): Cluster Breakdown Heatmap — Double Column (7.16 in)
    # --------------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(7.16, 4.00))
    df_cl_sub = df_cluster[df_cluster['Paradigm'].isin(PARADIGM_ORDER)].copy()
    df_cl_sub['Model_Label'] = df_cl_sub['Algorithm'] + ' - ' + df_cl_sub['Paradigm'].map(PARADIGM_SHORT)

    piv = df_cl_sub.pivot(index='Model_Label', columns='cluster_id', values='rss_kb_upr')
    sns.heatmap(
        piv, annot=True, fmt='.1f', cmap='YlOrRd', ax=ax,
        annot_kws={'fontsize': 9.0},
        cbar_kws={'label': 'RAM RSS UPR (%)'}, linewidths=0.5
    )
    ax.set_xlabel('Cluster ID (K-Means, k = 0..9)', fontsize=9.0)
    ax.set_ylabel('Model & Paradigm', fontsize=9.0)
    ax.tick_params(axis='both', labelsize=9.0)
    cbar = ax.collections[0].colorbar
    cbar.ax.tick_params(labelsize=9.0)
    cbar.set_label('RAM RSS UPR (%)', fontsize=9.0)

    fig.subplots_adjust(left=0.25, right=0.96, top=0.95, bottom=0.14)
    fig.savefig(os.path.join(fig_dir, "fig5_cluster_breakdown_heatmap.png"))
    fig.savefig(os.path.join(fig_dir, "fig5_cluster_breakdown_heatmap.pdf"))
    plt.close(fig)
    print("  -> Saved Fig 5: fig5_cluster_breakdown_heatmap (.png & .pdf)")

    # --------------------------------------------------------------------------
    # FIG 6 (Paper Fig. 6): HPC Tradeoff Pareto Curve — Single Column (3.50 in)
    # --------------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(3.50, 3.85))

    short_sim_names = {
        'Slurm User Request (Static)': 'Slurm Request',
        'LightGBM Baseline': 'LGB Baseline',
        'LightGBM Paradigm B': 'LGB Paradigm B',
        'LightGBM Paradigm C': 'LGB Paradigm C',
        'XGBoost Paradigm C': 'XGB Paradigm C',
        'CatBoost Paradigm B': 'CB Paradigm B',
        'Mean Regression MSE': 'Mean Reg. (MSE)',
        'Scheduler-Only (Ablation)': 'Scheduler-Only',
        'Early-Telemetry-Only (Ablation)': 'Early Telemetry',
    }

    models = df_sim['Model'].unique()
    curve_colors = sns.color_palette('tab10', len(models))
    color_idx = 0

    for mod in models:
        sub = df_sim[df_sim['Model'] == mod]
        disp = short_sim_names.get(mod, mod)
        if 'Slurm' in mod:
            sx = float(sub['slack_ratio_pct'].values[0])
            sy = float(sub['oom_risk_pct'].values[0])
            ax.scatter(
                [sx], [sy], color='#E60000', s=95, marker='X',
                label=disp, zorder=6
            )
            ax.annotate(
                f'Slurm Request\n({sx:.1f}% Slack,\n{sy:.1f}% OOM)',
                xy=(sx, sy), xytext=(57.5, 48.0),
                ha='center', va='center', fontsize=9.0,
                color='#8B0000',
                bbox=dict(boxstyle='round,pad=0.25', fc='white', ec='#8B0000', lw=0.85),
                arrowprops=dict(
                    arrowstyle='->', color='#8B0000', lw=1.1,
                    connectionstyle='arc3,rad=-0.22', shrinkA=2, shrinkB=6
                ),
                zorder=7
            )
        else:
            ax.plot(
                sub['slack_ratio_pct'], sub['oom_risk_pct'],
                marker='o', label=disp, color=curve_colors[color_idx],
                linewidth=1.4, markersize=3.3, zorder=4
            )
            color_idx += 1

    ax.axhline(5.0, color='#777777', linestyle='--', linewidth=1.2, label='5% Target OOM', zorder=3)
    ax.set_xlabel('Memory Slack Ratio (%)', fontsize=9.0)
    ax.set_ylabel('Host OOM Risk (%)', fontsize=9.0)
    ax.set_ylim(-1, 64)
    ax.set_xlim(17, 76)
    ax.set_xticks([20, 30, 40, 50, 60, 70])
    ax.set_yticks([0, 15, 30, 45, 60])
    ax.tick_params(axis='both', labelsize=9.0)
    ax.legend(
        loc='upper center', bbox_to_anchor=(0.45, 1.50),
        ncol=2, frameon=True, facecolor='white', framealpha=0.95,
        fontsize=9.0, handlelength=1.2, handletextpad=0.35,
        columnspacing=0.65, labelspacing=0.24, borderpad=0.30
    )

    fig.subplots_adjust(left=0.15, right=0.98, top=0.66, bottom=0.12)
    fig.savefig(os.path.join(fig_dir, "fig6_hpc_tradeoff_pareto_curve.png"))
    fig.savefig(os.path.join(fig_dir, "fig6_hpc_tradeoff_pareto_curve.pdf"))
    plt.close(fig)
    print("  -> Saved Fig 6: fig6_hpc_tradeoff_pareto_curve (.png & .pdf)")

    # --------------------------------------------------------------------------
    # FIG 7 (Supplemental): Quantile Calibration Reliability — Double Column (7.16 in)
    # --------------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(7.16, 3.15))

    cal_label_map = {
        'Baseline_Unclustered': 'LightGBM Baseline',
        'Paradigm_B_Conditioned': 'Paradigm B',
        'Paradigm_C_TwoTier': 'LightGBM Paradigm C',
        'Control_Mean_Regression_MSE': 'Mean Reg. (MSE)',
    }

    for ax, target_col, title, ymin, marker in [
        (axes[0], 'p95_cpu_util', '(a) CPU Utilization Calibration', 70, 's'),
        (axes[1], 'p95_rss_kb', '(b) RAM RSS Memory Calibration', 40, 'o'),
    ]:
        sub_cal = df_calib[df_calib['Target'] == target_col]
        for (algo, para), grp in sub_cal.groupby(['Algorithm', 'Paradigm'], sort=False):
            lbl = f'{algo} {PARADIGM_SHORT.get(para, cal_label_map.get(para, para))}'
            ax.plot(grp['Decile'], grp['Empirical_Coverage_Pct'], marker=marker, markersize=4, label=lbl, linewidth=1.5)
        ax.axhline(95.0, color='#D62728', linestyle='--', linewidth=1.3, label=r'Nominal $\tau = 95\%$')
        ax.set_title(title, fontsize=9.2, fontweight='bold', pad=5)
        ax.set_xlabel('Predicted Value Decile (1 = Low, 10 = High)', fontsize=9.0)
        ax.set_ylabel('Empirical Coverage (%)', fontsize=9.0)
        ax.set_ylim(ymin, 102)
        ax.tick_params(axis='both', labelsize=9.0)

    handles, leg_labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles, leg_labels, loc='upper center', bbox_to_anchor=(0.51, 0.99),
        ncol=3, frameon=True, facecolor='white', framealpha=0.95,
        fontsize=9.0, handlelength=1.3, columnspacing=0.9, borderpad=0.30
    )

    fig.subplots_adjust(left=0.085, right=0.99, top=0.76, bottom=0.16, wspace=0.22)
    fig.savefig(os.path.join(fig_dir, "fig7_quantile_calibration_reliability.png"))
    fig.savefig(os.path.join(fig_dir, "fig7_quantile_calibration_reliability.pdf"))
    plt.close(fig)
    print("  -> Saved Fig 7: fig7_quantile_calibration_reliability (.png & .pdf)")


def main(clusters_data=DEFAULT_CLUSTERS_DATA, pred_dir=DEFAULT_PRED_DIR, output_dir=DEFAULT_OUT_DIR, figures_only=False):
    print("======================================================================")
    print("          STARTING STAGE 4: EVALUASI DAN ABLATION STUDY               ")
    print("======================================================================")

    os.makedirs(output_dir, exist_ok=True)
    fig_dir = os.path.join(output_dir, "figures")
    os.makedirs(fig_dir, exist_ok=True)

    overall_csv = os.path.join(output_dir, "overall_performance_and_statistical_tests.csv")
    boot_csv = os.path.join(output_dir, "bootstrap_confidence_intervals.csv")
    seg_csv = os.path.join(output_dir, "workload_type_segmentation.csv")
    cluster_csv = os.path.join(output_dir, "cluster_level_detailed_evaluation.csv")
    sim_csv = os.path.join(output_dir, "hpc_operational_simulation.csv")
    calib_csv = os.path.join(output_dir, "quantile_calibration_data.csv")

    if figures_only:
        print("[Figures-Only] Loading pre-computed evaluation CSV tables...")
        df_overall = pd.read_csv(overall_csv)
        df_boot = pd.read_csv(boot_csv)
        df_seg = pd.read_csv(seg_csv)
        df_cluster = pd.read_csv(cluster_csv)
        df_sim = pd.read_csv(sim_csv)
        df_calib = pd.read_csv(calib_csv)
        generate_all_figures(df_overall, df_boot, df_seg, df_cluster, df_sim, df_calib, fig_dir)
        print("\n[Figures-Only] All 7 figures regenerated successfully!")
        return

    # 1. Load ground truth dataset and split
    df_train, df_val, df_test = load_and_split_data(clusters_data)
    print(f"Ground truth test set loaded: {len(df_test):,} rows.")

    # 2. Ensure Early-Telemetry-Only model is trained
    ensure_early_telemetry_model(output_dir, df_train, df_val, df_test)

    # 3. Load all 12 model predictions
    preds = load_all_predictions(pred_dir, output_dir)

    # 4. Overall metrics, Wilcoxon tests, and HPC operational metrics
    df_overall, evaluated_dict = run_overall_and_statistical_evaluation(preds, df_test)
    df_overall.to_csv(overall_csv, index=False)
    print(f"[Save] Saved overall performance & statistical tests: {overall_csv}")

    # 5. Bootstrap Confidence Intervals (N=1000)
    df_boot = run_bootstrap_ci_evaluation(preds, n_boot=1000)
    df_boot.to_csv(boot_csv, index=False)
    print(f"[Save] Saved bootstrap confidence intervals: {boot_csv}")

    # 6. Workload Type Segmentation (CPU vs GPU)
    df_seg = run_segmentation_evaluation(preds)
    df_seg.to_csv(seg_csv, index=False)
    print(f"[Save] Saved workload segmentation: {seg_csv}")

    # 7. Cluster-Level Breakdown
    df_cluster = run_cluster_level_evaluation(preds)
    df_cluster.to_csv(cluster_csv, index=False)
    print(f"[Save] Saved cluster-level evaluation: {cluster_csv}")

    # 8. HPC Operational Simulation (OOM vs Slack Pareto)
    df_sim = run_hpc_tradeoff_simulation(preds, df_test)
    df_sim.to_csv(sim_csv, index=False)
    print(f"[Save] Saved HPC operational simulation: {sim_csv}")

    # 9. Quantile Calibration Data
    df_calib = run_quantile_calibration_data(preds)
    df_calib.to_csv(calib_csv, index=False)
    print(f"[Save] Saved quantile calibration data: {calib_csv}")

    # 10. Generate 7 Publication Figures
    generate_all_figures(df_overall, df_boot, df_seg, df_cluster, df_sim, df_calib, fig_dir)

    print("\n======================================================================")
    print("          STAGE 4 EVALUATION RUN COMPLETED SUCCESSFULLY!              ")
    print("======================================================================")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stage 4: Evaluation, Statistical Testing, and Ablation Study Runner")
    parser.add_argument('--clusters-data', type=str, default=DEFAULT_CLUSTERS_DATA, help="Path to selected_best_clusters.csv")
    parser.add_argument('--pred-dir', type=str, default=DEFAULT_PRED_DIR, help="Directory containing Stage 3 pred_*.csv files")
    parser.add_argument('--output-dir', type=str, default=DEFAULT_OUT_DIR, help="Directory for evaluation tables and figures")
    parser.add_argument('--figures-only', action='store_true', help="Regenerate figures directly from existing evaluation CSV tables")
    args = parser.parse_args()
    main(clusters_data=args.clusters_data, pred_dir=args.pred_dir, output_dir=args.output_dir, figures_only=args.figures_only)

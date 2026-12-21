"""
Evaluation & Statistical Testing Utilities for Fase 5: Evaluasi dan Ablation Study.
Implements Pinball Loss, QCP, UPR, Wilcoxon signed-rank tests, Bootstrap CIs,
HPC operational trade-off metrics (Slack Ratio, OOM risk, Capacity Savings),
and publication-grade plotting helpers.
"""

import os
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib.pyplot as plt
import seaborn as sns

TARGET_NAMES = ['p95_cpu_util', 'p95_rss_kb', 'p95_gpu_util', 'p95_gpu_mem_mib']
TARGET_LABELS = {
    'p95_cpu_util': 'CPU Utilization (%)',
    'p95_rss_kb': 'RAM RSS (KB)',
    'p95_gpu_util': 'GPU Utilization (%)',
    'p95_gpu_mem_mib': 'VRAM (MiB)'
}


def setup_plotting_theme():
    """Configures IEEE 1:1 print-scale Times-serif styling for matplotlib and seaborn.
    Targets 9.0 pt (exact 90% of 10 pt IEEEtran body text) for sleek readability.
    """
    sns.set_theme(style="whitegrid", font="serif")
    plt.rcParams.update({
        'font.family': 'serif',
        'font.serif': ['Times New Roman', 'Liberation Serif', 'STIXGeneral', 'DejaVu Serif'],
        'mathtext.fontset': 'stix',
        'font.size': 9.0,
        'axes.labelsize': 9.0,
        'axes.titlesize': 9.2,
        'xtick.labelsize': 9.0,
        'ytick.labelsize': 9.0,
        'legend.fontsize': 9.0,
        'legend.title_fontsize': 9.0,
        'figure.titlesize': 9.5,
        'figure.dpi': 300,
        'savefig.dpi': 300,
        'pdf.fonttype': 42,
        'ps.fonttype': 42,
    })


def pinball_loss_vector(y_true, y_pred, tau=0.95):
    """
    Computes elementwise pinball loss for quantile tau.
    Returns 1D numpy array.
    """
    err = y_true - y_pred
    return np.maximum(tau * err, (tau - 1.0) * err)


def compute_target_metrics(y_true, y_pred, tau=0.95, epsilon=1e-6):
    """
    Computes single target quantile evaluation metrics:
    Pinball Loss, QCP, UPR, MAE, WAPE.
    """
    loss_vec = pinball_loss_vector(y_true, y_pred, tau=tau)
    loss = float(np.mean(loss_vec))
    qcp = float(np.mean(y_true <= y_pred) * 100.0)
    upr = float(np.mean(y_true > y_pred) * 100.0)
    mae = float(np.mean(np.abs(y_true - y_pred)))
    sum_true = float(np.sum(np.abs(y_true)))
    wape = float((np.sum(np.abs(y_true - y_pred)) / (sum_true + epsilon)) * 100.0)

    return {
        'pinball_loss': loss,
        'qcp': qcp,
        'upr': upr,
        'mae': mae,
        'wape': wape,
        'loss_vec': loss_vec
    }


def evaluate_predictions_df(df_pred, tau=0.95):
    """
    Comprehensive multi-output quantile evaluation from a saved prediction DataFrame.
    Evaluates:
      - CPU util (All jobs)
      - RSS memory (All jobs)
      - GPU util (GPU jobs only: is_gpu_job == 1)
      - GPU mem (GPU jobs only: is_gpu_job == 1)
    """
    y_true_cpu = df_pred['true_p95_cpu_util'].values
    y_pred_cpu = df_pred['pred_p95_cpu_util'].values

    y_true_rss = df_pred['true_p95_rss_kb'].values
    y_pred_rss = df_pred['pred_p95_rss_kb'].values

    is_gpu = (df_pred['is_gpu_job'].values == 1)
    if np.sum(is_gpu) > 0:
        y_true_gutil = df_pred.loc[is_gpu, 'true_p95_gpu_util'].values
        y_pred_gutil = df_pred.loc[is_gpu, 'pred_p95_gpu_util'].values
        y_true_gmem = df_pred.loc[is_gpu, 'true_p95_gpu_mem_mib'].values
        y_pred_gmem = df_pred.loc[is_gpu, 'pred_p95_gpu_mem_mib'].values
    else:
        y_true_gutil = df_pred['true_p95_gpu_util'].values
        y_pred_gutil = df_pred['pred_p95_gpu_util'].values
        y_true_gmem = df_pred['true_p95_gpu_mem_mib'].values
        y_pred_gmem = df_pred['pred_p95_gpu_mem_mib'].values

    m_cpu = compute_target_metrics(y_true_cpu, y_pred_cpu, tau=tau)
    m_rss = compute_target_metrics(y_true_rss, y_pred_rss, tau=tau)
    m_gutil = compute_target_metrics(y_true_gutil, y_pred_gutil, tau=tau)
    m_gmem = compute_target_metrics(y_true_gmem, y_pred_gmem, tau=tau)

    metrics = {}
    for k in ['pinball_loss', 'qcp', 'upr', 'mae', 'wape']:
        metrics[f'cpu_util_{k}'] = m_cpu[k]
        metrics[f'rss_kb_{k}'] = m_rss[k]
        metrics[f'gpu_util_{k}'] = m_gutil[k]
        metrics[f'gpu_mem_{k}'] = m_gmem[k]

    metrics['mean_pinball_loss'] = (
        metrics['cpu_util_pinball_loss'] +
        metrics['rss_kb_pinball_loss'] +
        metrics['gpu_util_pinball_loss'] +
        metrics['gpu_mem_pinball_loss']
    ) / 4.0

    metrics['mean_qcp'] = (
        metrics['cpu_util_qcp'] +
        metrics['rss_kb_qcp'] +
        metrics['gpu_util_qcp'] +
        metrics['gpu_mem_qcp']
    ) / 4.0

    metrics['mean_upr'] = (
        metrics['cpu_util_upr'] +
        metrics['rss_kb_upr'] +
        metrics['gpu_util_upr'] +
        metrics['gpu_mem_upr']
    ) / 4.0

    # Composite loss vector across all jobs for paired testing
    # Note: for GPU targets on CPU-only jobs, GPU loss is zero by definition
    n_total = len(df_pred)
    comp_loss = np.zeros(n_total, dtype=np.float64)
    comp_loss += m_cpu['loss_vec']
    comp_loss += m_rss['loss_vec']

    loss_gutil_all = pinball_loss_vector(df_pred['true_p95_gpu_util'].values, df_pred['pred_p95_gpu_util'].values, tau=tau)
    loss_gmem_all = pinball_loss_vector(df_pred['true_p95_gpu_mem_mib'].values, df_pred['pred_p95_gpu_mem_mib'].values, tau=tau)
    comp_loss += np.where(is_gpu, loss_gutil_all, 0.0)
    comp_loss += np.where(is_gpu, loss_gmem_all, 0.0)
    comp_loss /= 4.0

    metrics['composite_loss_vec'] = comp_loss
    return metrics


def calculate_wilcoxon_test(loss_a, loss_b):
    """
    Performs two-sided Wilcoxon signed-rank test on paired loss vectors.
    Returns (statistic, p_value, formatted_significance).
    """
    diff = loss_a - loss_b
    # Remove identical zero diffs
    diff_nonzero = diff[diff != 0]
    if len(diff_nonzero) == 0:
        return 0.0, 1.0, "NS"

    res = stats.wilcoxon(diff_nonzero, alternative='two-sided')
    stat = float(res.statistic)
    p_val = float(res.pvalue)

    if p_val < 0.001:
        sig = "*** (p < 0.001)"
    elif p_val < 0.01:
        sig = "** (p < 0.01)"
    elif p_val < 0.05:
        sig = "* (p < 0.05)"
    else:
        sig = f"NS (p = {p_val:.4f})"

    return stat, p_val, sig


def bootstrap_metrics(df_pred, n_boot=1000, seed=42, tau=0.95):
    """
    Computes 95% Bootstrap Confidence Intervals for Mean Pinball Loss,
    Mean QCP, and Mean UPR using fast NumPy vector operations.
    """
    rng = np.random.RandomState(seed)
    n = len(df_pred)

    # Extract NumPy arrays upfront for maximum execution speed
    y_true_cpu = df_pred['true_p95_cpu_util'].values
    y_pred_cpu = df_pred['pred_p95_cpu_util'].values

    y_true_rss = df_pred['true_p95_rss_kb'].values
    y_pred_rss = df_pred['pred_p95_rss_kb'].values

    is_gpu = (df_pred['is_gpu_job'].values == 1)
    y_true_gutil = df_pred['true_p95_gpu_util'].values
    y_pred_gutil = df_pred['pred_p95_gpu_util'].values
    y_true_gmem = df_pred['true_p95_gpu_mem_mib'].values
    y_pred_gmem = df_pred['pred_p95_gpu_mem_mib'].values

    boot_pinball = np.zeros(n_boot)
    boot_qcp = np.zeros(n_boot)
    boot_upr = np.zeros(n_boot)

    for i in range(n_boot):
        idx = rng.randint(0, n, size=n)

        # CPU
        tc, pc = y_true_cpu[idx], y_pred_cpu[idx]
        pb_c = np.mean(pinball_loss_vector(tc, pc, tau))
        qcp_c = np.mean(tc <= pc) * 100.0
        upr_c = 100.0 - qcp_c

        # RSS
        tr, pr = y_true_rss[idx], y_pred_rss[idx]
        pb_r = np.mean(pinball_loss_vector(tr, pr, tau))
        qcp_r = np.mean(tr <= pr) * 100.0
        upr_r = 100.0 - qcp_r

        # GPU (evaluate on sampled GPU jobs)
        gpu_mask = is_gpu[idx]
        if np.any(gpu_mask):
            tgu, pgu = y_true_gutil[idx][gpu_mask], y_pred_gutil[idx][gpu_mask]
            pb_gu = np.mean(pinball_loss_vector(tgu, pgu, tau))
            qcp_gu = np.mean(tgu <= pgu) * 100.0
            upr_gu = 100.0 - qcp_gu

            tgm, pgm = y_true_gmem[idx][gpu_mask], y_pred_gmem[idx][gpu_mask]
            pb_gm = np.mean(pinball_loss_vector(tgm, pgm, tau))
            qcp_gm = np.mean(tgm <= pgm) * 100.0
            upr_gm = 100.0 - qcp_gm
        else:
            pb_gu, qcp_gu, upr_gu = 0.0, 100.0, 0.0
            pb_gm, qcp_gm, upr_gm = 0.0, 100.0, 0.0

        boot_pinball[i] = (pb_c + pb_r + pb_gu + pb_gm) / 4.0
        boot_qcp[i] = (qcp_c + qcp_r + qcp_gu + qcp_gm) / 4.0
        boot_upr[i] = (upr_c + upr_r + upr_gu + upr_gm) / 4.0

    ci_pinball = (float(np.percentile(boot_pinball, 2.5)), float(np.percentile(boot_pinball, 97.5)))
    ci_qcp = (float(np.percentile(boot_qcp, 2.5)), float(np.percentile(boot_qcp, 97.5)))
    ci_upr = (float(np.percentile(boot_upr, 2.5)), float(np.percentile(boot_upr, 97.5)))

    return {
        'pinball_ci_lower': ci_pinball[0],
        'pinball_ci_upper': ci_pinball[1],
        'qcp_ci_lower': ci_qcp[0],
        'qcp_ci_upper': ci_qcp[1],
        'upr_ci_lower': ci_upr[0],
        'upr_ci_upper': ci_upr[1],
    }


def compute_hpc_operational_metrics(df_pred, df_full_test):
    """
    Computes HPC operational metrics:
    - OOM Kill Risk (% jobs where true_rss > pred_rss)
    - Slack Ratio (Mean wasted capacity: max(0, pred - true) / pred)
    - Capacity Savings compared to Slurm user requests (mem_req_tres)
    """
    true_rss = df_pred['true_p95_rss_kb'].values
    pred_rss = np.maximum(df_pred['pred_p95_rss_kb'].values, 1024.0)  # Bound at 1 MB min

    # Slurm memory request: mem_req_tres is in MB, convert to KB
    # If mem_req_tres is missing or non-positive, fallback to 170000 MB (default Supercloud node)
    slurm_req_mb = df_full_test['mem_req_tres'].fillna(170000.0).values
    slurm_req_kb = np.where(slurm_req_mb > 0, slurm_req_mb * 1024.0, 170000.0 * 1024.0)

    # OOM Risk
    oom_risk_pct = float(np.mean(true_rss > pred_rss) * 100.0)

    # Slack Ratio (Over-provisioned capacity fraction)
    slack = np.maximum(0.0, pred_rss - true_rss)
    slack_ratio = float(np.mean(slack / pred_rss) * 100.0)

    # Slurm User Request Slack Ratio
    slurm_slack = np.maximum(0.0, slurm_req_kb - true_rss)
    slurm_slack_ratio = float(np.mean(slurm_slack / slurm_req_kb) * 100.0)
    slurm_oom_risk = float(np.mean(true_rss > slurm_req_kb) * 100.0)

    # Capacity Savings: (Sum(Slurm_req) - Sum(Pred)) / Sum(Slurm_req)
    total_slurm_req = np.sum(slurm_req_kb)
    total_pred = np.sum(pred_rss)
    capacity_savings_pct = float(((total_slurm_req - total_pred) / total_slurm_req) * 100.0)

    return {
        'oom_risk_pct': oom_risk_pct,
        'slack_ratio_pct': slack_ratio,
        'capacity_savings_pct': capacity_savings_pct,
        'slurm_slack_ratio_pct': slurm_slack_ratio,
        'slurm_oom_risk_pct': slurm_oom_risk,
        'total_reclaimed_gb': float((total_slurm_req - total_pred) / (1024.0 * 1024.0))
    }

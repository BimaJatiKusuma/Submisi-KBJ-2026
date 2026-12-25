"""
Core Modeling Utilities for Multi-Output Quantile Prediction v2.
Strict focus on Clustering Paradigms (Baseline vs Paradigm B vs Paradigm C)
across The Big Three GBDTs (LightGBM, XGBoost, CatBoost).
"""

import os
import numpy as np
import pandas as pd

TARGET_COLS = ['p95_cpu_util', 'p95_rss_kb', 'p95_gpu_util', 'p95_gpu_mem_mib']

SCHED_NUMERICAL = [
    'nodes_alloc', 'cpus_req', 'mem_req_tres', 'gpu_count_req',
    'cpu_per_node', 'mem_per_cpu', 'timelimit', 'submit_hour',
    'submit_day_of_week', 'is_array_job', 'is_multi_node', 'is_gpu_job'
]

SCHED_CATEGORICAL = ['partition', 'constraints', 'job_type']

EARLY_TELEMETRY = [
    'cpu_mean_5m', 'cpu_std_5m', 'cpu_max_5m', 'cpu_slope_5m',
    'mem_mean_5m', 'mem_std_5m', 'mem_max_5m', 'mem_slope_5m',
    'read_sum_5m', 'write_sum_5m', 'n_rows_early_cpu',
    'gpu_mean_5m', 'gpu_std_5m', 'gpu_max_5m', 'gpu_slope_5m',
    'gmem_mean_5m', 'gmem_std_5m', 'gmem_max_5m', 'gmem_slope_5m',
    'power_mean_5m', 'power_max_5m', 'n_rows_early_gpu'
]

ELIGIBLE_CLUSTERS = [0, 1, 2, 4, 5, 9]  # Stable clusters with N >= 50 jobs


def load_and_split_data(data_path="data/selected_best_clusters.csv", train_ratio=0.60, val_ratio=0.20):
    """
    Loads dataset, enforces deterministic target values for CPU-only jobs (0.0 for GPU targets),
    sorts strictly by time_submit chronologically, and performs 60:20:20 split.
    """
    if not os.path.exists(data_path):
        alt_path = os.path.join(os.path.dirname(__file__), "../data/selected_best_clusters.csv")
        if os.path.exists(alt_path):
            data_path = alt_path

    print(f"Loading data from: {data_path}")
    df = pd.read_csv(data_path, low_memory=False)

    # Impute missing GPU targets for CPU-only jobs
    df.loc[df['is_gpu_job'] == 0, 'p95_gpu_util'] = 0.0
    df.loc[df['is_gpu_job'] == 0, 'p95_gpu_mem_mib'] = 0.0

    # Ensure no NaN targets remain
    for col in TARGET_COLS:
        df[col] = df[col].fillna(0.0)

    # Chronological sort
    df_sorted = df.sort_values('time_submit').reset_index(drop=True)
    n = len(df_sorted)
    n_train = int(train_ratio * n)
    n_val = int(val_ratio * n)

    df_train = df_sorted.iloc[:n_train].copy().reset_index(drop=True)
    df_val = df_sorted.iloc[n_train:n_train + n_val].copy().reset_index(drop=True)
    df_test = df_sorted.iloc[n_train + n_val:].copy().reset_index(drop=True)

    print(f"Dataset split: Total={n} | Train={len(df_train):,} (60%) | Val={len(df_val):,} (20%) | Test={len(df_test):,} (20%)")
    print(f"Train interval: {pd.to_datetime(df_train['time_submit'].min(), unit='s')} to {pd.to_datetime(df_train['time_submit'].max(), unit='s')}")
    print(f"Val interval:   {pd.to_datetime(df_val['time_submit'].min(), unit='s')} to {pd.to_datetime(df_val['time_submit'].max(), unit='s')}")
    print(f"Test interval:  {pd.to_datetime(df_test['time_submit'].min(), unit='s')} to {pd.to_datetime(df_test['time_submit'].max(), unit='s')}")

    return df_train, df_val, df_test


def prepare_features(df_train, df_val, df_test, include_cluster=False, scheduler_only=False):
    """
    Prepares tabular feature matrices for GBDT models.
    Operates on deep copies to avoid mutating input DataFrames.
    """
    df_train = df_train.copy()
    df_val = df_val.copy()
    df_test = df_test.copy()

    feature_cols = list(SCHED_NUMERICAL)
    cat_cols = list(SCHED_CATEGORICAL)

    if not scheduler_only:
        feature_cols.extend(EARLY_TELEMETRY)

    if include_cluster:
        cat_cols.append('selected_cluster_id')

    # Impute missing values
    for df in [df_train, df_val, df_test]:
        for col in feature_cols:
            if col in df.columns:
                df[col] = df[col].fillna(0.0)
        for col in cat_cols:
            if col in df.columns:
                df[col] = df[col].fillna("Unknown").astype(str)

    # Encode categoricals deterministically
    X_train = df_train[feature_cols + cat_cols].copy()
    X_val = df_val[feature_cols + cat_cols].copy()
    X_test = df_test[feature_cols + cat_cols].copy()

    for col in cat_cols:
        unique_cats = sorted(X_train[col].unique())
        cat_map = {cat: idx for idx, cat in enumerate(unique_cats)}
        X_train[col] = X_train[col].map(cat_map).fillna(-1).astype(int)
        X_val[col] = X_val[col].map(cat_map).fillna(-1).astype(int)
        X_test[col] = X_test[col].map(cat_map).fillna(-1).astype(int)

    y_train = df_train[TARGET_COLS].values.astype(np.float32)
    y_val = df_val[TARGET_COLS].values.astype(np.float32)
    y_test = df_test[TARGET_COLS].values.astype(np.float32)

    all_features = feature_cols + cat_cols
    return X_train, X_val, X_test, y_train, y_val, y_test, all_features


def pinball_loss(y_true, y_pred, tau=0.95):
    """
    Computes mean pinball loss for quantile tau.
    """
    err = y_true - y_pred
    return np.mean(np.maximum(tau * err, (tau - 1.0) * err))


def compute_target_metrics(y_true, y_pred, tau=0.95, epsilon=1e-6):
    """
    Computes single target quantile evaluation metrics:
    Pinball Loss, QCP, UPR, MAE, WAPE.
    """
    loss = pinball_loss(y_true, y_pred, tau=tau)
    qcp = np.mean(y_true <= y_pred) * 100.0  # Coverage %
    upr = np.mean(y_true > y_pred) * 100.0   # Under-prediction %
    mae = np.mean(np.abs(y_true - y_pred))
    sum_true = np.sum(np.abs(y_true))
    wape = (np.sum(np.abs(y_true - y_pred)) / (sum_true + epsilon)) * 100.0

    return {
        'pinball_loss': float(loss),
        'qcp': float(qcp),
        'upr': float(upr),
        'mae': float(mae),
        'wape': float(wape)
    }


def evaluate_predictions(y_true, y_pred, is_gpu_mask, tau=0.95):
    """
    Comprehensive multi-output quantile evaluation:
    - Target 1: p95_cpu_util (All jobs)
    - Target 2: p95_rss_kb (All jobs)
    - Target 3: p95_gpu_util (Evaluated on GPU jobs only: is_gpu_mask == 1)
    - Target 4: p95_gpu_mem_mib (Evaluated on GPU jobs only: is_gpu_mask == 1)
    - Mean aggregate pinball loss across the 4 targets
    """
    metrics = {}

    # CPU Utilization (All jobs)
    m_cpu = compute_target_metrics(y_true[:, 0], y_pred[:, 0], tau=tau)
    for k, v in m_cpu.items():
        metrics[f'cpu_util_{k}'] = v

    # Memory / RSS (All jobs)
    m_rss = compute_target_metrics(y_true[:, 1], y_pred[:, 1], tau=tau)
    for k, v in m_rss.items():
        metrics[f'rss_kb_{k}'] = v

    # GPU Utilization (GPU jobs only)
    gpu_idx = (is_gpu_mask == 1)
    if np.sum(gpu_idx) > 0:
        m_gpu_util = compute_target_metrics(y_true[gpu_idx, 2], y_pred[gpu_idx, 2], tau=tau)
        m_gpu_mem = compute_target_metrics(y_true[gpu_idx, 3], y_pred[gpu_idx, 3], tau=tau)
    else:
        m_gpu_util = compute_target_metrics(y_true[:, 2], y_pred[:, 2], tau=tau)
        m_gpu_mem = compute_target_metrics(y_true[:, 3], y_pred[:, 3], tau=tau)

    for k, v in m_gpu_util.items():
        metrics[f'gpu_util_{k}'] = v
    for k, v in m_gpu_mem.items():
        metrics[f'gpu_mem_{k}'] = v

    # Mean Aggregate Pinball Loss across 4 targets
    metrics['mean_pinball_loss'] = (
        metrics['cpu_util_pinball_loss'] +
        metrics['rss_kb_pinball_loss'] +
        metrics['gpu_util_pinball_loss'] +
        metrics['gpu_mem_pinball_loss']
    ) / 4.0

    # Mean Under-Prediction Rate across 4 targets
    metrics['mean_upr'] = (
        metrics['cpu_util_upr'] +
        metrics['rss_kb_upr'] +
        metrics['gpu_util_upr'] +
        metrics['gpu_mem_upr']
    ) / 4.0

    # Mean QCP
    metrics['mean_qcp'] = (
        metrics['cpu_util_qcp'] +
        metrics['rss_kb_qcp'] +
        metrics['gpu_util_qcp'] +
        metrics['gpu_mem_qcp']
    ) / 4.0

    return metrics


def save_predictions(y_pred, df_test, output_path, model_name="model"):
    """
    Saves predictions along with metadata and true targets to a CSV file.
    """
    out_dir = os.path.dirname(output_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    res_df = pd.DataFrame({
        'id_job': df_test['id_job'].values,
        'time_submit': df_test['time_submit'].values,
        'is_gpu_job': df_test['is_gpu_job'].values,
        'selected_cluster_id': df_test['selected_cluster_id'].values,
        # True targets
        'true_p95_cpu_util': df_test['p95_cpu_util'].values,
        'true_p95_rss_kb': df_test['p95_rss_kb'].values,
        'true_p95_gpu_util': df_test['p95_gpu_util'].values,
        'true_p95_gpu_mem_mib': df_test['p95_gpu_mem_mib'].values,
        # Predicted targets
        'pred_p95_cpu_util': y_pred[:, 0],
        'pred_p95_rss_kb': y_pred[:, 1],
        'pred_p95_gpu_util': y_pred[:, 2],
        'pred_p95_gpu_mem_mib': y_pred[:, 3],
    })

    # For CPU-only jobs, enforce physically bounded 0.0 for GPU predictions
    res_df.loc[res_df['is_gpu_job'] == 0, 'pred_p95_gpu_util'] = 0.0
    res_df.loc[res_df['is_gpu_job'] == 0, 'pred_p95_gpu_mem_mib'] = 0.0

    res_df.to_csv(output_path, index=False)
    print(f"[{model_name}] Saved predictions ({len(res_df):,} rows) to: {output_path}")
    return res_df

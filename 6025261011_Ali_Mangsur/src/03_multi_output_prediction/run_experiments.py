"""
Complete Pipeline Runner for Stage 3: Multi-Output Quantile Prediction.
Trains and evaluates 3 GBDT Algorithms (LightGBM, XGBoost, CatBoost)
across 3 Grouping Paradigms (Baseline, Paradigm B, Paradigm C)
plus 2 Controls (Mean Regression MSE & Scheduler-Only Ablation).

Saves all 11 prediction CSVs, comparison_metrics_summary.csv, and
cluster_level_breakdown.csv to results/03_multi_output_prediction/.

Usage:
    python3 run_experiments.py [--data PATH] [--output-dir DIR]
"""

import os
import sys
import time
import argparse
import numpy as np
import pandas as pd
from sklearn.multioutput import MultiOutputRegressor
import lightgbm as lgb
import xgboost as xgb
import catboost as cb

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
sys.path.insert(0, SCRIPT_DIR)

from model_utils import (
    load_and_split_data,
    prepare_features,
    evaluate_predictions,
    save_predictions,
    TARGET_COLS,
    ELIGIBLE_CLUSTERS
)

DEFAULT_DATA = os.path.join(REPO_ROOT, "results", "02_job_grouping", "selected_best_clusters.csv")
DEFAULT_OUT_DIR = os.path.join(REPO_ROOT, "results", "03_multi_output_prediction")


def get_base_regressor(algo_name, objective='quantile', tau=0.95, n_est=100):
    """Returns base single-target regressor for a given algorithm."""
    if algo_name == 'LightGBM':
        if objective == 'quantile':
            return lgb.LGBMRegressor(
                objective='quantile',
                alpha=tau,
                n_estimators=n_est,
                learning_rate=0.08,
                num_leaves=31,
                random_state=42,
                n_jobs=-1,
                verbose=-1
            )
        else:
            return lgb.LGBMRegressor(
                objective='regression',
                n_estimators=n_est,
                learning_rate=0.08,
                num_leaves=31,
                random_state=42,
                n_jobs=-1,
                verbose=-1
            )
    elif algo_name == 'XGBoost':
        return xgb.XGBRegressor(
            objective='reg:quantileerror',
            quantile_alpha=tau,
            n_estimators=n_est,
            learning_rate=0.08,
            max_depth=6,
            random_state=42,
            n_jobs=-1
        )
    elif algo_name == 'CatBoost':
        return cb.CatBoostRegressor(
            loss_function=f'Quantile:alpha={tau}',
            iterations=n_est,
            learning_rate=0.08,
            depth=6,
            random_seed=42,
            thread_count=-1,
            allow_writing_files=False,
            verbose=0
        )
    else:
        raise ValueError(f"Unknown algorithm: {algo_name}")


def train_baseline(algo_name, df_train, df_val, df_test, output_dir):
    """Paradigm 1: Baseline Global Unclustered Model."""
    print(f"\n[{algo_name}] Training Baseline (Global Unclustered)...")
    X_train, X_val, X_test, y_train, y_val, y_test, feats = prepare_features(
        df_train, df_val, df_test, include_cluster=False, scheduler_only=False
    )
    is_gpu = df_test['is_gpu_job'].values

    base_reg = get_base_regressor(algo_name, objective='quantile', tau=0.95, n_est=100)
    model = MultiOutputRegressor(base_reg)

    t0 = time.time()
    model.fit(X_train, y_train)
    fit_time = time.time() - t0

    y_pred = model.predict(X_test)
    metrics = evaluate_predictions(y_test, y_pred, is_gpu, tau=0.95)
    metrics['Algorithm'] = algo_name
    metrics['Paradigm'] = 'Baseline_Unclustered'
    metrics['fit_time_s'] = fit_time

    fname = f"pred_{algo_name.lower()}_baseline.csv"
    save_predictions(y_pred, df_test, os.path.join(output_dir, fname), model_name=f"{algo_name}_Baseline")
    return metrics, y_pred


def train_paradigm_b(algo_name, df_train, df_val, df_test, output_dir):
    """Paradigm 2: Global Cluster-Conditioned Model."""
    print(f"\n[{algo_name}] Training Paradigm B (Cluster-Conditioned)...")
    X_train, X_val, X_test, y_train, y_val, y_test, feats = prepare_features(
        df_train, df_val, df_test, include_cluster=True, scheduler_only=False
    )
    is_gpu = df_test['is_gpu_job'].values

    base_reg = get_base_regressor(algo_name, objective='quantile', tau=0.95, n_est=100)
    model = MultiOutputRegressor(base_reg)

    t0 = time.time()
    model.fit(X_train, y_train)
    fit_time = time.time() - t0

    y_pred = model.predict(X_test)
    metrics = evaluate_predictions(y_test, y_pred, is_gpu, tau=0.95)
    metrics['Algorithm'] = algo_name
    metrics['Paradigm'] = 'Paradigm_B_Conditioned'
    metrics['fit_time_s'] = fit_time

    fname = f"pred_{algo_name.lower()}_paradigm_b.csv"
    save_predictions(y_pred, df_test, os.path.join(output_dir, fname), model_name=f"{algo_name}_Paradigm_B")
    return metrics, y_pred


def train_paradigm_c(algo_name, df_train, df_val, df_test, output_dir):
    """
    Paradigm 3: Two-Tier Hybrid Architecture.
    - Tier 1: Outlier Safe Gate (100% requested ceiling for rare clusters N < 50).
    - Tier 2: Group-Specific models trained on stable clusters N >= 50.
    """
    print(f"\n[{algo_name}] Training Paradigm C (Two-Tier Hybrid Architecture)...")
    is_gpu = df_test['is_gpu_job'].values
    y_test = df_test[TARGET_COLS].values.astype(np.float32)

    cluster_models = {}
    t0 = time.time()

    for cid in ELIGIBLE_CLUSTERS:
        sub_train = df_train[df_train['selected_cluster_id'].astype(int) == int(cid)].copy()
        sub_val = df_val[df_val['selected_cluster_id'].astype(int) == int(cid)].copy()
        sub_test = df_test[df_test['selected_cluster_id'].astype(int) == int(cid)].copy()

        if len(sub_train) < 5:
            continue

        X_tr, _, _, y_tr, _, _, _ = prepare_features(
            sub_train, sub_val, sub_test, include_cluster=False, scheduler_only=False
        )

        n_est = 100 if len(sub_train) >= 1000 else 50
        base_reg = get_base_regressor(algo_name, objective='quantile', tau=0.95, n_est=n_est)
        model_c = MultiOutputRegressor(base_reg)
        model_c.fit(X_tr, y_tr)
        cluster_models[cid] = model_c
        print(f"  [{algo_name} Tier 2] Cluster {cid} model trained on {len(sub_train):,} jobs.")

    fit_time = time.time() - t0

    # Vectorized Prediction Routing
    y_pred = np.zeros_like(y_test)
    _, _, X_test_full, _, _, _, _ = prepare_features(
        df_train, df_val, df_test, include_cluster=False, scheduler_only=False
    )

    tier2_count = 0
    for cid, model_c in cluster_models.items():
        mask = (df_test['selected_cluster_id'].astype(int) == int(cid)).values
        c_count = np.sum(mask)
        if c_count > 0:
            y_pred[mask] = model_c.predict(X_test_full[mask])
            tier2_count += c_count

    # Tier 1: Outlier Safe Gate (100% Requested Ceiling)
    tier1_mask = ~df_test['selected_cluster_id'].astype(int).isin(list(cluster_models.keys()))
    tier1_count = int(np.sum(tier1_mask))
    if tier1_count > 0:
        pred_cpu = df_test.loc[tier1_mask, 'cpus_req'].values * 100.0
        pred_rss = df_test.loc[tier1_mask, 'mem_req_tres'].values * 1024.0
        pred_gpu_u = np.where(df_test.loc[tier1_mask, 'is_gpu_job'] == 1, 100.0, 0.0)
        pred_gpu_m = np.where(
            df_test.loc[tier1_mask, 'is_gpu_job'] == 1,
            32512.0 * np.maximum(1.0, df_test.loc[tier1_mask, 'gpu_count_req'].values),
            0.0
        )
        y_pred[tier1_mask] = np.column_stack([pred_cpu, pred_rss, pred_gpu_u, pred_gpu_m])

    print(f"  [{algo_name} Routing] Tier 1 Outlier Gate = {tier1_count} jobs | Tier 2 Group Models = {tier2_count:,} jobs")

    metrics = evaluate_predictions(y_test, y_pred, is_gpu, tau=0.95)
    metrics['Algorithm'] = algo_name
    metrics['Paradigm'] = 'Paradigm_C_TwoTier'
    metrics['fit_time_s'] = fit_time

    fname = f"pred_{algo_name.lower()}_paradigm_c.csv"
    save_predictions(y_pred, df_test, os.path.join(output_dir, fname), model_name=f"{algo_name}_Paradigm_C")
    return metrics, y_pred


def train_controls(df_train, df_val, df_test, output_dir):
    """
    2 Additional Controls for RQ3 & RQ4:
    - Mean Regression MSE (LightGBM)
    - Scheduler-Only Ablation (LightGBM)
    """
    control_metrics = []
    is_gpu = df_test['is_gpu_job'].values

    # Control 1: Mean Regression MSE (for RQ3)
    print("\n[Control 1] Training Mean Regression MSE (LightGBM)...")
    X_train, X_val, X_test, y_train, y_val, y_test, feats = prepare_features(
        df_train, df_val, df_test, include_cluster=False, scheduler_only=False
    )
    m_mse = MultiOutputRegressor(get_base_regressor('LightGBM', objective='regression', n_est=100))
    t0 = time.time()
    m_mse.fit(X_train, y_train)
    fit_time = time.time() - t0
    y_pred_mse = m_mse.predict(X_test)
    met_mse = evaluate_predictions(y_test, y_pred_mse, is_gpu, tau=0.95)
    met_mse['Algorithm'] = 'LightGBM'
    met_mse['Paradigm'] = 'Control_Mean_Regression_MSE'
    met_mse['fit_time_s'] = fit_time
    save_predictions(y_pred_mse, df_test, os.path.join(output_dir, "pred_mean_regression.csv"), model_name="Mean_Regression")
    control_metrics.append(met_mse)

    # Control 2: Scheduler-Only Ablation (for RQ4)
    print("\n[Control 2] Training Scheduler-Only Ablation (LightGBM)...")
    X_tr_s, X_v_s, X_te_s, y_train, y_val, y_test, feats = prepare_features(
        df_train, df_val, df_test, include_cluster=False, scheduler_only=True
    )
    m_sched = MultiOutputRegressor(get_base_regressor('LightGBM', objective='quantile', tau=0.95, n_est=100))
    t0 = time.time()
    m_sched.fit(X_tr_s, y_train)
    fit_time = time.time() - t0
    y_pred_sched = m_sched.predict(X_te_s)
    met_sched = evaluate_predictions(y_test, y_pred_sched, is_gpu, tau=0.95)
    met_sched['Algorithm'] = 'LightGBM'
    met_sched['Paradigm'] = 'Control_Scheduler_Only'
    met_sched['fit_time_s'] = fit_time
    save_predictions(y_pred_sched, df_test, os.path.join(output_dir, "pred_scheduler_only.csv"), model_name="Scheduler_Only")
    control_metrics.append(met_sched)

    return control_metrics


def run_full_pipeline(data_path=DEFAULT_DATA, output_dir=DEFAULT_OUT_DIR):
    if not os.path.exists(data_path):
        raise FileNotFoundError(
            f"Missing input dataset: {data_path}\n"
            f"Please run Stage 2 (02_job_grouping/evaluate_clusters.py) first."
        )

    os.makedirs(output_dir, exist_ok=True)
    df_train, df_val, df_test = load_and_split_data(data_path)

    algorithms = ['LightGBM', 'XGBoost', 'CatBoost']
    all_summary_records = []
    pred_dict = {}

    for algo in algorithms:
        print("\n========================================================")
        print(f"       EXECUTING 3 PARADIGMS FOR {algo.upper()}        ")
        print("========================================================")
        m_base, y_base = train_baseline(algo, df_train, df_val, df_test, output_dir)
        all_summary_records.append(m_base)
        pred_dict[f"{algo}_Baseline"] = y_base

        m_b, y_b = train_paradigm_b(algo, df_train, df_val, df_test, output_dir)
        all_summary_records.append(m_b)
        pred_dict[f"{algo}_Paradigm_B"] = y_b

        m_c, y_c = train_paradigm_c(algo, df_train, df_val, df_test, output_dir)
        all_summary_records.append(m_c)
        pred_dict[f"{algo}_Paradigm_C"] = y_c

    print("\n========================================================")
    print("           EXECUTING METHODOLOGICAL CONTROLS            ")
    print("========================================================")
    controls = train_controls(df_train, df_val, df_test, output_dir)
    all_summary_records.extend(controls)

    summary_df = pd.DataFrame(all_summary_records)
    col_order = [
        'Algorithm', 'Paradigm', 'mean_pinball_loss', 'mean_qcp', 'mean_upr',
        'cpu_util_upr', 'rss_kb_upr', 'gpu_util_upr', 'gpu_mem_upr', 'fit_time_s'
    ]
    other_cols = [c for c in summary_df.columns if c not in col_order]
    summary_df = summary_df[col_order + other_cols]

    sum_csv = os.path.join(output_dir, "comparison_metrics_summary.csv")
    summary_df.to_csv(sum_csv, index=False)
    print(f"\n[SUMMARY] Saved overall metrics table to: {sum_csv}")

    # Compile Cluster-Level Breakdown
    cluster_records = []
    unique_clusters = sorted(df_test['selected_cluster_id'].astype(int).unique())
    y_test_full = df_test[TARGET_COLS].values.astype(np.float32)
    is_gpu_full = df_test['is_gpu_job'].values

    for cid in unique_clusters:
        c_mask = (df_test['selected_cluster_id'].astype(int) == cid).values
        n_c = int(np.sum(c_mask))
        y_true_c = y_test_full[c_mask]
        gpu_mask_c = is_gpu_full[c_mask]

        for model_key, y_pred_arr in pred_dict.items():
            y_pred_c = y_pred_arr[c_mask]
            cm = evaluate_predictions(y_true_c, y_pred_c, gpu_mask_c, tau=0.95)
            cm['cluster_id'] = cid
            cm['n_jobs'] = n_c
            cm['Model_Config'] = model_key
            cluster_records.append(cm)

    c_df = pd.DataFrame(cluster_records)
    c_csv = os.path.join(output_dir, "cluster_level_breakdown.csv")
    c_df.to_csv(c_csv, index=False)
    print(f"[SUMMARY] Saved cluster-level breakdown to: {c_csv}")

    print("\n" + "=" * 95)
    print("                  FINAL MULTI-OUTPUT QUANTILE PREDICTION BENCHMARK")
    print("=" * 95)
    display_cols = [
        'Algorithm', 'Paradigm', 'mean_pinball_loss', 'mean_qcp', 'mean_upr',
        'cpu_util_upr', 'rss_kb_upr', 'gpu_util_upr', 'gpu_mem_upr', 'fit_time_s'
    ]
    print(summary_df[display_cols].to_markdown(index=False))

    return summary_df


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stage 3: Multi-Output Quantile Prediction Runner")
    parser.add_argument('--data', type=str, default=DEFAULT_DATA, help="Path to selected_best_clusters.csv")
    parser.add_argument('--output-dir', type=str, default=DEFAULT_OUT_DIR, help="Directory for output predictions & metrics")
    args = parser.parse_args()
    run_full_pipeline(data_path=args.data, output_dir=args.output_dir)

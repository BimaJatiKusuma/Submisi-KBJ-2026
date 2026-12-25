"""
run_hdbscan.py — HDBSCAN Density-Based Clustering Runner.

Usage:
    python3 run_hdbscan.py [--data PATH] [--output-dir DIR] [--sample 30000]
"""

import os
import sys
import argparse
import pandas as pd
import numpy as np
from sklearn.cluster import HDBSCAN

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
sys.path.insert(0, SCRIPT_DIR)
import clustering_utils as cu

DEFAULT_DATA = os.path.join(REPO_ROOT, "results", "01_data_extraction", "final-telemetry-fitures.csv")
DEFAULT_OUT_DIR = os.path.join(REPO_ROOT, "results", "02_job_grouping")


def run(data_path=DEFAULT_DATA, output_dir=DEFAULT_OUT_DIR, sample_size=30000):
    print("=" * 70)
    print("HDBSCAN RUNNER (min_cluster_size in [30, 50], min_samples in [5, 10, 20])")
    print("=" * 70)

    if not os.path.exists(data_path):
        print(f"[ERROR] Data file not found: {data_path}")
        sys.exit(1)

    os.makedirs(output_dir, exist_ok=True)
    metrics_out = os.path.join(output_dir, "hdbscan_metrics_summary.csv")
    labels_out = os.path.join(output_dir, "hdbscan_cluster_labels.csv")

    print(f"1. Loading and filtering data from: {data_path} ...")
    df = cu.load_and_filter_data(data_path)
    print(f"   Clean dataset: {len(df):,} jobs")

    print(f"2. Preparing features (representative sample N={sample_size:,} for HDBSCAN tree indexing)...")
    df_clean, X_df, X_scaled, scaler = cu.prepare_features(df)

    np.random.seed(42)
    sample_indices = np.random.choice(len(X_scaled), size=min(sample_size, len(X_scaled)), replace=False)
    X_sample = X_scaled[sample_indices]
    df_sample = df_clean.iloc[sample_indices].copy().reset_index(drop=True)

    min_cluster_sizes = [30, 50]
    min_samples_list = [5, 10, 20]
    results = []
    best_labels = None

    print("\n3. Running HDBSCAN across hyperparameter combinations...")
    for mcs in min_cluster_sizes:
        for ms in min_samples_list:
            hdb = HDBSCAN(min_cluster_size=mcs, min_samples=ms, copy=True)
            labels = hdb.fit_predict(X_sample)
            metrics = cu.compute_clustering_metrics(X_sample, labels, sample_size=len(X_sample), random_state=42)
            audit = cu.audit_cluster_sizes(labels)

            noise_count = int(np.sum(labels == -1))
            noise_pct = round(float(noise_count / len(labels) * 100), 2)
            valid_audit = audit[audit['cluster_id'] != -1]

            min_size = int(valid_audit['count'].min()) if not valid_audit.empty else 0
            max_size = int(valid_audit['count'].max()) if not valid_audit.empty else 0
            imbalance = round(max_size / max(min_size, 1), 2) if min_size > 0 else 0
            n_clusters = len(valid_audit)

            results.append({
                'method': 'HDBSCAN',
                'min_cluster_size': mcs,
                'min_samples': ms,
                'n_clusters': n_clusters,
                'noise_count': noise_count,
                'noise_percentage': noise_pct,
                'silhouette': metrics['silhouette'],
                'davies_bouldin': metrics['davies_bouldin'],
                'calinski_harabasz': metrics['calinski_harabasz'],
                'min_cluster_size_observed': min_size,
                'max_cluster_size_observed': max_size,
                'imbalance_ratio': imbalance
            })

            print(f"   MCS={mcs:2d} | MS={ms:2d} | Clusters={n_clusters:2d} | Noise={noise_pct:5.2f}% | Sil={metrics['silhouette']:.4f} | DB={metrics['davies_bouldin']:.4f}")

            if mcs == 50 and ms == 10:
                best_labels = labels

    results_df = pd.DataFrame(results)
    results_df.to_csv(metrics_out, index=False)
    print(f"\n[OK] Metrics summary saved to: {metrics_out}")

    if best_labels is not None:
        df_sample['hdbscan_cluster_mcs50_ms10'] = best_labels
        df_sample[['id_job', 'hdbscan_cluster_mcs50_ms10']].to_csv(labels_out, index=False)
        print(f"[OK] Representative HDBSCAN labels saved to: {labels_out}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="HDBSCAN Clustering Runner")
    parser.add_argument('--data', type=str, default=DEFAULT_DATA, help="Path to input dataset")
    parser.add_argument('--output-dir', type=str, default=DEFAULT_OUT_DIR, help="Directory for output CSVs")
    parser.add_argument('--sample', type=int, default=30000, help="Sample size for HDBSCAN")
    args = parser.parse_args()
    run(data_path=args.data, output_dir=args.output_dir, sample_size=args.sample)

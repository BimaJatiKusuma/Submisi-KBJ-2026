"""
run_hierarchical.py — Agglomerative Hierarchical Clustering Runner (Ward vs Average Linkage).

Usage:
    python3 run_hierarchical.py [--data PATH] [--output-dir DIR] [--sample 20000]
"""

import os
import sys
import argparse
import pandas as pd
import numpy as np
from sklearn.cluster import AgglomerativeClustering

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
sys.path.insert(0, SCRIPT_DIR)
import clustering_utils as cu

DEFAULT_DATA = os.path.join(REPO_ROOT, "results", "01_data_extraction", "final-telemetry-fitures.csv")
DEFAULT_OUT_DIR = os.path.join(REPO_ROOT, "results", "02_job_grouping")


def run(data_path=DEFAULT_DATA, output_dir=DEFAULT_OUT_DIR, sample_size=20000):
    print("=" * 70)
    print("HIERARCHICAL CLUSTERING RUNNER (Ward vs Average Linkage, k in [5, 8, 10, 15, 20])")
    print("=" * 70)

    if not os.path.exists(data_path):
        print(f"[ERROR] Data file not found: {data_path}")
        sys.exit(1)

    os.makedirs(output_dir, exist_ok=True)
    metrics_out = os.path.join(output_dir, "hierarchical_metrics_summary.csv")
    labels_out = os.path.join(output_dir, "hierarchical_cluster_labels.csv")

    print(f"1. Loading and filtering data from: {data_path} ...")
    df = cu.load_and_filter_data(data_path)
    print(f"   Clean dataset: {len(df):,} jobs")

    print(f"2. Preparing features and extracting representative sample (N={sample_size:,})...")
    df_clean, X_df, X_scaled, scaler = cu.prepare_features(df)

    np.random.seed(42)
    sample_indices = np.random.choice(len(X_scaled), size=min(sample_size, len(X_scaled)), replace=False)
    X_sample = X_scaled[sample_indices]
    df_sample = df_clean.iloc[sample_indices].copy().reset_index(drop=True)

    k_values = [5, 8, 10, 15, 20]
    linkages = ['ward', 'average']
    results = []
    best_labels = None

    print("\n3. Running Agglomerative Clustering across linkage methods and k values...")
    for linkage in linkages:
        print(f"\n--- Linkage: {linkage.upper()} ---")
        for k in k_values:
            agg = AgglomerativeClustering(n_clusters=k, linkage=linkage)
            labels = agg.fit_predict(X_sample)
            metrics = cu.compute_clustering_metrics(X_sample, labels, sample_size=len(X_sample), random_state=42)
            audit = cu.audit_cluster_sizes(labels)

            min_size = int(audit['count'].min())
            max_size = int(audit['count'].max())
            imbalance = round(max_size / max(min_size, 1), 2)
            n_rare = int((audit['count'] < 10).sum())
            n_outliers = int((audit['count'] < 5).sum())

            results.append({
                'method': f'Agglomerative ({linkage})',
                'linkage': linkage,
                'k': k,
                'silhouette': metrics['silhouette'],
                'davies_bouldin': metrics['davies_bouldin'],
                'calinski_harabasz': metrics['calinski_harabasz'],
                'min_cluster_size': min_size,
                'max_cluster_size': max_size,
                'imbalance_ratio': imbalance,
                'n_rare_clusters': n_rare,
                'n_outlier_clusters': n_outliers
            })

            print(f"   k={k:2d} | Sil={metrics['silhouette']:.4f} | DB={metrics['davies_bouldin']:.4f} | MinSize={min_size:5d} | Outliers(<5)={n_outliers}")

            if linkage == 'ward' and k == 10:
                best_labels = labels

    results_df = pd.DataFrame(results)
    results_df.to_csv(metrics_out, index=False)
    print(f"\n[OK] Metrics summary saved to: {metrics_out}")

    if best_labels is not None:
        df_sample['hierarchical_cluster_k10_ward'] = best_labels
        df_sample[['id_job', 'hierarchical_cluster_k10_ward']].to_csv(labels_out, index=False)
        print(f"[OK] Representative Hierarchical labels saved to: {labels_out}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Hierarchical Clustering Runner")
    parser.add_argument('--data', type=str, default=DEFAULT_DATA, help="Path to input dataset")
    parser.add_argument('--output-dir', type=str, default=DEFAULT_OUT_DIR, help="Directory for output CSVs")
    parser.add_argument('--sample', type=int, default=20000, help="Sample size for hierarchical clustering")
    args = parser.parse_args()
    run(data_path=args.data, output_dir=args.output_dir, sample_size=args.sample)

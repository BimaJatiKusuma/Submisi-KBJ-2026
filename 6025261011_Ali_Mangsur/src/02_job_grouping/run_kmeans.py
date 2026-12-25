"""
run_kmeans.py — K-Means Clustering Runner with K-Means++ and Multi-Seed Evaluation.

Usage:
    python3 run_kmeans.py [--data PATH] [--output-dir DIR]
"""

import os
import sys
import argparse
import pandas as pd
from sklearn.cluster import KMeans

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
sys.path.insert(0, SCRIPT_DIR)
import clustering_utils as cu

DEFAULT_DATA = os.path.join(REPO_ROOT, "results", "01_data_extraction", "final-telemetry-fitures.csv")
DEFAULT_OUT_DIR = os.path.join(REPO_ROOT, "results", "02_job_grouping")


def run(data_path=DEFAULT_DATA, output_dir=DEFAULT_OUT_DIR):
    print("=" * 70)
    print("K-MEANS EXPERIMENT RUNNER (k-means++, k in [5, 8, 10, 15, 20], multi-seed)")
    print("=" * 70)

    if not os.path.exists(data_path):
        print(f"[ERROR] Data file not found: {data_path}")
        sys.exit(1)

    os.makedirs(output_dir, exist_ok=True)
    metrics_out = os.path.join(output_dir, "kmeans_metrics_summary.csv")
    labels_out = os.path.join(output_dir, "kmeans_cluster_labels.csv")

    print(f"1. Loading and filtering data from: {data_path} ...")
    df = cu.load_and_filter_data(data_path)
    print(f"   Clean dataset: {len(df):,} jobs")

    print("2. Preparing features and standard scaling...")
    df_clean, X_df, X_scaled, scaler = cu.prepare_features(df)
    print(f"   Feature matrix shape: {X_scaled.shape}")

    k_values = [5, 8, 10, 15, 20]
    seeds = [42, 123, 999]
    results = []
    best_labels = None

    print("\n3. Running K-Means across k values and random seeds...")
    for k in k_values:
        for seed in seeds:
            km = KMeans(n_clusters=k, init='k-means++', random_state=seed, n_init=10)
            labels = km.fit_predict(X_scaled)
            metrics = cu.compute_clustering_metrics(X_scaled, labels, sample_size=25000, random_state=42)
            audit = cu.audit_cluster_sizes(labels)

            min_size = int(audit['count'].min())
            max_size = int(audit['count'].max())
            imbalance = round(max_size / max(min_size, 1), 2)
            n_rare = int((audit['count'] < 10).sum())
            n_outliers = int((audit['count'] < 5).sum())

            results.append({
                'method': 'K-Means',
                'k': k,
                'seed': seed,
                'inertia': float(km.inertia_),
                'silhouette': metrics['silhouette'],
                'davies_bouldin': metrics['davies_bouldin'],
                'calinski_harabasz': metrics['calinski_harabasz'],
                'min_cluster_size': min_size,
                'max_cluster_size': max_size,
                'imbalance_ratio': imbalance,
                'n_rare_clusters': n_rare,
                'n_outlier_clusters': n_outliers
            })

            print(f"   k={k:2d} | Seed={seed:3d} | Sil={metrics['silhouette']:.4f} | DB={metrics['davies_bouldin']:.4f} | MinSize={min_size:5d} | Outliers(<5)={n_outliers}")

            if k == 10 and seed == 42:
                best_labels = labels

    results_df = pd.DataFrame(results)
    results_df.to_csv(metrics_out, index=False)
    print(f"\n[OK] Metrics summary saved to: {metrics_out}")

    if best_labels is not None:
        df_out = df_clean[['id_job']].copy()
        df_out['kmeans_cluster_k10'] = best_labels
        df_out.to_csv(labels_out, index=False)
        print(f"[OK] Representative K-Means labels (k=10) saved to: {labels_out}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="K-Means Clustering Runner")
    parser.add_argument('--data', type=str, default=DEFAULT_DATA, help="Path to input dataset")
    parser.add_argument('--output-dir', type=str, default=DEFAULT_OUT_DIR, help="Directory for output CSVs")
    args = parser.parse_args()
    run(data_path=args.data, output_dir=args.output_dir)

"""
evaluate_clusters.py — Comprehensive multi-criteria evaluation of clustering methods,
enforcement of Stage 5 Minimum Cluster Size Policy, and Multi-Output Quantile Prediction feasibility.

Produces:
  - results/02_job_grouping/extreme_outliers_profile.csv
  - results/02_job_grouping/selected_best_clusters.csv (with selected_cluster_id & is_separate_model_eligible)
  - results/02_job_grouping/clustering_metrics_comparison.csv (compiled from K-Means, Hierarchical, HDBSCAN summaries)

Usage:
    python3 evaluate_clusters.py [--data PATH] [--output-dir DIR]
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


def compile_comparison_table(output_dir):
    """
    Compiles kmeans_metrics_summary.csv, hierarchical_metrics_summary.csv,
    and hdbscan_metrics_summary.csv (whichever exist) into clustering_metrics_comparison.csv.
    """
    rows = []

    km_path = os.path.join(output_dir, "kmeans_metrics_summary.csv")
    if os.path.exists(km_path):
        df_km = pd.read_csv(km_path)
        df_km_s42 = df_km[df_km["seed"] == 42] if "seed" in df_km.columns else df_km
        for _, r in df_km_s42.iterrows():
            rows.append({
                "method": f"K-Means (k={int(r['k'])})",
                "paradigm": "Partition-based",
                "k_or_clusters": int(r["k"]),
                "silhouette": round(float(r["silhouette"]), 4),
                "davies_bouldin": round(float(r["davies_bouldin"]), 4),
                "calinski_harabasz": round(float(r["calinski_harabasz"]), 1),
                "min_cluster_size": int(r["min_cluster_size"]),
                "max_cluster_size": int(r["max_cluster_size"]),
                "imbalance_ratio": round(float(r["imbalance_ratio"]), 1),
                "n_outlier_clusters": int(r["n_outlier_clusters"]),
                "noise_pct": 0.0,
            })

    hier_path = os.path.join(output_dir, "hierarchical_metrics_summary.csv")
    if os.path.exists(hier_path):
        df_h = pd.read_csv(hier_path)
        for _, r in df_h.iterrows():
            linkage_title = str(r["linkage"]).capitalize()
            rows.append({
                "method": f"Agglomerative {linkage_title} (k={int(r['k'])})",
                "paradigm": "Connectivity-based",
                "k_or_clusters": int(r["k"]),
                "silhouette": round(float(r["silhouette"]), 4),
                "davies_bouldin": round(float(r["davies_bouldin"]), 4),
                "calinski_harabasz": round(float(r["calinski_harabasz"]), 1),
                "min_cluster_size": int(r["min_cluster_size"]),
                "max_cluster_size": int(r["max_cluster_size"]),
                "imbalance_ratio": round(float(r["imbalance_ratio"]), 1),
                "n_outlier_clusters": int(r["n_outlier_clusters"]),
                "noise_pct": 0.0,
            })

    hdb_path = os.path.join(output_dir, "hdbscan_metrics_summary.csv")
    if os.path.exists(hdb_path):
        df_d = pd.read_csv(hdb_path)
        for _, r in df_d.iterrows():
            rows.append({
                "method": f"HDBSCAN (mcs={int(r['min_cluster_size'])}, ms={int(r['min_samples'])})",
                "paradigm": "Density-based",
                "k_or_clusters": int(r["n_clusters"]),
                "silhouette": round(float(r["silhouette"]), 4),
                "davies_bouldin": round(float(r["davies_bouldin"]), 4),
                "calinski_harabasz": round(float(r["calinski_harabasz"]), 1),
                "min_cluster_size": int(r["min_cluster_size_observed"]),
                "max_cluster_size": int(r["max_cluster_size_observed"]),
                "imbalance_ratio": round(float(r["imbalance_ratio"]), 1),
                "n_outlier_clusters": 0,
                "noise_pct": round(float(r["noise_percentage"]), 2),
            })

    if rows:
        comp_df = pd.DataFrame(rows)
        comp_out = os.path.join(output_dir, "clustering_metrics_comparison.csv")
        comp_df.to_csv(comp_out, index=False)
        print(f"[OK] Compiled cross-paradigm comparison table -> {comp_out} ({len(comp_df)} configs)")


def run(data_path=DEFAULT_DATA, output_dir=DEFAULT_OUT_DIR):
    print("=" * 75)
    print("COMPREHENSIVE CLUSTERING EVALUATION & SELECTION (Stage 2 Finalization)")
    print("=" * 75)

    if not os.path.exists(data_path):
        print(f"[ERROR] Data file not found: {data_path}")
        sys.exit(1)

    os.makedirs(output_dir, exist_ok=True)
    best_clusters_out = os.path.join(output_dir, "selected_best_clusters.csv")
    outliers_out = os.path.join(output_dir, "extreme_outliers_profile.csv")

    print(f"1. Loading and filtering data from: {data_path} ...")
    df = cu.load_and_filter_data(data_path)
    print(f"   Clean dataset: {len(df):,} jobs")

    print("2. Preparing features and standard scaling...")
    df_clean, X_df, X_scaled, scaler = cu.prepare_features(df)

    print("\n3. Generating selected clustering solution (K-Means k=10, seed=42)...")
    km10 = KMeans(n_clusters=10, init='k-means++', random_state=42, n_init=10)
    labels_km10 = km10.fit_predict(X_scaled)

    # Audit cluster sizes under Minimum Cluster Size Policy (N >= 50)
    audit_km10 = cu.audit_cluster_sizes(labels_km10)
    print("\n--- Audit Ukuran Klaster K-Means (k=10) ---")
    print(audit_km10.to_string(index=False))

    eligible_clusters = sorted(audit_km10[audit_km10["count"] >= 50]["cluster_id"].tolist())
    ineligible_clusters = sorted(audit_km10[audit_km10["count"] < 50]["cluster_id"].tolist())
    print(f"\n   Eligible clusters (N >= 50): {eligible_clusters}")
    print(f"   Ineligible/micro clusters (N < 50): {ineligible_clusters}")

    print("\n4. Profiling extreme outlier clusters (< 5 jobs)...")
    outliers_profile = cu.profile_extreme_outliers(df_clean, labels_km10, top_n=20)
    outliers_profile.to_csv(outliers_out, index=False)
    print(f"   Saved extreme outliers profile -> {outliers_out}")

    print("\n5. Evaluating Multi-Output Quantile Prediction feasibility (tau=0.95)...")
    feas_km10 = cu.evaluate_quantile_feasibility(labels_km10, tau=0.95, min_samples=50)
    print(f"   Eligibility: {feas_km10['eligible_percentage']}% jobs in {feas_km10['n_clusters_eligible']} clusters")
    print(f"   Recommendation: {feas_km10['recommendation']}")

    # Save final selected dataset with standardized column names required by Stage 3 & Stage 4
    df_clean["cluster_km10"] = labels_km10
    df_clean["selected_cluster_id"] = labels_km10
    df_clean["is_separate_model_eligible"] = df_clean["selected_cluster_id"].isin(eligible_clusters)
    df_clean.to_csv(best_clusters_out, index=False)
    print(f"\n[OK] Final clustered dataset saved -> {best_clusters_out} ({len(df_clean):,} rows)")

    # Compile cross-paradigm comparison table if runner summaries exist
    compile_comparison_table(output_dir)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Clustering Evaluation & Selection Runner")
    parser.add_argument('--data', type=str, default=DEFAULT_DATA, help="Path to input dataset")
    parser.add_argument('--output-dir', type=str, default=DEFAULT_OUT_DIR, help="Directory for output CSVs")
    args = parser.parse_args()
    run(data_path=args.data, output_dir=args.output_dir)

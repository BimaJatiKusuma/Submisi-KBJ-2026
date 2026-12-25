"""
clustering_utils.py — Helper functions for comparative clustering, metrics calculation,
cluster size auditing, extreme outlier profiling, and quantile prediction feasibility evaluation.

Belongs to: research-plan/job-grouping-alt-v2/
"""

import os
import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import silhouette_score, davies_bouldin_score, calinski_harabasz_score

# Static scheduler features known pre-runtime (Phase 3)
STATIC_NUMERICAL_COLS = [
    'nodes_alloc',
    'cpus_req',
    'mem_req_tres',
    'gpu_count_req',
    'cpu_per_node',
    'mem_per_cpu'
]

STATIC_CATEGORICAL_COLS = [
    'partition',
    'constraints',
    'job_type'
]

TARGET_COLS = [
    'p95_cpu_util',
    'p95_rss_kb',
    'p95_gpu_util',
    'p95_gpu_mem_mib'
]

STAGE_5_RULES = {
    'majority': {
        'label': 'Majority/stable cluster',
        'condition': lambda n: n >= 50,
        'separate_model': 'Ya',
        'cluster_feature': 'Ya',
        'eval_per_cluster': 'Ya'
    },
    'minor': {
        'label': 'Minor cluster',
        'condition': lambda n: 30 <= n <= 49,
        'separate_model': 'Tidak disarankan',
        'cluster_feature': 'Ya',
        'eval_per_cluster': 'Ya, dengan keterbatasan'
    },
    'minority': {
        'label': 'Minority cluster',
        'condition': lambda n: 10 <= n <= 29,
        'separate_model': 'Tidak',
        'cluster_feature': 'Ya',
        'eval_per_cluster': 'Ya, sebagai exploratory analysis'
    },
    'rare': {
        'label': 'Rare cluster',
        'condition': lambda n: 5 <= n <= 9,
        'separate_model': 'Tidak',
        'cluster_feature': 'Ya',
        'eval_per_cluster': 'Ya, sebagai exploratory analysis'
    },
    'outlier': {
        'label': 'Outlier/rare cluster',
        'condition': lambda n: n < 5,
        'separate_model': 'Tidak',
        'cluster_feature': 'Ya',
        'eval_per_cluster': 'Ya, sebagai exploratory analysis'
    }
}


def load_and_filter_data(filepath):
    """
    Memuat dataset mentah dan menerapkan filter kelayakan:
    1. runtime >= 300 s (durasi eksekusi >= 5 menit, Tang et al., 2022)
    2. state == 3 (status COMPLETED pada log Slurm)
    """
    df = pd.read_csv(filepath, dtype={'id_job': str, 'id_user': str, 'model': str}, low_memory=False)
    mask = (df['runtime'] >= 300) & (df['state'] == 3)
    df_clean = df[mask].copy()
    return df_clean


def prepare_features(df, apply_log=False):
    """
    Menyiapkan fitur statis scheduler dan melakukan standard scaling (Z-score).
    Jika apply_log=True, fitur numerik yang heavily skewed di-transformasi log1p sebelum di-scale.
    """
    df_feat = df.copy()

    # 1. Pastikan gpu_count_req terisi 0 untuk CPU-only jobs
    if 'gpu_count_req' in df_feat.columns:
        df_feat['gpu_count_req'] = df_feat['gpu_count_req'].fillna(0.0)
    else:
        df_feat['gpu_count_req'] = 0.0

    # 2. Imputasi mem_req_tres missing dengan median
    if 'mem_req_tres' in df_feat.columns:
        median_mem = df_feat['mem_req_tres'].median()
        df_feat['mem_req_tres'] = df_feat['mem_req_tres'].fillna(median_mem)

    # 3. Fitur rasio alokasi
    df_feat['cpu_per_node'] = df_feat['cpus_req'] / np.maximum(df_feat['nodes_alloc'], 1)
    df_feat['mem_per_cpu'] = df_feat['mem_req_tres'] / np.maximum(df_feat['cpus_req'], 1)

    num_data = df_feat[STATIC_NUMERICAL_COLS].copy()
    if apply_log:
        for col in STATIC_NUMERICAL_COLS:
            num_data[col] = np.log1p(np.maximum(num_data[col], 0))

    cat_data = df_feat[STATIC_CATEGORICAL_COLS].astype(str)
    cat_encoded = pd.get_dummies(cat_data, drop_first=True)

    X_df = pd.concat([num_data.reset_index(drop=True), cat_encoded.reset_index(drop=True)], axis=1)
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_df)

    return df_feat, X_df, X_scaled, scaler


def compute_clustering_metrics(X, labels, sample_size=25000, random_state=42):
    """
    Menghitung Silhouette Score, Davies-Bouldin Index, dan Calinski-Harabasz Index.
    Poin noise (-1 pada HDBSCAN) diabaikan dari perhitungan geometri klaster.
    Menggunakan sub-sampling terukur untuk kecepatan dan efisiensi memori.
    """
    valid_mask = labels != -1
    n_valid = np.sum(valid_mask)
    unique_clusters = np.unique(labels[valid_mask])
    
    if len(unique_clusters) < 2:
        return {
            'silhouette': np.nan,
            'davies_bouldin': np.nan,
            'calinski_harabasz': np.nan,
            'n_clusters': len(unique_clusters),
            'n_noise': int(np.sum(labels == -1))
        }

    X_valid = X[valid_mask]
    labels_valid = labels[valid_mask]

    np.random.seed(random_state)
    actual_sample_size = min(sample_size, n_valid)
    indices = np.random.choice(n_valid, size=actual_sample_size, replace=False)
    X_sub = X_valid[indices]
    labels_sub = labels_valid[indices]

    # Pastikan sub-sampel memiliki minimal 2 klaster
    if len(np.unique(labels_sub)) >= 2:
        sil = float(silhouette_score(X_sub, labels_sub))
        db = float(davies_bouldin_score(X_sub, labels_sub))
        ch = float(calinski_harabasz_score(X_sub, labels_sub))
    else:
        sil, db, ch = np.nan, np.nan, np.nan

    return {
        'silhouette': sil,
        'davies_bouldin': db,
        'calinski_harabasz': ch,
        'n_clusters': len(unique_clusters),
        'n_noise': int(np.sum(labels == -1))
    }


def audit_cluster_sizes(labels):
    """
    Mengaudit distribusi ukuran klaster dan mengklasifikasikan ke dalam 5 kategori aturan Tahap 5:
    - >= 50 job: Majority/stable cluster
    - 30-49 job: Minor cluster
    - 10-29 job: Minority cluster
    - 5-9 job: Rare cluster
    - < 5 job: Outlier/rare cluster
    """
    unique, counts = np.unique(labels, return_counts=True)
    summary = []
    
    for cluster_id, count in zip(unique, counts):
        if cluster_id == -1:
            category = 'Noise / Unclassified'
            sep_model = 'Tidak'
            feat_avail = 'Ya (sebagai noise indicator)'
            eval_per = 'Ya (analisis exploratory pencilan)'
        elif count >= 50:
            category = STAGE_5_RULES['majority']['label']
            sep_model = STAGE_5_RULES['majority']['separate_model']
            feat_avail = STAGE_5_RULES['majority']['cluster_feature']
            eval_per = STAGE_5_RULES['majority']['eval_per_cluster']
        elif 30 <= count <= 49:
            category = STAGE_5_RULES['minor']['label']
            sep_model = STAGE_5_RULES['minor']['separate_model']
            feat_avail = STAGE_5_RULES['minor']['cluster_feature']
            eval_per = STAGE_5_RULES['minor']['eval_per_cluster']
        elif 10 <= count <= 29:
            category = STAGE_5_RULES['minority']['label']
            sep_model = STAGE_5_RULES['minority']['separate_model']
            feat_avail = STAGE_5_RULES['minority']['cluster_feature']
            eval_per = STAGE_5_RULES['minority']['eval_per_cluster']
        elif 5 <= count <= 9:
            category = STAGE_5_RULES['rare']['label']
            sep_model = STAGE_5_RULES['rare']['separate_model']
            feat_avail = STAGE_5_RULES['rare']['cluster_feature']
            eval_per = STAGE_5_RULES['rare']['eval_per_cluster']
        else: # < 5
            category = STAGE_5_RULES['outlier']['label']
            sep_model = STAGE_5_RULES['outlier']['separate_model']
            feat_avail = STAGE_5_RULES['outlier']['cluster_feature']
            eval_per = STAGE_5_RULES['outlier']['eval_per_cluster']

        summary.append({
            'cluster_id': cluster_id,
            'count': int(count),
            'percentage': round(float(count / len(labels) * 100), 3),
            'category': category,
            'separate_model_eligible': sep_model,
            'cluster_feature_eligible': feat_avail,
            'per_cluster_eval_eligible': eval_per
        })

    audit_df = pd.DataFrame(summary).sort_values(by='count', ascending=False).reset_index(drop=True)
    return audit_df


def profile_extreme_outliers(df, labels, top_n=20):
    """
    Mengekstrak profil mendalam job-job yang berada di klaster berukuran < 5 atau noise (-1).
    Mengidentifikasi apakah job tersebut merupakan job raksasa penghabis sumber daya klaster.
    """
    audit = audit_cluster_sizes(labels)
    micro_clusters = audit[(audit['count'] < 5) | (audit['cluster_id'] == -1)]['cluster_id'].tolist()
    
    df_out = df.copy()
    df_out['cluster_id'] = labels
    outlier_jobs = df_out[df_out['cluster_id'].isin(micro_clusters)].copy()
    
    cols_to_view = [
        'id_job', 'cluster_id', 'nodes_alloc', 'cpus_req', 'mem_req_tres',
        'gpu_count_req', 'partition', 'constraints', 'job_type', 'model',
        'runtime', 'p95_cpu_util', 'p95_rss_kb', 'p95_gpu_util', 'p95_gpu_mem_mib'
    ]
    present_cols = [c for c in cols_to_view if c in outlier_jobs.columns]
    return outlier_jobs[present_cols].head(top_n)


def evaluate_quantile_feasibility(labels, tau=0.95, min_samples=50):
    """
    Evaluasi kelayakan matematis dan operasional untuk Multi-Output Quantile Prediction:
    - Teoretis minimal kuantil 0.95: N >= 1 / (1 - tau) = 20 sampel
    - Empiris untuk cross-validation (train 60%, val 20%, test 20%): N >= 50 sampel
    - Menghitung persentase populasi yang berada di klaster layak (eligible) vs tidak layak.
    """
    audit = audit_cluster_sizes(labels)
    regular_clusters = audit[audit['cluster_id'] != -1]
    
    eligible = regular_clusters[regular_clusters['count'] >= min_samples]
    ineligible = regular_clusters[regular_clusters['count'] < min_samples]
    noise = audit[audit['cluster_id'] == -1]

    n_total = len(labels)
    n_eligible = eligible['count'].sum()
    n_ineligible = ineligible['count'].sum()
    n_noise = noise['count'].sum() if not noise.empty else 0

    feasibility_report = {
        'tau': tau,
        'min_samples_threshold': min_samples,
        'total_jobs': int(n_total),
        'eligible_jobs': int(n_eligible),
        'eligible_percentage': round(float(n_eligible / n_total * 100), 2),
        'ineligible_jobs': int(n_ineligible),
        'ineligible_percentage': round(float(n_ineligible / n_total * 100), 2),
        'noise_jobs': int(n_noise),
        'noise_percentage': round(float(n_noise / n_total * 100), 2),
        'n_clusters_eligible': len(eligible),
        'n_clusters_ineligible': len(ineligible),
        'recommendation': (
            'LAYAK UNTUK HYBRID / TWO-TIER ARCHITECTURE' if n_eligible / n_total >= 0.90
            else 'TIDAK LAYAK UNTUK SEPARATE MODELS — HARUS MENGGUNAKAN GLOBAL CLUSTER-CONDITIONED MODEL'
        )
    }
    return feasibility_report

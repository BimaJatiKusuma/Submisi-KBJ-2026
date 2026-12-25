# Panduan Reproduksi Penelitian (`src/`)

Panduan ini berisi tata cara instalasi, konfigurasi, serta urutan eksekusi kode agar mahasiswa atau peneliti lain dapat memverifikasi dan mereproduksi seluruh hasil eksperimen penelitian **Multi-Output Quantile Resource Prediction ($\tau = 0.95$) pada MIT SuperCloud HPC**.

---

## 1. Prasyarat Sistem & Instalasi Lingkungan

### Prasyarat Perangkat Keras & Lunak

- **OS**: Linux / macOS / Windows (WSL2 disarankan untuk bash wrapper Tahap 1)
- **Python**: versi `3.10+` (diuji pada Python `3.10.12`)
- **RAM**: minimal `8 GB` (disarankan `16 GB` untuk pemrosesan matriks klaster & pelatihan GBDT)
- **Ruang Disk**: minimal `2 GB` kosong (untuk reproduksi Tahap 2–4)

### Instalasi Library Python

Disarankan menggunakan *virtual environment* agar tidak bentrok dengan paket sistem:

```bash
cd 6025261011_Ali_Mangsur/src

# 1. Buat dan aktifkan virtual environment
python3 -m venv .venv
source .venv/bin/activate   # Linux / macOS
# .venv\Scripts\activate    # Windows PowerShell

# 2. Instal seluruh dependensi
pip install --upgrade pip
pip install -r requirements.txt
```

> **Versi Reproduksi:**  
> `numpy==2.2.6`, `pandas==2.3.2`, `scipy==1.15.3`, `scikit-learn==1.7.2`, `lightgbm==4.7.0`, `xgboost==3.2.0`, `catboost==1.2.10`, `matplotlib==3.10.9`, `seaborn==0.13.2`, `joblib==1.6.0`, `tabulate==0.9.0`.

---

## 2. Struktur Kode & Alur Data

```text
6025261011_Ali_Mangsur/
├── README.md                              # Identitas, abstrak, keywords, lisensi & spesifikasi environment
├── LICENSE                                # Lisensi ganda (MIT untuk kode, CC BY 4.0 untuk paper & hasil)
├── datasets.md                            # Daftar URL dataset MIT SuperCloud
├── paper/                                 # Draft paper LaTeX (main.tex, sections/, figures/, main.pdf)
├── src/
│   ├── README.md                          # Panduan ini
│   ├── requirements.txt                   # Daftar library Python
│   ├── run_all.py                         # Orkestrator otomatis (Tahap 2 -> 3 -> 4)
│   ├── 01_data_extraction/                # Tahap 1: Ekstraksi raw MIT SuperCloud (ada README.md sendiri)
│   ├── 02_job_grouping/                   # Tahap 2: Clustering (K-Means, Hierarchical, HDBSCAN) & Seleksi
│   ├── 03_multi_output_prediction/        # Tahap 3: Pelatihan 11 model GBDT (LightGBM, XGBoost, CatBoost)
│   └── 04_evaluation_and_ablation/        # Tahap 4: Evaluasi statistik, Ablation RQ1-RQ4, Simulasi HPC & 7 Figur
└── results/
    ├── 01_data_extraction/                # Output Tahap 1 (tautan unduhan final-telemetry-fitures.csv)
    ├── 02_job_grouping/                   # Output Tahap 2 (metrik klaster & tautan unduhan selected_best_clusters.csv)
    ├── 03_multi_output_prediction/        # Output Tahap 3 (11 pred_*.csv & tabel ringkasan)
    └── 04_evaluation_and_ablation/        # Output Tahap 4 (6 tabel CSV evaluasi, pred_early_telemetry_only.csv & 7 figur PNG/PDF)
```

---

## 3. Cara Menjalankan Reproduksi

### Opsi 1 — Eksekusi Otomatis End-to-End (Direkomendasikan)

Unduh terlebih dahulu dataset hasil ekstraksi Tahap 1 (`final-telemetry-fitures.csv`) melalui tautan pada `results/01_data_extraction/link_to_data_extraction_result.txt` dan letakkan di `results/01_data_extraction/final-telemetry-fitures.csv`. Setelah berkas tersedia, Anda dapat langsung mereproduksi **Tahap 2 → Tahap 3 → Tahap 4** dengan satu perintah:

```bash
cd 6025261011_Ali_Mangsur/src
python3 run_all.py
```

Opsi tambahan pada `run_all.py`:

- **Hanya jalankan tahap tertentu** (misalnya hanya Tahap 3 dan 4):
  ```bash
  python3 run_all.py --stages 3 4
  ```
- **Mode cepat Tahap 2** (lewati sweep Hierarchical & HDBSCAN, langsung seleksi K-Means $k=10$ lalu lanjut Tahap 3 & 4):
  ```bash
  python3 run_all.py --skip-slow-clustering
  ```

---

### Opsi 2 — Eksekusi Manual per Tahap

#### Tahap 1: Ekstraksi Data Mentah (`01_data_extraction/`) — *Opsional*

Diperlukan **hanya** jika Anda ingin mengulang ekstraksi dari raw dataset MIT SuperCloud (`https://dcc.mit.edu/data/`). Silakan ikuti panduan lengkap di [`01_data_extraction/README.md`](01_data_extraction/README.md).

#### Tahap 2: Job Grouping & Clustering (`02_job_grouping/`)

Membaca `results/01_data_extraction/final-telemetry-fitures.csv` ($N = 309.036$ job valid setelah filter `runtime >= 300s` dan `state == COMPLETED`) dan menghasilkan `results/02_job_grouping/selected_best_clusters.csv`:

```bash
cd 6025261011_Ali_Mangsur/src/02_job_grouping

python3 run_kmeans.py          # Sweep K-Means (k=5,8,10,15,20; 3 seed)
python3 run_hierarchical.py    # Sweep Agglomerative (Ward vs Average, sample N=20.000)
python3 run_hdbscan.py         # Sweep HDBSCAN (sample N=30.000)
python3 evaluate_clusters.py   # Seleksi akhir K-Means k=10, audit N>=50, & kompilasi tabel komparasi
```

#### Tahap 3: Multi-Output Quantile Prediction (`03_multi_output_prediction/`)

Membaca `results/02_job_grouping/selected_best_clusters.csv`, menerapkan split kronologis ketat **60% Train / 20% Val / 20% Test ($N = 61.808$ job)**, melatih 9 kombinasi GBDT (LightGBM, XGBoost, CatBoost × Baseline, Paradigma B, Paradigma C) + 2 model kontrol (Mean Regression MSE & Scheduler-Only), dan menyimpan seluruh hasil ke `results/03_multi_output_prediction/`:

```bash
cd 6025261011_Ali_Mangsur/src/03_multi_output_prediction
python3 run_experiments.py
```

#### Tahap 4: Evaluasi, Uji Statistik, Ablation Study & Figur Publikasi (`04_evaluation_and_ablation/`)

Membaca `selected_best_clusters.csv` dan 11 prediksi Tahap 3, melatih model kontrol ke-12 (`Early-Telemetry-Only`), menjalankan uji Wilcoxon Signed-Rank, Bootstrap 95% CI ($B=1.000$), segmentasi CPU vs GPU, simulasi operasional HPC, kalibrasi kuantil, serta membuat 7 figur publikasi (`.png` & `.pdf`) di `results/04_evaluation_and_ablation/`:

```bash
cd 6025261011_Ali_Mangsur/src/04_evaluation_and_ablation
python3 run_evaluation.py
```

---

## 4. Verifikasi Hasil Reproduksi

Setelah menjalankan pipeline, cocokkan hasil di `results/03_multi_output_prediction/comparison_metrics_summary.csv` dan `results/04_evaluation_and_ablation/overall_performance_and_statistical_tests.csv` dengan metrik acuan utama penelitian berikut:

| Model / Konfigurasi                              | Mean Pinball Loss ($\tau=0.95$) | Mean QCP (%)    | RAM RSS UPR (%)     | VRAM Mem UPR (%)   | Peran Temuan                                             |
| ------------------------------------------------ | :-----------------------------: | :-------------: | :-----------------: | :----------------: | -------------------------------------------------------- |
| **CatBoost — Paradigma B (Cluster-Conditioned)** | **$\approx 1,330 \times 10^6$** | $\approx 81,25$ | **$\approx 13,81$** | $\approx 18,17$    | **Terbaik Keseluruhan & Proteksi RAM Teraman**           |
| **LightGBM — Paradigma C (Two-Tier Hybrid)**     | $\approx 1,494 \times 10^6$     | $\approx 71,99$ | $\approx 29,64$     | **$\approx 5,56$** | **Proteksi VRAM GPU Terbaik (mendekati batas ideal 5%)** |
| **LightGBM — Control Mean Regression (MSE)**     | $\approx 2,322 \times 10^6$     | $\approx 51,08$ | **$\approx 53,39$** | $\approx 25,59$    | **Kontrol RQ3: Kegagalan OOM Fatal**                     |

Pastikan pula ketujuh figur publikasi (`fig1` s.d. `fig7`, masing-masing `.png` dan `.pdf` = 14 berkas) telah terbentuk di `results/04_evaluation_and_ablation/figures/`.

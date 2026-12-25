# Tahap 1: Ekstraksi Data Telemetri & Scheduler (`01_data_extraction`)

Direktori ini berisi seluruh skrip untuk mengekstrak fitur telemetri awal (*early telemetry* 5 menit pertama) dan target ground-truth persentil ke-95 ($\tau = 0.95$) dari **MIT SuperCloud Dataset** mentah menjadi dataset tabular siap latih `final-telemetry-fitures.csv`.

> **Catatan Penting (Opsional untuk Reproduksi Cepat):**
> Data mentah *time-series* MIT SuperCloud berukuran sangat besar (ratusan GB). Apabila Anda hanya ingin memverifikasi atau mereproduksi eksperimen inti penelitian (**Tahap 2: Job Grouping → Tahap 3: Multi-Output Quantile Prediction → Tahap 4: Evaluasi & Ablation Study**), **Anda dapat melewati Tahap 1 ini** dengan mengunduh file hasil ekstraksi (`final-telemetry-fitures.csv`) melalui tautan pada `6025261011_Ali_Mangsur/results/01_data_extraction/link_to_data_extraction_result.txt` dan meletakkannya di:
> `6025261011_Ali_Mangsur/results/01_data_extraction/final-telemetry-fitures.csv`

---

## 1. Prasyarat Pengunduhan Dataset Mentah

Jika Anda ingin mengulang proses ekstraksi dari data mentah sejak awal:

1. **Unduh MIT SuperCloud Dataset** secara resmi melalui situs MIT Lincoln Laboratory / SuperCloud Data Center:
   - URL: **[https://dcc.mit.edu/data/](https://dcc.mit.edu/data/)**
   - Pilih rilis **MIT SuperCloud Dataset (202201)** yang mencakup:
     - Log penjadwal Slurm (`slurm-log.csv`)
     - Label workload Deep Learning (`labelled_jobids.csv`, opsional)
     - Direktori *time-series* CPU (`cpu/`)
     - Direktori *time-series* GPU (`gpu/`)
2. Pastikan dependensi Python (`numpy` dan `pandas`) sudah terinstal melalui `6025261011_Ali_Mangsur/src/requirements.txt`.

---

## 2. Lokasi Penyimpanan Dataset Mentah

Simpan atau ekstrak seluruh berkas dataset mentah yang telah diunduh ke dalam direktori default **`6025261011_Ali_Mangsur/data_raw/`** dengan struktur persis sebagai berikut:

```text
6025261011_Ali_Mangsur/
└── data_raw/
    ├── slurm-log.csv               # Log metadata & alokasi Slurm
    ├── labelled_jobids.csv         # (Opsional) Label arsitektur model DL
    ├── cpu/                        # Subfolder berisi berkas *-timeseries.csv
    │   ├── 0000/
    │   │   └── <id_job>-timeseries.csv
    │   └── ...
    └── gpu/                        # Subfolder berisi berkas log GPU *.csv
        ├── 0000/
        │   └── <id_job>-<rack>-<node>.csv
        └── ...
```

### Alternatif Tanpa Memindahkan / Menyalin Data Besar
Jika dataset mentah sudah tersimpan di lokasi lain (misalnya di drive eksternal atau mount NFS/Samba), Anda tidak perlu menyalinnya. Cukup atur variabel lingkungan `MIT_RAW_DIR` sebelum menjalankan skrip:

```bash
export MIT_RAW_DIR="/path/ke/mit-supercloud-202201"
```

Secara default, seluruh output hasil ekstraksi akan disimpan ke `6025261011_Ali_Mangsur/results/01_data_extraction/` (dapat diubah melalui `export MIT_OUT_DIR="/path/output"`).

---

## 3. Urutan Menjalankan Skrip Ekstraksi Data

Masuk terlebih dahulu ke direktori skrip Tahap 1:

```bash
cd 6025261011_Ali_Mangsur/src/01_data_extraction
```

### Opsi A — Menjalankan Langkah demi Langkah (Manual)

Jalankan keempat skrip berikut **sesuai urutan**:

1. **Ekstraksi Fitur Telemetri CPU** (menghasilkan `results/01_data_extraction/cpu_features.csv`):
   ```bash
   python3 extract_cpu.py --workers 4
   ```
   *Mengekstrak statistik early-telemetry 5 menit pertama (mean, std, max, slope, I/O read/write) serta ground-truth `p95_cpu_util` dan `p95_rss_kb`.*

2. **Ekstraksi Fitur Telemetri GPU** (menghasilkan `results/01_data_extraction/gpu_features.csv`):
   ```bash
   python3 extract_gpu.py --workers 4 --chunk-size 250000
   ```
   *Menggunakan streaming chunk & histogram exact-quantile agar aman terhadap memori RAM. Jika proses terhenti di tengah jalan, tambahkan flag `--resume` untuk melanjutkan dari checkpoint terakhir.*

3. **Penggabungan Telemetri CPU & GPU** (menghasilkan `results/01_data_extraction/telemetry_fitures.csv`):
   ```bash
   python3 merge_telemetry.py
   ```
   *Melakukan outer join antara fitur CPU dan GPU berdasarkan `id_job`.*

4. **Penggabungan Akhir dengan Log Scheduler Slurm** (menghasilkan `results/01_data_extraction/final-telemetry-fitures.csv`):
   ```bash
   python3 merge_final.py
   ```
   *Melakukan parsing TRES (CPU, RAM, GPU Volta/Tesla), menghitung fitur turunan (`wait_time`, `runtime`, `submit_hour`, `cpu_per_node`, `is_gpu_job`, dll.), menggabungkannya dengan telemetri via inner join, serta menempelkan label model DL jika `labelled_jobids.csv` tersedia.*

---

### Opsi B — Menjalankan Otomatis di Background (`run_extraction.sh`)

Karena ekstraksi penuh membutuhkan waktu lama, tersedia pembungkus bash (`nohup`) yang menjalankan keempat langkah di atas secara otomatis dan menyimpan log di `results/01_data_extraction/logs/`:

```bash
# Jalankan seluruh tahapan (cpu -> gpu -> merge) secara berurutan
WORKERS=4 bash run_extraction.sh all

# Atau jalankan sub-tugas tertentu saja:
WORKERS=4 bash run_extraction.sh cpu
WORKERS=4 GPU_RESUME=1 bash run_extraction.sh gpu
bash run_extraction.sh merge
```

---

## 4. Verifikasi Output Tahap 1

Tahap 1 dinyatakan berhasil apabila berkas berikut terbentuk di `6025261011_Ali_Mangsur/results/01_data_extraction/`:
- `final-telemetry-fitures.csv` (~162 MB, >300.000 baris job, 62 kolom fitur + target `p95_*`).

Setelah berkas ini tersedia, Anda dapat melanjutkan ke **Tahap 2 (`02_job_grouping`)** sesuai panduan di [`../README.md`](../README.md).

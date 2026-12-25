# Job Grouping-Based Multi-Output Quantile Prediction for Peak Resource Usage on Heterogeneous HPC Clusters Using the MIT Supercloud Dataset

## Author Information
- **Full Name**: Ali Mangsur
- **NRP**: 6025261011
- **Email**: 6025261011@student.its.ac.id
- **Program**: Master Program in Informatics, Institut Teknologi Sepuluh Nopember (ITS), Surabaya, Indonesia
- **Course**: Network Centric Computation (KBJ 2026)

---

## Abstract
Heterogeneous high-performance computing (HPC) clusters often experience resource underutilization and long queue delays because users submit conservative resource requests, whereas under-allocation of host memory risks job termination from out-of-memory (OOM) errors. Conventional predictive schedulers typically estimate a single metric using conditional means or heuristic safety margins. This study evaluates a framework that combines pre-runtime job grouping with multi-output quantile regression ($\tau = 0.95$) to estimate 95th-percentile peak usage across four resource dimensions concurrently: CPU utilization, host memory (RAM), GPU compute utilization, and GPU memory (VRAM). Using 309,037 completed jobs from the MIT Supercloud dataset arranged in a strict chronological split (61,808 test jobs), CatBoost conditioned on static cluster identity attains the lowest composite pinball loss ($1.330 \times 10^6$) and limits host RAM under-prediction to 13.81%, compared with 53.39% for mean-squared regression. A two-tier hierarchical LightGBM configuration limits GPU VRAM under-prediction to 5.56%, near the nominal 5.0% risk target at $\tau = 0.95$. Adding hardware telemetry from the first five minutes of execution reduces GPU memory under-prediction by 72.7% relative to static scheduler metadata alone (from 20.39% to 5.56% under hierarchical LightGBM, and 71.2% within the baseline configuration). Trace replay simulations against Slurm accounting records show that quantile-based bounds reduce statically requested host memory allocations by 36.4% to 57.1% along a quantifiable trade-off curve between memory reserve and OOM risk.

---

## Keywords
High-performance computing, job grouping, K-Means clustering, multi-output quantile regression, peak resource usage, MIT Supercloud, Slurm trace replay.

---

## Directory Structure
```text
6025261011_Ali_Mangsur/
├── .gitignore                             # LaTeX build artifacts ignore rules (*.aux, *.log, *.bbl, etc.)
├── README.md                              # Research overview, metadata, license scope, and environment details
├── LICENSE                                # Dual license for source code (MIT) and paper/results (CC BY 4.0)
├── datasets.md                            # Official URLs for the MIT SuperCloud dataset
├── paper/                                 # LaTeX manuscript sources (main.tex, sections/, figures/, references.bib, IEEEtran.bst) and main.pdf
├── src/                                   # Reproducible 4-stage Python pipeline (see src/README.md for execution guide)
│   ├── README.md
│   ├── requirements.txt
│   ├── run_all.py
│   ├── 01_data_extraction/
│   ├── 02_job_grouping/
│   ├── 03_multi_output_prediction/
│   └── 04_evaluation_and_ablation/
└── results/                               # Experimental outputs, summary tables, and publication figures
    ├── 01_data_extraction/                # Stage 1 extracted telemetry features (external link for >100 MB CSV)
    ├── 02_job_grouping/                   # Stage 2 clustering metrics, labels, and outlier profiles
    ├── 03_multi_output_prediction/        # Stage 3 predictions and model comparison summaries
    └── 04_evaluation_and_ablation/        # Stage 4 statistical tests, ablation tables, and 7 figures (PNG & PDF)
```

> **Note on Large Intermediate Files**: Files exceeding GitHub's 100 MB file-size limit (such as `results/01_data_extraction/final-telemetry-fitures.csv` and `results/02_job_grouping/selected_best_clusters.csv`) are hosted externally and referenced via link files inside their respective `results/` subdirectories. Detailed reproduction instructions are available in [src/README.md](src/README.md).

---

## License Scope
This submission applies a dual-licensing model specific to this author's work (see [LICENSE](LICENSE) for full terms):
- **Source Code (`src/`)**: Licensed under the **MIT License** (Open Source Software).
- **Paper, Documentation, and Research Results (`paper/`, `results/`, `README.md`, `datasets.md`)**: Licensed under **Creative Commons Attribution 4.0 International (CC BY 4.0)**.

---

## Environment, Language, and Library Versions
This repository uses Python virtual environments with `pip` (`src/requirements.txt`) rather than Docker/nix-flake/devenv. Below are the exact tested versions used for validation and reproduction:

- **Programming Language**: Python `3.10.12` (compatible with Python `3.10+`)
- **Operating System**: Linux (WSL2/macOS/Linux supported)
- **Core Data & Scientific Libraries**:
  - `numpy==2.2.6` (`>=1.24.0`)
  - `pandas==2.3.2` (`>=2.0.0`)
  - `scipy==1.15.3` (`>=1.11.0`)
  - `joblib==1.6.0` (`>=1.3.0`)
- **Machine Learning & Clustering Frameworks**:
  - `scikit-learn==1.7.2` (`>=1.4.0`)
  - `lightgbm==4.7.0` (`>=4.0.0`)
  - `xgboost==3.2.0` (`>=2.0.0`)
  - `catboost==1.2.10` (`>=1.2.0`)
- **Visualization & Reporting**:
  - `matplotlib==3.10.9` (`>=3.8.0`)
  - `seaborn==0.13.2` (`>=0.13.0`)
  - `tabulate==0.9.0` (`>=0.9.0`)

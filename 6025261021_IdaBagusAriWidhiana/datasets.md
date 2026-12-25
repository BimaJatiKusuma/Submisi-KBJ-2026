# Datasets

## 1. Academic Relational Dataset (SISTER-like Schema)

This benchmark models a relational academic dataset inspired by the Indonesian higher education information system (**SISTER** — *Sistem Informasi Sumberdaya Terintegrasi*), following the relational workload structure evaluated by Niswar et al. (2024).

- **Reference System:** SISTER Kemdikbudristek — https://sister.kemdikbud.go.id/
- **Workload Modeling Reference:** M. Niswar, R. A. Safruddin, A. Bustamin, and I. Aswad, *"Performance Evaluation of Microservices Communication with REST, GraphQL, and gRPC,"* International Journal of Electronics and Telecommunications, vol. 70, no. 2, pp. 429–436, 2024. DOI: https://doi.org/10.24425/ijet.2024.149562

## 2. Reproducible Synthetic Seed Data

Because production SISTER records contain personal lecturer identifiers (NIDN/NIP), this repository includes a deterministic synthetic dataset generator and SQL seed files in `src/dataset/` for full reproducibility:

- `src/dataset/schema.sql` — PostgreSQL 16 relational schema defining `lecturers` (Flat entity) and `formal_educations` (1-to-N Nested entity).
- `src/dataset/generate_seed.js` — Node.js generator producing **2,500 lecturer records** and **7,500 formal education records** (3 degrees per lecturer: S1, S2, S3).
- `src/dataset/seed.sql` — Pre-generated SQL dump automatically loaded by Docker Compose during PostgreSQL container initialization.

## 3. Experimental Benchmark Results Dataset

All 540 empirical benchmark runs collected during the experiment are published directly in `results/`:

- `results/benchmark_raw_07-11-2026.csv` — Per-run metrics across all 540 factorial runs.
- `results/benchmark_aggregated_07-11-2026.csv` — Mean, standard deviation, and CV% per test cell.
- `results/benchmark_aggregated_with_std_07-11-2026.csv` — Complete aggregated table including per-metric standard deviations.


"""
merge_telemetry.py — Join CPU and GPU feature files into one table.

Input:
    results/01_data_extraction/cpu_features.csv
    results/01_data_extraction/gpu_features.csv

Output:
    results/01_data_extraction/telemetry_fitures.csv  (outer join on id_job)

Usage:
    python3 merge_telemetry.py
"""
import os
import sys
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import OUTPUT_DIR

CPU_FILE = os.path.join(OUTPUT_DIR, "cpu_features.csv")
GPU_FILE = os.path.join(OUTPUT_DIR, "gpu_features.csv")
OUT_FILE = os.path.join(OUTPUT_DIR, "telemetry_fitures.csv")


def main():
    if not os.path.exists(CPU_FILE):
        raise FileNotFoundError(f"Missing {CPU_FILE}. Run extract_cpu.py first.")
    if not os.path.exists(GPU_FILE):
        raise FileNotFoundError(f"Missing {GPU_FILE}. Run extract_gpu.py first.")

    cpu = pd.read_csv(CPU_FILE, dtype={"id_job": str})
    gpu = pd.read_csv(GPU_FILE, dtype={"id_job": str})

    print(f"[INFO] CPU rows: {len(cpu):,},  GPU rows: {len(gpu):,}")

    merged = pd.merge(cpu, gpu, on="id_job", how="outer", suffixes=("_cpu", "_gpu"))
    merged.to_csv(OUT_FILE, index=False)
    print(f"[OK] Merged telemetry -> {OUT_FILE} ({len(merged):,} rows)")


if __name__ == "__main__":
    main()

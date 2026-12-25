"""
extract_cpu.py — Extract CPU & Memory telemetry features per job.

For each  <job_id>-timeseries.csv:
  • Ground‑truth p95: computed over ALL rows (all steps).
  • Early‑telemetry (≤ 300 s): computed only over the 'batch' step rows,
    falling back to all rows if 'batch' is absent.
    Features: mean, std, max, slope of CPUUtilization and RSS.

Output: output/cpu_features.csv

Usage:
    python extract_cpu.py [--workers N] [--limit N]

    --workers  number of parallel worker processes (default: 4)
    --limit    process only the first N files (for testing)
"""
import os
import sys
import argparse
import csv
import numpy as np
import pandas as pd
import multiprocessing as mp
from functools import partial

sys.path.insert(0, os.path.dirname(__file__))
from utils import CPU_ROOT, OUTPUT_DIR, slope, job_id_from_cpu_filename, list_cpu_timeseries

OUTPUT_FILE = os.path.join(OUTPUT_DIR, "cpu_features.csv")

FIELDNAMES = [
    "id_job",
    # ground truth
    "p95_cpu_util",
    "p95_rss_kb",
    # early-telemetry CPU
    "cpu_mean_5m",
    "cpu_std_5m",
    "cpu_max_5m",
    "cpu_slope_5m",
    # early-telemetry memory
    "mem_mean_5m",
    "mem_std_5m",
    "mem_max_5m",
    "mem_slope_5m",
    # early-telemetry I/O
    "read_sum_5m",
    "write_sum_5m",
    # metadata
    "n_rows_total",
    "n_rows_early",
]


def process_one(fpath: str) -> dict | None:
    """Process a single timeseries CSV and return a feature dict."""
    job_id = job_id_from_cpu_filename(os.path.basename(fpath))
    try:
        df = pd.read_csv(fpath, dtype={"Step": str}, low_memory=False)
    except Exception as exc:
        print(f"[WARN] Cannot read {fpath}: {exc}", file=sys.stderr)
        return None

    # Cast numeric columns robustly
    for col in ["ElapsedTime", "CPUUtilization", "RSS", "ReadMB", "WriteMB"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # ── Ground truth p95 (all rows, all steps) ─────────────────────────────
    p95_cpu = df["CPUUtilization"].quantile(0.95)
    p95_rss = df["RSS"].quantile(0.95)
    n_total = len(df)

    # ── Early telemetry: prefer 'batch' step, fallback to all rows ──────────
    early_df = df[df["Step"] == "batch"] if "batch" in df["Step"].values else df
    early_df = early_df[early_df["ElapsedTime"] <= 300].dropna(
        subset=["ElapsedTime", "CPUUtilization", "RSS"]
    )
    n_early = len(early_df)

    if n_early == 0:
        feats = {k: np.nan for k in FIELDNAMES if k.endswith("_5m") or k in ("read_sum_5m", "write_sum_5m")}
    else:
        et = early_df["ElapsedTime"].values
        cpu = early_df["CPUUtilization"].values
        rss = early_df["RSS"].values
        feats = {
            "cpu_mean_5m":  float(np.nanmean(cpu)),
            "cpu_std_5m":   float(np.nanstd(cpu)),
            "cpu_max_5m":   float(np.nanmax(cpu)),
            "cpu_slope_5m": float(slope(et, cpu)),
            "mem_mean_5m":  float(np.nanmean(rss)),
            "mem_std_5m":   float(np.nanstd(rss)),
            "mem_max_5m":   float(np.nanmax(rss)),
            "mem_slope_5m": float(slope(et, rss)),
            "read_sum_5m":  float(early_df["ReadMB"].sum()),
            "write_sum_5m": float(early_df["WriteMB"].sum()),
        }

    return {
        "id_job":      job_id,
        "p95_cpu_util": round(float(p95_cpu), 4) if pd.notna(p95_cpu) else np.nan,
        "p95_rss_kb":   round(float(p95_rss), 4) if pd.notna(p95_rss) else np.nan,
        "n_rows_total": n_total,
        "n_rows_early": n_early,
        **feats,
    }


def main():
    parser = argparse.ArgumentParser(description="Extract CPU telemetry features.")
    parser.add_argument("--workers", type=int, default=4, help="Worker processes")
    parser.add_argument("--limit",   type=int, default=None, help="Max files to process")
    args = parser.parse_args()

    files = [fp for _, fp in list_cpu_timeseries(CPU_ROOT)]
    if args.limit:
        files = files[: args.limit]

    total = len(files)
    print(f"[INFO] Processing {total} CPU timeseries files with {args.workers} workers …")

    with open(OUTPUT_FILE, "w", newline="") as fout:
        writer = csv.DictWriter(fout, fieldnames=FIELDNAMES)
        writer.writeheader()

        done = 0
        with mp.Pool(processes=args.workers) as pool:
            for result in pool.imap_unordered(process_one, files, chunksize=50):
                if result is not None:
                    writer.writerow(result)
                done += 1
                if done % 5000 == 0 or done == total:
                    print(f"  {done}/{total} files done …")

    print(f"[OK] CPU features saved → {OUTPUT_FILE}")


if __name__ == "__main__":
    main()

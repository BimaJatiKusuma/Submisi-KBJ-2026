"""
merge_final.py — Merge telemetry features with slurm-log scheduler data
and derive additional scheduler features.

Inputs:
    results/01_data_extraction/telemetry_fitures.csv   (from merge_telemetry.py)
    <MIT_RAW_DIR>/slurm-log.csv                        (original MIT SuperCloud dataset)
    <MIT_RAW_DIR>/labelled_jobids.csv                  (optional DL model labels)

Output:
    results/01_data_extraction/final-telemetry-fitures.csv

Usage:
    python3 merge_final.py
"""
import os
import re
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import BASE_DIR, OUTPUT_DIR

TELEMETRY_FILE = os.path.join(OUTPUT_DIR, "telemetry_fitures.csv")
SLURM_FILE     = os.path.join(BASE_DIR, "slurm-log.csv")
LABELS_FILE    = os.path.join(BASE_DIR, "labelled_jobids.csv")
OUT_FILE       = os.path.join(OUTPUT_DIR, "final-telemetry-fitures.csv")

# ── TRES parsing ─────────────────────────────────────────────────────────────
# Format: "1=20,2=170000,4=1,5=20,1002=1"
# Mapping: 1=cpu, 2=mem, 4=node, 1001=gpu:tesla, 1002=gpu:volta


def parse_tres(tres_str: str, key: str) -> float:
    """Extract a numeric value from a TRES string by key id."""
    if not isinstance(tres_str, str):
        return np.nan
    match = re.search(rf"(?:^|,){key}=([^,]+)", tres_str)
    return float(match.group(1)) if match else np.nan


STATE_MAP = {
    3: "COMPLETED",
    4: "CANCELLED",
    5: "FAILED",
    6: "TIMEOUT",
    7: "NODE_FAIL",
    11: "OUT_OF_MEMORY",
    1024: "SPECIAL_EXIT",
}


def main():
    if not os.path.exists(TELEMETRY_FILE):
        raise FileNotFoundError(f"Missing {TELEMETRY_FILE}. Run merge_telemetry.py first.")
    if not os.path.exists(SLURM_FILE):
        raise FileNotFoundError(
            f"Missing {SLURM_FILE}. Download MIT SuperCloud dataset from https://dcc.mit.edu/data/ "
            f"and place slurm-log.csv in {BASE_DIR} (or set MIT_RAW_DIR)."
        )

    tel = pd.read_csv(TELEMETRY_FILE, dtype={"id_job": str})
    slurm = pd.read_csv(SLURM_FILE, dtype={"id_job": str}, low_memory=False)
    print(f"[INFO] Telemetry rows: {len(tel):,},  Slurm rows: {len(slurm):,}")

    # ── Derive scheduler features ────────────────────────────────────────────
    slurm["wait_time"]     = slurm["time_start"] - slurm["time_submit"]
    slurm["runtime"]       = slurm["time_end"]   - slurm["time_start"]
    slurm["submit_hour"]   = pd.to_datetime(slurm["time_submit"], unit="s").dt.hour
    slurm["submit_day_of_week"] = pd.to_datetime(slurm["time_submit"], unit="s").dt.dayofweek
    slurm["hour_of_day"]   = slurm["submit_hour"]
    slurm["day_of_week"]   = slurm["submit_day_of_week"]
    slurm["is_array_job"]  = (slurm["id_array_task"].astype(float) != 4294967294).astype(int)
    slurm["is_multi_node"] = (slurm["nodes_alloc"] > 1).astype(int)
    slurm["state_label"]   = slurm["state"].map(STATE_MAP).fillna("UNKNOWN")

    # Parse TRES columns
    slurm["cpu_req_tres"]     = slurm["tres_req"].apply(lambda x: parse_tres(x, "1"))
    slurm["mem_req_tres"]     = slurm["tres_req"].apply(lambda x: parse_tres(x, "2"))
    slurm["gpu_req_volta"]    = slurm["tres_req"].apply(lambda x: parse_tres(x, "1002"))
    slurm["gpu_req_tesla"]    = slurm["tres_req"].apply(lambda x: parse_tres(x, "1001"))
    slurm["gpu_count_req"]    = slurm[["gpu_req_volta", "gpu_req_tesla"]].sum(axis=1, min_count=1)
    slurm["requested_gpus"]   = slurm["gpu_count_req"]
    slurm["requested_cpus"]   = slurm["cpus_req"].fillna(slurm["cpu_req_tres"])
    slurm["requested_memory"] = slurm["mem_req"].fillna(slurm["mem_req_tres"])
    slurm["is_gpu_job"]       = (slurm["requested_gpus"] > 0).astype(int)
    slurm["cpu_per_node"]     = slurm["cpus_req"] / slurm["nodes_alloc"]

    sched_cols = [
        "id_job", "id_user", "nodes_alloc", "cpus_req", "requested_cpus",
        "constraints", "mem_req", "requested_memory", "partition", "priority",
        "state", "state_label", "timelimit", "time_submit", "time_start",
        "time_end", "job_type",
        "wait_time", "runtime", "submit_hour", "submit_day_of_week",
        "hour_of_day", "day_of_week", "is_array_job", "is_multi_node",
        "is_gpu_job", "cpu_req_tres", "mem_req_tres", "requested_gpus",
        "gpu_count_req", "cpu_per_node",
    ]

    slurm_sub = slurm[sched_cols]

    # ── Merge ────────────────────────────────────────────────────────────────
    merged = pd.merge(slurm_sub, tel, on="id_job", how="inner")
    print(f"[INFO] After inner join: {len(merged):,} rows")

    # ── Optional: attach DL model labels ─────────────────────────────────────
    if os.path.exists(LABELS_FILE):
        labels = pd.read_csv(LABELS_FILE, dtype={"id_job": str})
        merged = pd.merge(merged, labels, on="id_job", how="left")
        n_labelled = merged["model"].notna().sum()
        print(f"[INFO] Attached DL model labels ({n_labelled:,} labelled jobs)")

    merged.to_csv(OUT_FILE, index=False)
    print(f"[OK] Final features -> {OUT_FILE} ({len(merged):,} rows, {len(merged.columns)} columns)")


if __name__ == "__main__":
    main()

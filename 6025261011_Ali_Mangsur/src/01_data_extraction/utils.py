"""
utils.py — Shared helper functions for MIT SuperCloud telemetry extraction.

Paths are configurable via environment variables:
  - MIT_RAW_DIR : Directory containing raw MIT SuperCloud dataset
                  (default: 6025261011_Ali_Mangsur/data_raw)
  - MIT_OUT_DIR : Output directory for extracted CSVs
                  (default: 6025261011_Ali_Mangsur/results/01_data_extraction)
"""
import os
import numpy as np
import pandas as pd

# ── Paths ────────────────────────────────────────────────────────────────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT  = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))

BASE_DIR   = os.path.abspath(os.environ.get("MIT_RAW_DIR", os.path.join(REPO_ROOT, "data_raw")))
CPU_ROOT   = os.path.join(BASE_DIR, "cpu")
GPU_ROOT   = os.path.join(BASE_DIR, "gpu")
OUTPUT_DIR = os.path.abspath(os.environ.get("MIT_OUT_DIR", os.path.join(REPO_ROOT, "results", "01_data_extraction")))
os.makedirs(OUTPUT_DIR, exist_ok=True)


# ── Helpers ──────────────────────────────────────────────────────────────────

def slope(x: np.ndarray, y: np.ndarray) -> float:
    """OLS slope (degree-1 polyfit). Returns NaN when < 2 valid points."""
    mask = np.isfinite(x) & np.isfinite(y)
    x, y = x[mask], y[mask]
    if len(x) < 2:
        return np.nan
    return np.polyfit(x, y, 1)[0]


def hist_quantile_linear(counts: np.ndarray, q: float, offset: float = 0.0) -> float:
    """Exact quantile from a value histogram, matching pandas' default
    ``interpolation='linear'``.
    """
    n = int(counts.sum())
    if n == 0:
        return float("nan")
    counts = np.asarray(counts)

    if q <= 0.0:
        idx = int(np.argmax(counts > 0))
        return float(idx + offset)
    if q >= 1.0:
        idx = int(len(counts) - 1 - np.argmax(counts[::-1] > 0))
        return float(idx + offset)

    pos = q * (n - 1)
    lo = int(np.floor(pos))
    hi = int(np.ceil(pos))
    frac = pos - lo

    cum = np.cumsum(counts)

    def value_at_rank(r: int) -> float:
        return float(np.searchsorted(cum, r + 1, side="left") + offset)

    if lo == hi:
        return value_at_rank(lo)
    v_lo = value_at_rank(lo)
    v_hi = value_at_rank(hi)
    return v_lo + frac * (v_hi - v_lo)


def job_id_from_cpu_filename(fname: str) -> str:
    """'19239427758512-timeseries.csv' -> '19239427758512'"""
    return fname.split("-")[0]


def job_id_from_gpu_filename(fname: str) -> str:
    """'33785402657378-r9175025-n976057.csv' -> '33785402657378'"""
    return fname.split("-")[0]


def list_cpu_timeseries(cpu_root: str = CPU_ROOT):
    """Yield (subfolder, filepath) for every *-timeseries.csv under cpu/."""
    if not os.path.isdir(cpu_root):
        raise FileNotFoundError(
            f"Raw CPU directory not found: {cpu_root}\n"
            f"Please download MIT SuperCloud dataset from https://dcc.mit.edu/data/ "
            f"and place it in {BASE_DIR} (or set MIT_RAW_DIR)."
        )
    for sub in sorted(os.listdir(cpu_root)):
        subpath = os.path.join(cpu_root, sub)
        if not os.path.isdir(subpath):
            continue
        for f in os.listdir(subpath):
            if f.endswith("-timeseries.csv"):
                yield sub, os.path.join(subpath, f)


def list_gpu_files(gpu_root: str = GPU_ROOT):
    """Yield (subfolder, filepath) for every *.csv under gpu/."""
    if not os.path.isdir(gpu_root):
        raise FileNotFoundError(
            f"Raw GPU directory not found: {gpu_root}\n"
            f"Please download MIT SuperCloud dataset from https://dcc.mit.edu/data/ "
            f"and place it in {BASE_DIR} (or set MIT_RAW_DIR)."
        )
    for sub in sorted(os.listdir(gpu_root)):
        subpath = os.path.join(gpu_root, sub)
        if not os.path.isdir(subpath):
            continue
        for f in os.listdir(subpath):
            if f.endswith(".csv"):
                yield sub, os.path.join(subpath, f)


def gpu_files_by_job(gpu_root: str = GPU_ROOT):
    """Return dict job_id -> [filepath, ...] grouping multi-node GPU files."""
    jobs: dict[str, list[str]] = {}
    for _, fpath in list_gpu_files(gpu_root):
        jid = job_id_from_gpu_filename(os.path.basename(fpath))
        jobs.setdefault(jid, []).append(fpath)
    return jobs

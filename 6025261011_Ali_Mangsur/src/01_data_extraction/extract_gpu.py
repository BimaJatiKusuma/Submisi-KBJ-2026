"""
extract_gpu.py — Extract GPU telemetry features per job (low‑RAM streaming).

Design goals
------------
* **Bounded memory.** A single GPU CSV can reach >1.6 GB (~20 M rows) and one
  job can span dozens of such files. The previous implementation concatenated
  every chunk of a job in RAM before computing statistics, which could require
  many GB. This version never materialises the whole job:
    - Ground‑truth p95 is computed from **value histograms** accumulated
      chunk‑by‑chunk (O(#bins) memory).
    - Only the 5‑minute early window is buffered, and that window is inherently
      small (≤ ~3000 rows per GPU at 10 Hz).
  Peak RAM per worker is therefore a few tens of MB (plus one 250 k‑row chunk),
  independent of job size.
* **Incremental output.** Each finished job is written to the result CSV
  immediately, then the pool moves on to the next job.
* **Low‑RAM friendly by default.** ``--chunk-size`` defaults to 250 000 rows;
  lower it further on very constrained machines.

For each job:
  • Ground‑truth p95: utilization_gpu_pct and memory_used_MiB over ALL rows.
  • Early‑telemetry (first 300 s from the earliest timestamp): mean, std, max,
    slope of utilization_gpu_pct, memory_used_MiB, and power_draw_W.

Output: output/gpu_features.csv

Usage:
    python extract_gpu.py [--workers N] [--limit N] [--chunk-size R] \
                          [--mem-warn-mib M] [--max-early-rows R] \
                          [--heartbeat-s S] [--file-progress-mb M]
"""
import os
import sys
import argparse
import csv
import resource
import threading
import time
import warnings
import numpy as np
import pandas as pd
import multiprocessing as mp

# Files polluted with tokens like " [Unknown Error]" make pandas infer an object
# column and emit a DtypeWarning per chunk. We handle it, so silence the noise.
warnings.filterwarnings("ignore", category=pd.errors.DtypeWarning)

sys.path.insert(0, os.path.dirname(__file__))
from utils import GPU_ROOT, OUTPUT_DIR, slope, hist_quantile_linear, gpu_files_by_job

OUTPUT_FILE = os.path.join(OUTPUT_DIR, "gpu_features.csv")

FIELDNAMES = [
    "id_job",
    # ground truth
    "p95_gpu_util",
    "p95_gpu_mem_mib",
    # early-telemetry GPU util
    "gpu_mean_5m",
    "gpu_std_5m",
    "gpu_max_5m",
    "gpu_slope_5m",
    # early-telemetry GPU memory
    "gmem_mean_5m",
    "gmem_std_5m",
    "gmem_max_5m",
    "gmem_slope_5m",
    # early-telemetry power
    "power_mean_5m",
    "power_max_5m",
    # metadata
    "n_gpus",
    "n_nodes",
    "n_rows_total",
    "n_rows_early",
]

# GPU CSVs can be huge (1 GB+). Read only needed columns with compact dtypes.
GPU_USECOLS = [
    "timestamp",
    "gpu_index",
    "utilization_gpu_pct",
    "memory_used_MiB",
    "power_draw_W",
]
# NOTE: we deliberately do NOT force dtype=float64 when reading. Some GPU CSVs
# contain non-numeric tokens (e.g. " [Unknown Error]") that make pandas' C parser
# raise "could not convert string to float" *while iterating chunks*. Instead we
# let the parser infer dtypes and coerce each needed column per chunk with
# _numeric(), which turns such garbage into NaN.

# Histogram bounds. Values are integers in the source data, so 1-unit bins hold
# the exact sample values.
UTIL_MAX = 100
UTIL_BINS = UTIL_MAX + 1                    # utilization_gpu_pct ∈ [0, 100]
MEM_MAX = 131072                            # MiB (128 GiB) — safely above any
MEM_BINS = MEM_MAX + 1                      # single accelerator's VRAM

EARLY_WINDOW_S = 300.0                      # 5 minutes
EARLY_MARGIN_S = 5.0                        # tolerance for cross-node clock skew

# ── Worker globals (populated via Pool initializer under fork) ────────────────
_PEAK_RSS = None
_CHUNK_SIZE = 250_000
_MEM_WARN_MIB = None
_PROG_ROWS = None            # shared cumulative row counter
_PROG_BYTES = None           # shared cumulative byte counter
_FILE_PROGRESS_MB = 500.0    # log per-file progress for files >= this size
_FILE_PROGRESS_S = 10.0      # minimum seconds between per-file progress lines


def _bump(counter, amount):
    """Lock‑protected increment of a shared progress counter."""
    if counter is None:
        return
    with counter.get_lock():
        counter.value += amount


def _numeric(series) -> np.ndarray:
    """Return a float64 numpy array, coercing non‑numeric tokens to NaN.

    Fast path: when pandas already inferred a numeric column (the common case),
    we only reinterpret it. Slow path — used solely for columns polluted by
    tokens such as ``" [Unknown Error]"`` — falls back to
    ``pd.to_numeric(errors="coerce")``, which cannot raise.
    """
    if pd.api.types.is_numeric_dtype(series):
        return series.to_numpy(dtype=np.float64, copy=False)
    return pd.to_numeric(series, errors="coerce").to_numpy(dtype=np.float64)


def _worker_init(peak_rss, chunk_size, mem_warn_mib, prog_rows, prog_bytes,
                 file_progress_mb, file_progress_s):
    global _PEAK_RSS, _CHUNK_SIZE, _MEM_WARN_MIB
    global _PROG_ROWS, _PROG_BYTES, _FILE_PROGRESS_MB, _FILE_PROGRESS_S
    _PEAK_RSS = peak_rss
    _CHUNK_SIZE = chunk_size
    _MEM_WARN_MIB = mem_warn_mib
    _PROG_ROWS = prog_rows
    _PROG_BYTES = prog_bytes
    _FILE_PROGRESS_MB = file_progress_mb
    _FILE_PROGRESS_S = file_progress_s


def _peak_mib() -> float:
    """Return this process's peak resident set size in MiB.

    Prefers Linux ``VmHWM`` from ``/proc/self/status`` because ``ru_maxrss``
    can be polluted by the forking parent in some containers.
    """
    try:
        with open("/proc/self/status") as fh:
            for line in fh:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1]) / 1024.0
    except OSError:
        pass
    try:
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    except Exception:
        return 0.0


def _report_peak():
    """Update the shared peak‑RSS monitor with this worker's peak footprint."""
    if _PEAK_RSS is None:
        return
    try:
        mb = _peak_mib()
        if mb > _PEAK_RSS.value:
            _PEAK_RSS.value = mb
    except Exception:
        pass


def _process_one_impl(item: tuple) -> dict | None:
    """Process every file belonging to one job_id using bounded memory."""
    job_id, fpaths = item

    # Constant‑size accumulators ─────────────────────────────────────────────
    util_hist = np.zeros(UTIL_BINS, dtype=np.int64)
    mem_hist = np.zeros(MEM_BINS, dtype=np.int64)
    gpu_set: set[int] = set()
    node_set: set[str] = set()

    n_total = 0
    t_first = None
    t_min = np.inf

    early_ts: list[np.ndarray] = []
    early_util: list[np.ndarray] = []
    early_mem: list[np.ndarray] = []
    early_pwr: list[np.ndarray] = []
    early_rows = 0
    early_truncated = False

    for fp in fpaths:
        basename = os.path.basename(fp)
        parts = basename.replace(".csv", "").split("-")
        if len(parts) >= 3:
            node_set.add(f"{parts[1]}-{parts[2]}")

        try:
            fsize = os.path.getsize(fp)
        except OSError:
            fsize = 0
        show_file = fsize >= _FILE_PROGRESS_MB * 1_000_000
        file_rows = 0
        next_file_report = time.time() + _FILE_PROGRESS_S
        if show_file:
            print(f"[FILE] job {job_id} | {basename} ({fsize/1e9:.2f} GB) — start",
                  flush=True)

        try:
            reader = pd.read_csv(
                fp, usecols=GPU_USECOLS, chunksize=_CHUNK_SIZE,
            )
        except Exception as exc:
            print(f"[WARN] Cannot read {fp}: {exc}", file=sys.stderr)
            continue

        try:
            for chunk in reader:
                nchunk = len(chunk)
                n_total += nchunk
                file_rows += nchunk
                _bump(_PROG_ROWS, nchunk)

                # gpu_index (cheap cardinality tracking)
                gidx = _numeric(chunk["gpu_index"])
                gidx = gidx[np.isfinite(gidx)]
                if gidx.size:
                    gpu_set.update(np.unique(gidx.astype(np.int64)).tolist())

                ts = _numeric(chunk["timestamp"])
                finite_ts = ts[np.isfinite(ts)]
                if finite_ts.size:
                    if t_first is None:
                        t_first = float(finite_ts[0])
                    m = float(finite_ts.min())
                    if m < t_min:
                        t_min = m

                # ── Ground‑truth histograms (all rows) ───────────────────────
                u = _numeric(chunk["utilization_gpu_pct"])
                u_valid = u[np.isfinite(u)]
                if u_valid.size:
                    ui = np.clip(np.rint(u_valid), 0, UTIL_MAX).astype(np.int64)
                    util_hist += np.bincount(ui, minlength=UTIL_BINS)

                mm = _numeric(chunk["memory_used_MiB"])
                m_valid = mm[np.isfinite(mm)]
                if m_valid.size:
                    mi = np.clip(np.rint(m_valid), 0, MEM_MAX).astype(np.int64)
                    mem_hist += np.bincount(mi, minlength=MEM_BINS)

                # ── Early‑window buffer (bounded) ────────────────────────────
                if t_first is not None and not early_truncated:
                    threshold = t_first + EARLY_WINDOW_S + EARLY_MARGIN_S
                    sel = np.isfinite(ts) & (ts <= threshold)
                    if sel.any():
                        idx = np.nonzero(sel)[0]
                        room = _MAX_EARLY_ROWS - early_rows
                        if room <= 0:
                            early_truncated = True
                        else:
                            if idx.size > room:
                                idx = idx[:room]
                                early_truncated = True
                            early_ts.append(ts[idx])
                            early_util.append(u[idx])
                            early_mem.append(mm[idx])
                            early_pwr.append(_numeric(chunk["power_draw_W"])[idx])
                            early_rows += idx.size

                if show_file and time.time() >= next_file_report:
                    next_file_report = time.time() + _FILE_PROGRESS_S
                    print(f"[FILE] job {job_id} | {basename} — {file_rows:,} rows read",
                          flush=True)
        except Exception as exc:
            # A malformed chunk must never abort the whole run. Keep whatever
            # rows were already accumulated for this file, warn, and move on.
            print(f"[WARN] Partial read {fp} after {file_rows:,} rows: {exc!r}",
                  file=sys.stderr)

        _bump(_PROG_BYTES, fsize)
        if show_file:
            print(f"[FILE] job {job_id} | {basename} — done ({file_rows:,} rows)",
                  flush=True)
        _report_peak()

    if n_total == 0:
        return None

    # ── Ground‑truth p95 from histograms ─────────────────────────────────────
    p95_gpu = hist_quantile_linear(util_hist, 0.95)
    p95_gmem = hist_quantile_linear(mem_hist, 0.95)

    # ── Early‑telemetry features ─────────────────────────────────────────────
    feats = {k: np.nan for k in FIELDNAMES if k.endswith("_5m")}
    n_early = 0
    if early_ts:
        ts_all = np.concatenate(early_ts)
        util_all = np.concatenate(early_util)
        mem_all = np.concatenate(early_mem)
        pwr_all = np.concatenate(early_pwr)

        # Re‑filter against the *global* start (min timestamp) of the job.
        if np.isfinite(t_min):
            keep = np.isfinite(ts_all) & (ts_all <= t_min + EARLY_WINDOW_S)
            ts_all, util_all, mem_all, pwr_all = (
                ts_all[keep], util_all[keep], mem_all[keep], pwr_all[keep]
            )
        n_early = int(ts_all.size)

        if n_early:
            rel = ts_all - t_min
            feats = {
                "gpu_mean_5m":   float(np.nanmean(util_all)),
                "gpu_std_5m":    float(np.nanstd(util_all)),
                "gpu_max_5m":    float(np.nanmax(util_all)),
                "gpu_slope_5m":  float(slope(rel, util_all)),
                "gmem_mean_5m":  float(np.nanmean(mem_all)),
                "gmem_std_5m":   float(np.nanstd(mem_all)),
                "gmem_max_5m":   float(np.nanmax(mem_all)),
                "gmem_slope_5m": float(slope(rel, mem_all)),
                "power_mean_5m": float(np.nanmean(pwr_all)),
                "power_max_5m":  float(np.nanmax(pwr_all)),
            }
        del ts_all, util_all, mem_all, pwr_all
        early_ts.clear(); early_util.clear(); early_mem.clear(); early_pwr.clear()

    return {
        "id_job":          job_id,
        "p95_gpu_util":    round(p95_gpu, 4)  if np.isfinite(p95_gpu)  else np.nan,
        "p95_gpu_mem_mib": round(p95_gmem, 4) if np.isfinite(p95_gmem) else np.nan,
        "n_gpus":          len(gpu_set) if gpu_set else 1,
        "n_nodes":         len(node_set) if node_set else 1,
        "n_rows_total":    n_total,
        "n_rows_early":    n_early,
        **feats,
    }


def process_one(item: tuple) -> dict | None:
    """Pool entrypoint: isolate per‑job failures so one bad job can't abort the run."""
    try:
        return _process_one_impl(item)
    except Exception as exc:
        print(f"[WARN] job {item[0]} failed ({exc!r}); skipping", file=sys.stderr)
        return None


# Cap on rows buffered across all GPUs of one job (memory failsafe).
# 2 M rows × 4 float32 columns ≈ 32 MB — far below the RAM budget.
_MAX_EARLY_ROWS = 2_000_000


def _fmt_hms(seconds: float) -> str:
    """Format a duration as h:mm:ss."""
    if not np.isfinite(seconds) or seconds < 0:
        return "--:--:--"
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}"


def _heartbeat(stop_event, t0, jobs_ctr, rows_ctr, bytes_ctr,
               total_bytes, total_jobs, interval, peak_rss, mem_warn_mib):
    """Background thread: periodic progress/throughput/ETA line."""
    while not stop_event.wait(interval):
        elapsed = max(time.time() - t0, 1e-9)
        jobs = int(jobs_ctr.value)
        rows = rows_ctr.value
        byt = bytes_ctr.value
        rate = byt / elapsed / 1e6
        mrows = rows / elapsed / 1e3
        eta = (total_bytes - byt) / (byt / elapsed) if byt > 0 else float("inf")
        rss = peak_rss.value if peak_rss is not None else 0.0
        warn = "  [WARN: RSS high]" if rss > mem_warn_mib else ""
        pct = 100.0 * byt / total_bytes if total_bytes else 0.0
        print(
            f"[HB] {_fmt_hms(elapsed)} | jobs {jobs}/{total_jobs} "
            f"| {byt/1e9:.2f}/{total_bytes/1e9:.2f} GB ({pct:.1f}%) "
            f"| {rate:.0f} MB/s | {mrows:.1f} krows/s "
            f"| ETA {_fmt_hms(eta)} | RSS {rss:.0f} MiB{warn}",
            flush=True,
        )


def main():
    global _MAX_EARLY_ROWS

    parser = argparse.ArgumentParser(description="Extract GPU telemetry features (low-RAM).")
    parser.add_argument("--workers", type=int, default=4, help="Worker processes (default 4)")
    parser.add_argument("--limit", type=int, default=None, help="Max jobs to process")
    parser.add_argument("--chunk-size", type=int, default=250_000,
                        help="Rows per read chunk (default 250000; lower to save RAM)")
    parser.add_argument("--mem-warn-mib", type=float, default=700.0,
                        help="Warn when a worker's peak RSS exceeds this many MiB (default 700)")
    parser.add_argument("--max-early-rows", type=int, default=2_000_000,
                        help="Failsafe cap on buffered early-window rows per job")
    parser.add_argument("--heartbeat-s", type=float, default=30.0,
                        help="Seconds between heartbeat progress lines (default 30; 0 = off)")
    parser.add_argument("--file-progress-mb", type=float, default=500.0,
                        help="Log per-file progress for files >= this size in MB (default 500)")
    parser.add_argument("--resume", action="store_true",
                        help="Skip jobs already present in the output CSV and append to it")
    args = parser.parse_args()

    _MAX_EARLY_ROWS = args.max_early_rows

    jobs = gpu_files_by_job(GPU_ROOT)
    items = list(jobs.items())
    if args.limit:
        items = items[: args.limit]

    # ── Optional resume: skip jobs already written by a previous (crashed) run.
    append = False
    if args.resume and os.path.exists(OUTPUT_FILE) and os.path.getsize(OUTPUT_FILE) > 0:
        try:
            prev = pd.read_csv(OUTPUT_FILE, usecols=["id_job"])
            done_ids = set(prev["id_job"].astype(str))
        except Exception as exc:
            print(f"[WARN] --resume could not read existing output ({exc!r}); starting fresh",
                  file=sys.stderr)
            done_ids = set()
        if done_ids:
            before = len(items)
            items = [it for it in items if str(it[0]) not in done_ids]
            append = True
            print(f"[INFO] resume: {before - len(items)} job sudah ada di output, "
                  f"{len(items)} job tersisa", flush=True)

    total = len(items)
    n_files = sum(len(v) for _, v in items)

    # One-time stat pass to learn the total byte volume (for ETA/%).
    total_bytes = 0
    for _, fps in items:
        for f in fps:
            try:
                total_bytes += os.path.getsize(f)
            except OSError:
                pass

    print(f"[INFO] {total} GPU jobs ({n_files} files, {total_bytes/1e9:.2f} GB) "
          f"| workers={args.workers} | chunk_size={args.chunk_size} "
          f"| mem_warn={args.mem_warn_mib} MiB | heartbeat={args.heartbeat_s:g}s",
          flush=True)

    # Shared monitors (fork inherits these into workers).
    try:
        ctx = mp.get_context("fork")
    except (ValueError, AttributeError):
        ctx = mp
    peak_rss = ctx.Value("d", 0.0, lock=False)
    prog_rows = ctx.Value("d", 0.0)
    prog_bytes = ctx.Value("d", 0.0)
    jobs_done = ctx.Value("d", 0.0)

    t0 = time.time()
    stop_hb = threading.Event()
    hb = None
    if args.heartbeat_s and args.heartbeat_s > 0:
        hb = threading.Thread(
            target=_heartbeat,
            args=(stop_hb, t0, jobs_done, prog_rows, prog_bytes,
                  total_bytes, total, args.heartbeat_s, peak_rss, args.mem_warn_mib),
            daemon=True,
        )
        hb.start()

    with open(OUTPUT_FILE, "a" if append else "w", newline="") as fout:
        writer = csv.DictWriter(fout, fieldnames=FIELDNAMES)
        if not append:
            writer.writeheader()

        done = 0
        with ctx.Pool(
            processes=args.workers,
            initializer=_worker_init,
            initargs=(peak_rss, args.chunk_size, args.mem_warn_mib,
                      prog_rows, prog_bytes, args.file_progress_mb, 10.0),
        ) as pool:
            for result in pool.imap_unordered(process_one, items, chunksize=4):
                if result is not None:
                    writer.writerow(result)
                done += 1
                with jobs_done.get_lock():
                    jobs_done.value = done
                if done % 2000 == 0 or done == total:
                    fout.flush()
                    rss = peak_rss.value
                    warn = "  [WARN: peak RSS high]" if rss > args.mem_warn_mib else ""
                    print(f"  {done}/{total} jobs done | peak worker RSS {rss:.0f} MiB{warn}",
                          flush=True)

    stop_hb.set()
    if hb is not None:
        hb.join(timeout=2)

    elapsed = time.time() - t0
    print(f"[OK] GPU features saved → {OUTPUT_FILE}", flush=True)
    print(f"[MEM] Peak worker RSS: {peak_rss.value:.0f} MiB (limit hint: {args.mem_warn_mib} MiB)", flush=True)
    print(f"[TIME] Elapsed: {_fmt_hms(elapsed)}", flush=True)


if __name__ == "__main__":
    main()

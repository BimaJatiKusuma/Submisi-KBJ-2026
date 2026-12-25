#!/usr/bin/env python3
import os
import glob
import json
import re
import math
import csv

RAW_DIR = "results/raw"
DATE_SUFFIX = os.environ.get("DATE_SUFFIX", "01-11-2026")
RAW_CSV = f"results/benchmark_raw_{DATE_SUFFIX}.csv"
AGG_CSV = f"results/benchmark_aggregated_{DATE_SUFFIX}.csv"

def parse_filename(filename):
    basename = os.path.basename(filename)
    pattern = rf"([a-zA-Z0-9]+)_([a-zA-Z0-9]+)_([a-zA-Z0-9]+)_(\d+)(?:vu|req)_rep(\d+)_{re.escape(DATE_SUFFIX)}\.json"
    match = re.match(pattern, basename)
    if match:
        return {
            "protocol": match.group(1),
            "scenario": match.group(2),
            "network": match.group(3),
            "concurrent_requests": int(match.group(4)),
            "vus": int(match.group(4)), # keep vus as alias
            "rep": int(match.group(5)),
        }
    return None

def parse_mem_str(mem_str):
    part = mem_str.split('/')[0].strip()
    match = re.search(r'([\d\.]+)\s*([a-zA-Z]+)', part)
    if not match:
        return None
    val = float(match.group(1))
    unit = match.group(2).lower()
    if 'gib' in unit or 'gb' in unit:
        return val * 1024
    elif 'mib' in unit or 'mb' in unit:
        return val
    elif 'kib' in unit or 'kb' in unit:
        return val / 1024
    elif 'b' in unit:
        return val / (1024 * 1024)
    return val

def parse_cpu_str(cpu_str):
    cleaned = cpu_str.replace('%', '').strip()
    try:
        return float(cleaned)
    except ValueError:
        return None

def extract_resources(proto, scen, net, reqs, rep):
    res_file = os.path.join(RAW_DIR, f"resources_{proto}_{scen}_{net}_{reqs}req_rep{rep}_{DATE_SUFFIX}.csv")
    if not os.path.exists(res_file):
        res_file = os.path.join(RAW_DIR, f"resources_{proto}_{scen}_{net}_{reqs}vu_rep{rep}_{DATE_SUFFIX}.csv")
    if not os.path.exists(res_file):
        return {
            "cpu_mean_pct": 0.0,
            "cpu_peak_pct": 0.0,
            "mem_mean_mib": 0.0,
            "mem_peak_mib": 0.0,
        }

    target_name = f"kbj-{proto}"
    cpu_vals = []
    mem_vals = []
    ansi_escape = re.compile(r'\x1b(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')

    try:
        with open(res_file, 'r', encoding='utf-8', errors='ignore') as f:
            for raw_line in f:
                clean_line = ansi_escape.sub('', raw_line).strip()
                if not clean_line:
                    continue
                row = clean_line.split(',')
                if len(row) < 3:
                    continue
                name = row[0].strip()
                if name == target_name:
                    cpu = parse_cpu_str(row[1])
                    mem = parse_mem_str(row[2])
                    if cpu is not None:
                        cpu_vals.append(cpu)
                    if mem is not None:
                        mem_vals.append(mem)
    except Exception as e:
        print(f"Warning: error reading {res_file}: {e}")

    cpu_mean = sum(cpu_vals) / len(cpu_vals) if cpu_vals else 0.0
    cpu_peak = max(cpu_vals) if cpu_vals else 0.0
    mem_mean = sum(mem_vals) / len(mem_vals) if mem_vals else 0.0
    mem_peak = max(mem_vals) if mem_vals else 0.0

    return {
        "cpu_mean_pct": round(cpu_mean, 2),
        "cpu_peak_pct": round(cpu_peak, 2),
        "mem_mean_mib": round(mem_mean, 2),
        "mem_peak_mib": round(mem_peak, 2),
    }

def extract_metrics(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    metrics = data.get("metrics", {})
    
    dur = metrics.get("http_req_duration") or metrics.get("grpc_req_duration") or {}
    avg_ms = dur.get("avg", 0)
    min_ms = dur.get("min", 0)
    med_ms = dur.get("med", 0)
    p90_ms = dur.get("p(90)", 0)
    p95_ms = dur.get("p(95)", 0)
    max_ms = dur.get("max", 0)
    
    reqs = metrics.get("http_reqs") or metrics.get("iterations") or {}
    req_count = reqs.get("count", 0)
    rps = reqs.get("rate", 0)
    
    data_rcv = metrics.get("data_received", {})
    throughput_mb_s = (data_rcv.get("rate", 0)) / (1024 * 1024)
    
    failed = metrics.get("http_req_failed", {})
    error_rate = failed.get("value", 0) * 100
    
    checks_total = 0
    checks_passed = 0
    root_group = data.get("root_group", {})
    for check_name, check_data in root_group.get("checks", {}).items():
        checks_passed += check_data.get("passes", 0)
        checks_total += (check_data.get("passes", 0) + check_data.get("fails", 0))
    
    if checks_total > 0 and "http_req_failed" not in metrics:
        error_rate = ((checks_total - checks_passed) / checks_total) * 100

    return {
        "req_count": req_count,
        "rps": round(rps, 2),
        "throughput_mb_s": round(throughput_mb_s, 3),
        "latency_avg_ms": round(avg_ms, 3),
        "latency_min_ms": round(min_ms, 3),
        "latency_med_ms": round(med_ms, 3),
        "latency_p90_ms": round(p90_ms, 3),
        "latency_p95_ms": round(p95_ms, 3),
        "latency_max_ms": round(max_ms, 3),
        "error_rate": round(error_rate, 2),
    }

def main():
    files = glob.glob(os.path.join(RAW_DIR, f"*_{DATE_SUFFIX}.json"))
    if not files:
        print(f"No result JSON files found in {RAW_DIR} with suffix {DATE_SUFFIX}")
        return

    records = []
    for f in sorted(files):
        meta = parse_filename(f)
        if not meta:
            continue
        stats = extract_metrics(f)
        res = extract_resources(meta["protocol"], meta["scenario"], meta["network"], meta["concurrent_requests"], meta["rep"])
        records.append({**meta, **stats, **res})

    fieldnames = [
        "protocol", "scenario", "network", "concurrent_requests", "vus", "rep",
        "req_count", "rps", "throughput_mb_s",
        "latency_avg_ms", "latency_min_ms", "latency_med_ms",
        "latency_p90_ms", "latency_p95_ms", "latency_max_ms", "error_rate",
        "cpu_mean_pct", "cpu_peak_pct", "mem_mean_mib", "mem_peak_mib"
    ]
    with open(RAW_CSV, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)
    print(f"Saved {len(records)} raw run records to {RAW_CSV}")

    groups = {}
    for r in records:
        key = (r["protocol"], r["scenario"], r["network"], r["concurrent_requests"])
        if key not in groups:
            groups[key] = []
        groups[key].append(r)

    agg_rows = []
    for (proto, scen, net, reqs), reps in sorted(groups.items()):
        n = len(reps)
        avg_latencies = [x["latency_avg_ms"] for x in reps]
        p95_latencies = [x["latency_p95_ms"] for x in reps]
        rps_list = [x["rps"] for x in reps]
        tp_list = [x["throughput_mb_s"] for x in reps]
        err_list = [x["error_rate"] for x in reps]
        cpu_mean_list = [x["cpu_mean_pct"] for x in reps]
        cpu_peak_list = [x["cpu_peak_pct"] for x in reps]
        mem_mean_list = [x["mem_mean_mib"] for x in reps]
        mem_peak_list = [x["mem_peak_mib"] for x in reps]

        mean_lat = sum(avg_latencies) / n
        if n > 1:
            variance = sum((x - mean_lat) ** 2 for x in avg_latencies) / (n - 1)
            std_lat = math.sqrt(variance)
        else:
            std_lat = 0.0

        cv_pct = (std_lat / mean_lat * 100) if mean_lat > 0 else 0.0

        agg_rows.append({
            "protocol": proto,
            "scenario": scen,
            "network": net,
            "concurrent_requests": reqs,
            "vus": reqs, # alias
            "replications": n,
            "mean_latency_ms": round(mean_lat, 3),
            "std_latency_ms": round(std_lat, 3),
            "cv_latency_pct": round(cv_pct, 2),
            "mean_p95_ms": round(sum(p95_latencies) / n, 3),
            "mean_rps": round(sum(rps_list) / n, 2),
            "mean_throughput_mb_s": round(sum(tp_list) / n, 3),
            "mean_error_rate": round(sum(err_list) / n, 2),
            "mean_cpu_pct": round(sum(cpu_mean_list) / n, 2),
            "peak_cpu_pct": round(max(cpu_peak_list) if cpu_peak_list else 0.0, 2),
            "mean_mem_mib": round(sum(mem_mean_list) / n, 2),
            "peak_mem_mib": round(max(mem_peak_list) if mem_peak_list else 0.0, 2),
        })

    agg_fieldnames = [
        "protocol", "scenario", "network", "concurrent_requests", "vus", "replications",
        "mean_latency_ms", "std_latency_ms", "cv_latency_pct",
        "mean_p95_ms", "mean_rps", "mean_throughput_mb_s", "mean_error_rate",
        "mean_cpu_pct", "peak_cpu_pct", "mean_mem_mib", "peak_mem_mib"
    ]
    with open(AGG_CSV, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=agg_fieldnames)
        writer.writeheader()
        writer.writerows(agg_rows)
    print(f"Saved {len(agg_rows)} aggregated records with StdDev, CV, CPU, and RAM to {AGG_CSV}")

if __name__ == "__main__":
    main()

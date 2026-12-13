#!/usr/bin/env python3
"""
Unified Research Control & Experiment Orchestrator (main.py)
Edge-Cloud Offline-First Telemetry Recovery Study (MQTT v5, HTTP/1.1 REST, gRPC HTTP/2)

Single entry point for:
  1. Inspecting and previewing campaigns defined in experiment_matrix.json
  2. Executing containerized Docker Compose + Toxiproxy experimental campaigns (C0–C4)
  3. Running custom ad-hoc single-scenario experiments
  4. Running 5-way factorial statistical analysis and 300 DPI figure generation (analysis/)

Usage Examples:
  python3 main.py --list                          # List all configured experimental campaigns
  python3 main.py --dry-run                       # Preview all scenarios and runtime estimates
  sudo python3 main.py --campaign smoketest       # Run Campaign 0 end-to-end smoketest (~2 min)
  sudo python3 main.py --campaign all             # Run full 175-run experimental suite
  python3 main.py --analyze                       # Run 5-way statistical analysis (analysis/)
  python3 main.py --plot                          # Regenerate all 300 DPI figures (analysis/)
  sudo python3 main.py --campaign all --analyze --plot
                                                  # Full end-to-end research pipeline in one command
  sudo python3 main.py --custom --protocols MQTT_PROTO,GRPC_PROTO --batch-sizes 500 --phase-durations 10s/20s/20s --trials 1
"""

import argparse
import csv
import json
import math
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(SCRIPT_DIR, "experiment_matrix.json")
ANALYSIS_DIR = os.path.join(SCRIPT_DIR, "analysis")
DEFAULT_RESULTS_DIR = os.path.join(SCRIPT_DIR, "results")
DEFAULT_FIGURES_DIR = os.path.join(SCRIPT_DIR, "figures")

TOXIPROXY_API = "http://localhost:8474"
VOLUME_DATA_DIR = os.getenv("VOLUME_DATA_DIR", "/var/lib/docker/volumes/poc_edge_data/_data")
DB_FILE_HOST = os.path.join(VOLUME_DATA_DIR, "edge_buffer.db")
METRICS_FILE_HOST = os.path.join(VOLUME_DATA_DIR, "daemon_metrics.json")
GEN_META_FILE_HOST = os.path.join(VOLUME_DATA_DIR, "generator_meta.json")
CLK_TCK = os.sysconf(os.sysconf_names["SC_CLK_TCK"]) if hasattr(os, "sysconf") else 100

KEY_METRICS = [
    "recovery_latency_s",
    "recovery_latency_ms",
    "observer_100ms_latency_ms",
    "zero_queue_latency_ms",
    "drain_throughput_rows_per_s",
    "peak_cpu_pct",
    "avg_cpu_drain_pct",
    "avg_cpu_phase3_pct",
    "avg_cpu_all_phases_pct",
    "peak_ram_mb",
    "avg_ram_mb",
    "peak_cgroup_mem_mb",
    "total_payload_mb",
    "total_wire_mb",
    "bytes_per_row_payload",
    "bytes_per_row_wire",
    "total_injected_rows",
    "backlog_at_recovery_start",
    "total_synced_rows",
    "final_pending_rows",
    "total_batches_synced",
    "avg_sql_read_ms",
    "avg_serialize_ms",
    "avg_network_rtt_ms",
    "avg_sql_update_ms",
    "avg_batch_total_ms",
]

PLOT_SCRIPTS = [
    "plot_architecture_fig1.py",
    "plot_batch_ablation.py",
    "plot_factorial_matrix.py",
    "plot_wan_spectrum.py",
    "plot_workload_robustness.py",
]


# ==============================================================================
# 1. DOCKER, TOXIPROXY & SYSTEM HELPERS
# ==============================================================================


def run_cmd(cmd, env=None, check=True, cwd=SCRIPT_DIR):
    merged_env = os.environ.copy()
    if env:
        merged_env.update({k: str(v) for k, v in env.items()})
    res = subprocess.run(
        cmd,
        shell=isinstance(cmd, str),
        env=merged_env,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if check and res.returncode != 0:
        raise RuntimeError(
            f"Command failed ({res.returncode}): {cmd}\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}"
        )
    return res.stdout.strip()


def http_json(method: str, url: str, payload=None, timeout=3.0):
    data = None
    headers = {"Content-Type": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8")
        return json.loads(body) if body else {}


def wait_for_toxiproxy(timeout_s=30.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout_s:
        try:
            req = urllib.request.Request(f"{TOXIPROXY_API}/version", method="GET")
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.3)
    raise RuntimeError("Toxiproxy REST API did not become ready within timeout")


def configure_toxiproxy_proxies(wan_bw_kbps=0, wan_rtt_ms=0):
    """Creates mqtt_proxy (1884 -> mqtt-broker:1883), grpc_proxy (50052 -> cloud-grpc-server:50051), and rest_proxy (8081 -> cloud-grpc-server:8080)."""
    proxies = [
        {
            "name": "mqtt_proxy",
            "listen": "0.0.0.0:1884",
            "upstream": "mqtt-broker:1883",
            "enabled": True,
        },
        {
            "name": "grpc_proxy",
            "listen": "0.0.0.0:50052",
            "upstream": "cloud-grpc-server:50051",
            "enabled": True,
        },
        {
            "name": "rest_proxy",
            "listen": "0.0.0.0:8081",
            "upstream": "cloud-grpc-server:8080",
            "enabled": True,
        },
    ]
    for p in proxies:
        try:
            http_json("DELETE", f"{TOXIPROXY_API}/proxies/{p['name']}")
        except Exception:
            pass
        http_json("POST", f"{TOXIPROXY_API}/proxies", p)
        if wan_bw_kbps > 0:
            http_json(
                "POST",
                f"{TOXIPROXY_API}/proxies/{p['name']}/toxics",
                {
                    "name": "wan_bw_limit",
                    "type": "bandwidth",
                    "stream": "upstream",
                    "toxicity": 1.0,
                    "attributes": {"rate": int(wan_bw_kbps)},
                },
            )
        if wan_rtt_ms > 0:
            http_json(
                "POST",
                f"{TOXIPROXY_API}/proxies/{p['name']}/toxics",
                {
                    "name": "wan_latency",
                    "type": "latency",
                    "stream": "upstream",
                    "toxicity": 1.0,
                    "attributes": {
                        "latency": int(wan_rtt_ms),
                        "jitter": max(1, int(wan_rtt_ms // 5)),
                    },
                },
            )
    print(
        f"[toxiproxy] Configured mqtt_proxy (:1884), grpc_proxy (:50052), and rest_proxy (:8081) | "
        f"WAN_BW={wan_bw_kbps}KB/s | WAN_RTT={wan_rtt_ms}ms",
        flush=True,
    )


def get_proxy_name_for_protocol(protocol: str) -> str:
    p = protocol.strip().upper()
    if "REST" in p or "HTTP" in p:
        return "rest_proxy"
    if "GRPC" in p:
        return "grpc_proxy"
    return "mqtt_proxy"


def set_blackout(protocol: str, blackout: bool):
    proxy_name = get_proxy_name_for_protocol(protocol)
    if blackout:
        # 100% network outage: disable proxy stream first, then attach timeout toxic
        http_json("POST", f"{TOXIPROXY_API}/proxies/{proxy_name}", {"enabled": False})
        try:
            http_json(
                "POST",
                f"{TOXIPROXY_API}/proxies/{proxy_name}/toxics",
                {
                    "name": "blackout_timeout",
                    "type": "timeout",
                    "stream": "upstream",
                    "toxicity": 1.0,
                    "attributes": {"timeout": 0},
                },
            )
        except Exception:
            pass
        print(f"[toxiproxy] >>> BLACKOUT 100% ACTIVATED on {proxy_name} <<<", flush=True)
    else:
        # Remove blackout_timeout toxic BEFORE re-enabling proxy so no reconnect hits a blackholed stream
        try:
            http_json("DELETE", f"{TOXIPROXY_API}/proxies/{proxy_name}/toxics/blackout_timeout")
        except Exception:
            pass
        http_json("POST", f"{TOXIPROXY_API}/proxies/{proxy_name}", {"enabled": True})
        print(f"[toxiproxy] >>> NETWORK RECOVERED on {proxy_name} <<<", flush=True)


def get_container_pid(container_name: str) -> int:
    for _ in range(25):
        out = run_cmd(["docker", "inspect", "-f", "{{.State.Pid}}", container_name], check=False)
        if out.isdigit() and int(out) > 0:
            return int(out)
        time.sleep(0.2)
    raise RuntimeError(f"Could not obtain PID for container {container_name}")


def find_cgroup_dir(pid: int):
    try:
        with open(f"/proc/{pid}/cgroup", "r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split(":")
                if len(parts) == 3 and parts[2]:
                    cand = os.path.join("/sys/fs/cgroup", parts[2].lstrip("/"))
                    if os.path.exists(os.path.join(cand, "cpu.stat")):
                        return cand
    except Exception:
        pass
    return None


class ResourceProfiler:
    """
    Millisecond/100ms container resource profiler reading Linux cgroup v2 & /proc/<pid>
    directly with <0.05ms overhead.
    """

    def __init__(self, container_name: str):
        self.container_name = container_name
        self.pid = get_container_pid(container_name)
        self.cgroup_dir = find_cgroup_dir(self.pid)
        self.last_mono = time.monotonic()
        self.last_cpu_sec = self._read_cpu_seconds()

    def _read_cpu_seconds(self) -> float:
        # Prefer cgroup v2 cpu.stat usage_usec (microsecond precision across all container threads)
        if self.cgroup_dir:
            cpu_stat_path = os.path.join(self.cgroup_dir, "cpu.stat")
            try:
                with open(cpu_stat_path, "r", encoding="utf-8") as f:
                    for line in f:
                        if line.startswith("usage_usec "):
                            return float(line.split()[1]) / 1_000_000.0
            except Exception:
                pass

        # Fallback to /proc/<pid>/stat (utime + stime across thread group)
        try:
            with open(f"/proc/{self.pid}/stat", "r", encoding="utf-8") as f:
                content = f.read()
            rpar = content.rfind(")")
            fields = content[rpar + 2 :].split()
            utime = float(fields[11])
            stime = float(fields[12])
            return (utime + stime) / float(CLK_TCK)
        except Exception:
            return 0.0

    def sample(self):
        now_mono = time.monotonic()
        cur_cpu_sec = self._read_cpu_seconds()
        dt = now_mono - self.last_mono
        dcpu = cur_cpu_sec - self.last_cpu_sec

        if dt <= 0 or dcpu < 0:
            # Handle container restart if PID changed
            try:
                new_pid = get_container_pid(self.container_name)
                if new_pid != self.pid:
                    self.pid = new_pid
                    self.cgroup_dir = find_cgroup_dir(self.pid)
                    cur_cpu_sec = self._read_cpu_seconds()
            except Exception:
                pass
            cpu_pct = 0.0
        else:
            cpu_pct = min(100.0, max(0.0, (dcpu / dt) * 100.0))

        self.last_mono = now_mono
        self.last_cpu_sec = cur_cpu_sec

        # Read Resident Set Size (VmRSS) from /proc/<pid>/status in MB
        ram_rss_mb = 0.0
        try:
            with open(f"/proc/{self.pid}/status", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        kb = float(line.split()[1])
                        ram_rss_mb = kb / 1024.0
                        break
        except Exception:
            pass

        # Also read cgroup memory if available
        cgroup_mem_mb = ram_rss_mb
        if self.cgroup_dir:
            mem_cur_path = os.path.join(self.cgroup_dir, "memory.current")
            try:
                with open(mem_cur_path, "r", encoding="utf-8") as f:
                    cgroup_mem_mb = float(f.read().strip()) / (1024.0 * 1024.0)
            except Exception:
                pass

        return round(cpu_pct, 2), round(ram_rss_mb, 2), round(cgroup_mem_mb, 2)


# ==============================================================================
# 2. SQLITE & TELEMETRY PROBES
# ==============================================================================


def query_buffer_state_fast(db_conn: sqlite3.Connection):
    """
    O(1) non-blocking index probe on SQLite WAL buffer:
    - MAX(id) gives total injected rows in O(1) via primary key rightmost leaf.
    - First PENDING id via idx_telemetry_status(status, id) gives min_pending_id in O(1).
    """
    if db_conn is None:
        return 0, 0, 0
    try:
        cur = db_conn.cursor()
        cur.execute("SELECT IFNULL(MAX(id), 0) FROM telemetry_buffer;")
        max_id = int(cur.fetchone()[0])
        if max_id == 0:
            return 0, 0, 0

        cur.execute(
            "SELECT id FROM telemetry_buffer INDEXED BY idx_telemetry_status "
            "WHERE status = 'PENDING' ORDER BY id ASC LIMIT 1;"
        )
        row = cur.fetchone()
        if row is None:
            return max_id, 0, max_id
        min_pending_id = int(row[0])
        pending_count = max(0, max_id - min_pending_id + 1)
        synced_count = max_id - pending_count
        return max_id, pending_count, synced_count
    except Exception:
        return 0, 0, 0


def query_exact_status_counts(db_path: str):
    if not os.path.exists(db_path):
        return 0, 0
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5.0)
        conn.execute("PRAGMA busy_timeout=5000;")
        cur = conn.cursor()
        cur.execute("SELECT status, COUNT(*) FROM telemetry_buffer GROUP BY status;")
        counts = dict(cur.fetchall())
        conn.close()
        return int(counts.get("PENDING", 0)), int(counts.get("SYNCED", 0))
    except Exception:
        return 0, 0


def read_daemon_metrics():
    if not os.path.exists(METRICS_FILE_HOST):
        return {}
    try:
        with open(METRICS_FILE_HOST, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def read_generator_meta():
    if not os.path.exists(GEN_META_FILE_HOST):
        return {}
    try:
        with open(GEN_META_FILE_HOST, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def parse_phase_durations(phase_durations_str: str, default_p1: int, default_p2: int, default_p3: int):
    if not phase_durations_str or not phase_durations_str.strip():
        return default_p1, default_p2, default_p3
    parts = [
        p.strip().lower().rstrip("s")
        for p in re.split(r"[/,:;-]", phase_durations_str.strip())
        if p.strip()
    ]
    if len(parts) != 3:
        raise ValueError(
            f"Invalid --phase-durations '{phase_durations_str}'. "
            "Expected 3 values like '10s/20s/20s' or '120/180/180'."
        )
    return int(parts[0]), int(parts[1]), int(parts[2])


def parse_phase_total_seconds(phase_str: str) -> int:
    """Calculates total duration in seconds from '120s/180s/180s' format."""
    total = 0
    for p in phase_str.split("/"):
        p = p.strip().lower().rstrip("s")
        if p.isdigit():
            total += int(p)
    return total


def calc_mean_std(values):
    if not values:
        return 0.0, 0.0, 0.0, 0.0, 0.0
    n = len(values)
    mean_val = sum(values) / float(n)
    if n > 1:
        var_val = sum((x - mean_val) ** 2 for x in values) / float(n - 1)
        std_val = math.sqrt(max(0.0, var_val))
    else:
        std_val = 0.0
    min_val = min(values)
    max_val = max(values)
    cv_pct = (std_val / abs(mean_val)) * 100.0 if abs(mean_val) > 1e-12 else 0.0
    return mean_val, std_val, min_val, max_val, cv_pct


def welch_ttest_pvalue(vals_a, vals_b):
    """Computes two-sided Welch's t-test t-statistic and p-value (using scipy if installed)."""
    if len(vals_a) < 2 or len(vals_b) < 2:
        return 0.0, 1.0
    try:
        from scipy import stats

        t_stat, p_val = stats.ttest_ind(vals_a, vals_b, equal_var=False)
        if math.isnan(t_stat) or math.isnan(p_val):
            return 0.0, 1.0
        return round(float(t_stat), 4), round(float(p_val), 6)
    except Exception:
        m1, s1, _, _, _ = calc_mean_std(vals_a)
        m2, s2, _, _, _ = calc_mean_std(vals_b)
        denom = math.sqrt((s1**2) / len(vals_a) + (s2**2) / len(vals_b))
        if denom <= 1e-12:
            return 0.0, 1.0
        return round((m1 - m2) / denom, 4), 1.0


# ==============================================================================
# 3. SINGLE-TRIAL & MULTI-TRIAL EXPERIMENT ENGINE
# ==============================================================================


def run_single_protocol_experiment(
    protocol: str,
    batch_size: int,
    phase1_sec: int,
    phase2_sec: int,
    phase3_sec: int,
    target_fps: int,
    timeseries_dir: str,
    sequence_order: str = "default",
    trial_id: int = 1,
    total_trials: int = 1,
    trial_seed: int = 42,
    wan_bw_kbps: int = 0,
    wan_rtt_ms: int = 0,
):
    protocol = protocol.upper()
    sequence_order = sequence_order.strip().lower()
    total_duration = phase1_sec + phase2_sec + phase3_sec
    max_frames = int(total_duration * target_fps)
    phase_str = f"{phase1_sec}s/{phase2_sec}s/{phase3_sec}s"

    print("\n" + "=" * 96, flush=True)
    print(
        f"STARTING TRIAL {trial_id}/{total_trials}: PROTOCOL={protocol} | SEQ_ORDER={sequence_order} (seed={trial_seed}) | "
        f"BATCH_SIZE={batch_size} | FPS={target_fps} | Phases={phase_str} (Total={total_duration}s, {max_frames} frames)",
        flush=True,
    )
    print("=" * 96, flush=True)

    # 1. Clean teardown of previous containers & named volume
    print("[runner] Resetting Docker Compose environment and SQLite volume...", flush=True)
    run_cmd("docker compose down -v --remove-orphans", check=False)

    env_vars = {
        "PROTOCOL": protocol,
        "BATCH_SIZE": str(batch_size),
        "TARGET_FPS": str(target_fps),
        "MAX_FRAMES": str(max_frames),
        "SEQUENCE_ORDER": sequence_order,
        "RANDOM_SEED": str(trial_seed),
    }

    # 2. Start Cloud & Toxiproxy services first
    print("[runner] Starting mqtt-broker, cloud-grpc-server, and toxiproxy...", flush=True)
    run_cmd("docker compose up -d mqtt-broker cloud-grpc-server toxiproxy", env=env_vars)
    wait_for_toxiproxy()
    configure_toxiproxy_proxies(wan_bw_kbps=wan_bw_kbps, wan_rtt_ms=wan_rtt_ms)

    # 3. Start Edge services (data-generator + edge-daemon)
    print(
        f"[runner] Starting data-generator and edge-daemon (PROTOCOL={protocol}, BATCH_SIZE={batch_size}, "
        f"SEQUENCE_ORDER={sequence_order}, RANDOM_SEED={trial_seed})...",
        flush=True,
    )
    run_cmd("docker compose up -d data-generator edge-daemon", env=env_vars)
    try:
        cpuset_info = run_cmd("docker inspect --format '{{.HostConfig.CpusetCpus}}' poc-edge-daemon", check=False)
        if cpuset_info:
            print(f"[runner] CPU Pinning verified: poc-edge-daemon isolated on CPU core(s): {cpuset_info}", flush=True)
    except Exception:
        pass

    # Wait for SQLite DB file and generator_ready signal (after CSV pre-loading)
    ready_file_host = os.path.join(VOLUME_DATA_DIR, "generator_ready")
    print("[runner] Waiting for data-generator to finish pre-loading MOT20 sequences into memory...", flush=True)
    t_wait = time.monotonic()
    while (not os.path.exists(DB_FILE_HOST) or not os.path.exists(ready_file_host)) and (
        time.monotonic() - t_wait < 45.0
    ):
        time.sleep(0.05)

    gen_meta = read_generator_meta()
    active_schedule_list = gen_meta.get("active_sequence_schedule", [])
    active_schedule_str = "->".join(active_schedule_list) if active_schedule_list else sequence_order
    print(
        f"[runner] data-generator ready in {time.monotonic() - t_wait:.2f}s! "
        f"Active schedule: {active_schedule_str}",
        flush=True,
    )

    db_conn = sqlite3.connect(DB_FILE_HOST, timeout=10.0)
    db_conn.execute("PRAGMA query_only=ON;")
    db_conn.execute("PRAGMA busy_timeout=5000;")

    profiler = ResourceProfiler("poc-edge-daemon")

    os.makedirs(timeseries_dir, exist_ok=True)
    ts_trial_filename = os.path.join(
        timeseries_dir, f"timeseries_{protocol}_b{batch_size}_{sequence_order}_t{trial_id}.csv"
    )
    ts_seq_filename = os.path.join(
        timeseries_dir, f"timeseries_{protocol}_b{batch_size}_{sequence_order}.csv"
    )

    ts_rows = []
    exp_start = time.monotonic()
    phase1_end = exp_start + phase1_sec
    phase2_end = phase1_end + phase2_sec
    phase3_end = phase2_end + phase3_sec

    current_phase = "PHASE1_NORMAL"
    blackout_triggered = False
    recovery_triggered = False

    t_recovery_start = None
    t_recovered_steady = None
    t_recovered_zero = None
    backlog_at_recovery_start = 0
    synced_at_recovery_start = 0

    all_cpu_samples = []
    all_ram_samples = []
    phase3_cpu_samples = []
    phase3_ram_samples = []
    phase3_cgroup_mem_samples = []
    drain_cpu_samples = []
    drain_ram_samples = []

    last_console_log = exp_start
    next_tick = exp_start

    print(f"[runner] >>> ENTERING PHASE 1: NORMAL BASELINE ({phase1_sec}s) <<<", flush=True)

    while True:
        now = time.monotonic()
        elapsed = now - exp_start
        if now >= phase3_end:
            break

        # Phase transitions
        if not blackout_triggered and now >= phase1_end:
            set_blackout(protocol, True)
            blackout_triggered = True
            current_phase = "PHASE2_BLACKOUT"
            print(f"[runner] >>> ENTERING PHASE 2: BLACKOUT / OUTAGE ({phase2_sec}s) <<<", flush=True)

        if not recovery_triggered and now >= phase2_end:
            _, pending_pre, synced_pre = query_buffer_state_fast(db_conn)
            backlog_at_recovery_start = pending_pre
            synced_at_recovery_start = synced_pre
            t_recovery_start = time.monotonic()
            set_blackout(protocol, False)
            recovery_triggered = True
            current_phase = "PHASE3_RECOVERY"
            print(
                f"[runner] >>> ENTERING PHASE 3: RECOVERY ({phase3_sec}s) | "
                f"Backlog to drain = {backlog_at_recovery_start:,} PENDING rows <<<",
                flush=True,
            )

        # Sample container CPU/RAM & SQLite buffer state
        cpu_pct, ram_rss_mb, cgroup_mem_mb = profiler.sample()
        max_id, pending_rows, synced_rows = query_buffer_state_fast(db_conn)
        dm = read_daemon_metrics()
        dm_synced = int(dm.get("total_rows_synced", synced_rows))
        if dm_synced > synced_rows and max_id >= dm_synced:
            synced_rows = dm_synced
            pending_rows = max(0, max_id - synced_rows)

        payload_bytes = int(dm.get("total_payload_bytes", 0))
        wire_bytes = int(dm.get("total_wire_bytes", 0))
        avg_ser_ms = float(dm.get("avg_serialize_ms", 0.0))
        avg_net_ms = float(dm.get("avg_network_rtt_ms", 0.0))
        avg_upd_ms = float(dm.get("avg_sql_update_ms", 0.0))
        avg_batch_ms = float(dm.get("avg_batch_total_ms", 0.0))

        all_cpu_samples.append(cpu_pct)
        all_ram_samples.append(ram_rss_mb)

        if current_phase == "PHASE3_RECOVERY":
            phase3_cpu_samples.append(cpu_pct)
            phase3_ram_samples.append(ram_rss_mb)
            phase3_cgroup_mem_samples.append(cgroup_mem_mb)

            if t_recovered_steady is None:
                drain_cpu_samples.append(cpu_pct)
                drain_ram_samples.append(ram_rss_mb)

            # Check if backlog has been drained to steady-state (<= batch_size) or zero (<= 150 rows = 1 frame)
            if backlog_at_recovery_start > 0 and synced_rows > synced_at_recovery_start:
                if t_recovered_steady is None and pending_rows <= max(batch_size, 250):
                    t_recovered_steady = time.monotonic()
                    lat_s = t_recovered_steady - t_recovery_start
                    print(
                        f"[runner] *** STEADY-STATE RECOVERY ACHIEVED in {lat_s:.3f}s ({lat_s * 1000:.1f} ms) | "
                        f"pending={pending_rows}, synced={synced_rows:,} ***",
                        flush=True,
                    )
                if t_recovered_zero is None and pending_rows <= 150:
                    t_recovered_zero = time.monotonic()
                    lat_z = t_recovered_zero - t_recovery_start
                    print(
                        f"[runner] *** ZERO-QUEUE RECOVERY ACHIEVED in {lat_z:.3f}s ({lat_z * 1000:.1f} ms) | "
                        f"pending={pending_rows}, synced={synced_rows:,} ***",
                        flush=True,
                    )

        ts_rows.append(
            {
                "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
                "trial_id": trial_id,
                "trial_seed": trial_seed,
                "sequence_order": sequence_order,
                "elapsed_s": round(elapsed, 3),
                "phase": current_phase,
                "protocol": protocol,
                "batch_size": batch_size,
                "total_injected_rows": max_id,
                "pending_rows": pending_rows,
                "synced_rows": synced_rows,
                "cpu_pct": cpu_pct,
                "ram_mb": ram_rss_mb,
                "cgroup_mem_mb": cgroup_mem_mb,
                "payload_mb": round(payload_bytes / (1024.0 * 1024.0), 3),
                "wire_mb": round(wire_bytes / (1024.0 * 1024.0), 3),
                "avg_serialize_ms": round(avg_ser_ms, 3),
                "avg_network_rtt_ms": round(avg_net_ms, 3),
                "avg_sql_update_ms": round(avg_upd_ms, 3),
                "avg_batch_total_ms": round(avg_batch_ms, 3),
            }
        )

        if now - last_console_log >= 10.0:
            print(
                f"[{current_phase} | t={elapsed:6.1f}s] Injected={max_id:,} | Pending={pending_rows:,} | "
                f"Synced={synced_rows:,} | CPU={cpu_pct:5.1f}% | RAM={ram_rss_mb:5.1f}MB | "
                f"Payload={payload_bytes / (1024 * 1024):6.2f}MB | BatchAvg={avg_batch_ms:5.2f}ms",
                flush=True,
            )
            last_console_log = now

        # Interval: 100ms during Phase 3 Recovery (and 250ms during Phase 1 & 2)
        step_interval = 0.100 if current_phase == "PHASE3_RECOVERY" else 0.250
        next_tick += step_interval
        sleep_time = next_tick - time.monotonic()
        if sleep_time > 0:
            time.sleep(sleep_time)
        else:
            next_tick = time.monotonic()

    db_conn.close()

    # Final verification from SQLite & daemon_metrics.json
    final_dm = read_daemon_metrics()
    exact_pending, exact_synced = query_exact_status_counts(DB_FILE_HOST)
    total_synced_final = max(exact_synced, int(final_dm.get("total_rows_synced", 0)))
    total_injected_final = exact_pending + exact_synced
    internal_rec_ms = float(final_dm.get("internal_recovery_ms", 0.0))

    # Write timeseries CSV (per-trial and per-sequence-order latest)
    if ts_rows:
        for path_out in (ts_trial_filename, ts_seq_filename):
            with open(path_out, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=list(ts_rows[0].keys()))
                writer.writeheader()
                writer.writerows(ts_rows)
        print(f"[runner] Saved 100ms time-series log to {ts_trial_filename} ({len(ts_rows)} samples)", flush=True)

    # Calculate Recovery Latency
    if t_recovered_steady is not None and t_recovery_start is not None:
        obs_latency_ms = round((t_recovered_steady - t_recovery_start) * 1000.0, 1)
        recovery_latency_ms = round(internal_rec_ms, 2) if internal_rec_ms > 0 else obs_latency_ms
        exact_rec_s = recovery_latency_ms / 1000.0
        recovery_latency_s = round(exact_rec_s, 4)
        recovered_flag = True
    else:
        obs_latency_ms = float(phase3_sec * 1000.0)
        exact_rec_s = float(phase3_sec)
        recovery_latency_s = float(phase3_sec)
        recovery_latency_ms = float(phase3_sec * 1000.0)
        recovered_flag = False

    zero_latency_ms = (
        round((t_recovered_zero - t_recovery_start) * 1000.0, 1)
        if (t_recovered_zero is not None and t_recovery_start is not None)
        else obs_latency_ms
    )

    peak_cpu_p3 = round(max(phase3_cpu_samples) if phase3_cpu_samples else 0.0, 2)
    avg_cpu_p3 = round(sum(phase3_cpu_samples) / len(phase3_cpu_samples), 2) if phase3_cpu_samples else 0.0
    avg_cpu_drain = round(sum(drain_cpu_samples) / len(drain_cpu_samples), 2) if drain_cpu_samples else avg_cpu_p3
    avg_cpu_all = round(sum(all_cpu_samples) / len(all_cpu_samples), 2) if all_cpu_samples else 0.0

    peak_ram_p3 = round(max(phase3_ram_samples) if phase3_ram_samples else 0.0, 2)
    avg_ram_p3 = round(sum(phase3_ram_samples) / len(phase3_ram_samples), 2) if phase3_ram_samples else 0.0

    peak_cgroup_mem_p3 = round(max(phase3_cgroup_mem_samples) if phase3_cgroup_mem_samples else 0.0, 2)

    total_payload_bytes = int(final_dm.get("total_payload_bytes", 0))
    total_wire_bytes = int(final_dm.get("total_wire_bytes", 0))
    total_batches = int(final_dm.get("total_batches_synced", 0))

    # Effective drain throughput during recovery window (rows/sec)
    rows_drained_in_recovery = backlog_at_recovery_start + int(
        (exact_rec_s / float(total_duration)) * total_injected_final
    )
    drain_throughput_rows_per_sec = (
        round(rows_drained_in_recovery / exact_rec_s, 1) if exact_rec_s > 0 else 0.0
    )

    summary = {
        "trial_id": trial_id,
        "trial_seed": trial_seed,
        "sequence_order": sequence_order,
        "active_sequence_schedule": active_schedule_str,
        "protocol": protocol,
        "batch_size": batch_size,
        "target_fps": target_fps,
        "wan_bw_kbps": wan_bw_kbps,
        "wan_rtt_ms": wan_rtt_ms,
        "phase_durations": phase_str,
        "phase1_normal_s": phase1_sec,
        "phase2_blackout_s": phase2_sec,
        "phase3_recovery_s": phase3_sec,
        "total_injected_rows": total_injected_final,
        "backlog_at_recovery_start": backlog_at_recovery_start,
        "total_synced_rows": total_synced_final,
        "final_pending_rows": exact_pending,
        "recovered_within_phase3": recovered_flag,
        "recovery_latency_ms": recovery_latency_ms,
        "recovery_latency_s": recovery_latency_s,
        "observer_100ms_latency_ms": obs_latency_ms,
        "zero_queue_latency_ms": zero_latency_ms,
        "drain_throughput_rows_per_s": drain_throughput_rows_per_sec,
        "peak_cpu_pct": peak_cpu_p3,
        "avg_cpu_drain_pct": avg_cpu_drain,
        "avg_cpu_phase3_pct": avg_cpu_p3,
        "avg_cpu_all_phases_pct": avg_cpu_all,
        "peak_ram_mb": peak_ram_p3,
        "avg_ram_mb": avg_ram_p3,
        "peak_cgroup_mem_mb": peak_cgroup_mem_p3,
        "total_batches_synced": total_batches,
        "total_payload_mb": round(total_payload_bytes / (1024.0 * 1024.0), 3),
        "total_wire_mb": round(total_wire_bytes / (1024.0 * 1024.0), 3),
        "bytes_per_row_payload": round(total_payload_bytes / max(1, total_synced_final), 2),
        "bytes_per_row_wire": round(total_wire_bytes / max(1, total_synced_final), 2),
        "avg_sql_read_ms": round(float(final_dm.get("avg_sql_read_ms", 0.0)), 3),
        "avg_serialize_ms": round(float(final_dm.get("avg_serialize_ms", 0.0)), 3),
        "avg_network_rtt_ms": round(float(final_dm.get("avg_network_rtt_ms", 0.0)), 3),
        "avg_sql_update_ms": round(float(final_dm.get("avg_sql_update_ms", 0.0)), 3),
        "avg_batch_total_ms": round(float(final_dm.get("avg_batch_total_ms", 0.0)), 3),
    }

    print(f"\n[TRIAL {trial_id}/{total_trials} RESULT]", json.dumps(summary, indent=2), flush=True)
    run_cmd("docker compose down -v --remove-orphans", check=False)
    return summary


def aggregate_multi_trial_results(raw_runs, output_csv_path, stats_json_path):
    """
    Groups raw trial runs by (sequence_order, batch_size, protocol, phase_durations),
    calculates Mean & Standard Deviation (SD) across trials for all key metrics,
    writes summary CSV, updates statistical_analysis.json, and returns aggregated rows.
    """
    grouped = defaultdict(list)
    for r in raw_runs:
        key = (
            r["sequence_order"],
            int(r["batch_size"]),
            r["protocol"],
            r["phase_durations"],
        )
        grouped[key].append(r)

    aggregated_rows = []
    multi_trial_stats = {}

    for (seq_order, bs, proto, phase_str), trials_list in grouped.items():
        n_trials = len(trials_list)
        first = trials_list[0]
        schedules = sorted(set(str(t.get("active_sequence_schedule", seq_order)) for t in trials_list))
        seeds = [int(t.get("trial_seed", 42)) for t in trials_list]
        recovered_count = sum(1 for t in trials_list if str(t.get("recovered_within_phase3")).lower() == "true")

        agg_row = {
            "sequence_order": seq_order,
            "active_schedules": " | ".join(schedules),
            "protocol": proto,
            "batch_size": bs,
            "trials": n_trials,
            "seeds": ",".join(str(s) for s in seeds),
            "phase_durations": phase_str,
            "phase1_normal_s": int(first["phase1_normal_s"]),
            "phase2_blackout_s": int(first["phase2_blackout_s"]),
            "phase3_recovery_s": int(first["phase3_recovery_s"]),
            "target_fps": int(first["target_fps"]),
            "wan_bw_kbps": int(first["wan_bw_kbps"]),
            "wan_rtt_ms": int(first["wan_rtt_ms"]),
            "recovery_success_rate_pct": round((recovered_count / float(n_trials)) * 100.0, 1),
        }

        group_key_str = f"{seq_order}_b{bs}"
        if group_key_str not in multi_trial_stats:
            multi_trial_stats[group_key_str] = {
                "sequence_order": seq_order,
                "batch_size": bs,
                "phase_durations": phase_str,
                "trials_per_protocol": n_trials,
                "seeds": seeds,
                "active_schedules": schedules,
                "protocols": {},
            }

        proto_metrics_dict = {}
        for m in KEY_METRICS:
            vals = [float(t[m]) for t in trials_list if m in t and t[m] != ""]
            mean_v, std_v, min_v, max_v, cv_pct = calc_mean_std(vals)
            decimals = 4 if m == "recovery_latency_s" else (3 if "ms" in m or "mb" in m else 2)
            agg_row[f"{m}_mean"] = round(mean_v, decimals)
            agg_row[f"{m}_std"] = round(std_v, decimals)
            proto_metrics_dict[m] = {
                "mean": round(mean_v, decimals),
                "std": round(std_v, decimals),
                "min": round(min_v, decimals),
                "max": round(max_v, decimals),
                "cv_pct": round(cv_pct, 2),
                "values": [round(v, decimals) for v in vals],
            }

        multi_trial_stats[group_key_str]["protocols"][proto] = proto_metrics_dict
        aggregated_rows.append(agg_row)

    order_rank = {"default": 0, "reverse": 1, "random": 2}
    proto_rank = {
        "MQTT": 0,
        "MQTT_JSON": 0,
        "MQTT_PROTO": 1,
        "REST": 2,
        "REST_JSON": 2,
        "REST_PROTO": 3,
        "GRPC": 4,
        "GRPC_PROTO": 4,
    }
    aggregated_rows.sort(
        key=lambda r: (
            order_rank.get(r["sequence_order"], 99),
            int(r["batch_size"]),
            proto_rank.get(r["protocol"], 99),
        )
    )

    if aggregated_rows:
        os.makedirs(os.path.dirname(os.path.abspath(output_csv_path)), exist_ok=True)
        with open(output_csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(aggregated_rows[0].keys()))
            writer.writeheader()
            writer.writerows(aggregated_rows)
        print(f"[runner] Saved aggregated multi-trial summary to {output_csv_path}", flush=True)

    # Head-to-head MQTT vs gRPC comparisons when present
    comparisons = {}
    for group_key_str, gdata in multi_trial_stats.items():
        protos = gdata.get("protocols", {})
        if "MQTT" in protos and "GRPC" in protos:
            m_data = protos["MQTT"]
            g_data = protos["GRPC"]

            m_lat = m_data["recovery_latency_s"]["mean"]
            g_lat = g_data["recovery_latency_s"]["mean"]
            lat_diff_pct = ((m_lat - g_lat) / m_lat * 100.0) if m_lat > 0 else 0.0

            m_tput = m_data["drain_throughput_rows_per_s"]["mean"]
            g_tput = g_data["drain_throughput_rows_per_s"]["mean"]
            tput_gain_pct = ((g_tput - m_tput) / m_tput * 100.0) if m_tput > 0 else 0.0

            m_pay = m_data["total_payload_mb"]["mean"]
            g_pay = g_data["total_payload_mb"]["mean"]
            pay_red_pct = ((m_pay - g_pay) / m_pay * 100.0) if m_pay > 0 else 0.0

            m_wire = m_data["total_wire_mb"]["mean"]
            g_wire = g_data["total_wire_mb"]["mean"]
            wire_red_pct = ((m_wire - g_wire) / m_wire * 100.0) if m_wire > 0 else 0.0

            t_lat, p_lat = welch_ttest_pvalue(
                m_data["recovery_latency_ms"]["values"], g_data["recovery_latency_ms"]["values"]
            )
            t_tput, p_tput = welch_ttest_pvalue(
                m_data["drain_throughput_rows_per_s"]["values"],
                g_data["drain_throughput_rows_per_s"]["values"],
            )
            t_pay, p_pay = welch_ttest_pvalue(
                m_data["total_payload_mb"]["values"], g_data["total_payload_mb"]["values"]
            )

            comparisons[group_key_str] = {
                "sequence_order": gdata["sequence_order"],
                "batch_size": gdata["batch_size"],
                "phase_durations": gdata["phase_durations"],
                "grpc_recovery_latency_reduction_pct": round(lat_diff_pct, 2),
                "grpc_drain_throughput_gain_pct": round(tput_gain_pct, 2),
                "grpc_payload_reduction_pct": round(pay_red_pct, 2),
                "grpc_wire_reduction_pct": round(wire_red_pct, 2),
                "welch_ttest_recovery_latency_t_p": [t_lat, p_lat],
                "welch_ttest_throughput_t_p": [t_tput, p_tput],
                "welch_ttest_payload_t_p": [t_pay, p_pay],
            }

    os.makedirs(os.path.dirname(os.path.abspath(stats_json_path)), exist_ok=True)
    existing_stats = {}
    if os.path.exists(stats_json_path):
        try:
            with open(stats_json_path, "r", encoding="utf-8") as f:
                existing_stats = json.load(f)
        except Exception:
            existing_stats = {}

    existing_stats["multi_trial_metadata"] = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_runs_executed": len(raw_runs),
        "configurations_evaluated": list(multi_trial_stats.keys()),
    }
    existing_stats["multi_trial_summary"] = multi_trial_stats
    existing_stats["protocol_comparisons_by_sequence_order"] = comparisons
    existing_stats["multi_trial_raw_runs"] = raw_runs

    with open(stats_json_path, "w", encoding="utf-8") as f:
        json.dump(existing_stats, f, indent=2)
    print(f"[runner] Saved detailed multi-trial statistical analysis to {stats_json_path}", flush=True)

    return aggregated_rows, comparisons


def print_terminal_summary_table(aggregated_rows):
    if not aggregated_rows:
        return
    print("\n" + "=" * 128, flush=True)
    print(" MULTI-TRIAL ROBUSTNESS & SEQUENCE ORDER SUMMARY (MEAN ± SD)", flush=True)
    print("=" * 128, flush=True)
    header = (
        f"{'Seq Order':<10} | {'Proto':<10} | {'N':<2} | {'Backlog (rows)':<18} | "
        f"{'Recovery Lat (s)':<19} | {'Drain Tput (r/s)':<20} | {'Drain CPU (%)':<15} | "
        f"{'Peak RAM (MB)':<15} | {'Payload (MB)':<15}"
    )
    print(header, flush=True)
    print("-" * 128, flush=True)
    for r in aggregated_rows:
        seq = r["sequence_order"]
        proto = r["protocol"]
        n = r["trials"]
        backlog_str = f"{r['backlog_at_recovery_start_mean']:,.0f} ± {r['backlog_at_recovery_start_std']:,.0f}"
        lat_str = f"{r['recovery_latency_s_mean']:.4f} ± {r['recovery_latency_s_std']:.4f}"
        tput_str = f"{r['drain_throughput_rows_per_s_mean']:,.1f} ± {r['drain_throughput_rows_per_s_std']:,.1f}"
        cpu_str = f"{r['avg_cpu_drain_pct_mean']:.2f} ± {r['avg_cpu_drain_pct_std']:.2f}"
        ram_str = f"{r['peak_ram_mb_mean']:.2f} ± {r['peak_ram_mb_std']:.2f}"
        pay_str = f"{r['total_payload_mb_mean']:.2f} ± {r['total_payload_mb_std']:.2f}"
        print(
            f"{seq:<10} | {proto:<10} | {n:<2} | {backlog_str:<18} | "
            f"{lat_str:<19} | {tput_str:<20} | {cpu_str:<15} | "
            f"{ram_str:<15} | {pay_str:<15}",
            flush=True,
        )
    print("=" * 128 + "\n", flush=True)


def run_scenario(
    protocols,
    batch_sizes,
    sequence_orders,
    trials: int,
    p1_sec: int,
    p2_sec: int,
    p3_sec: int,
    target_fps: int,
    base_seed: int,
    wan_bw_kbps: int,
    wan_rtt_ms: int,
    output_csv: str,
    raw_output_csv: str,
    stats_output_json: str,
    timeseries_dir: str,
    append_raw: bool = True,
):
    for so in sequence_orders:
        if so not in ("default", "reverse", "random"):
            raise ValueError(f"Unsupported sequence order '{so}'. Choose from: default, reverse, random")

    os.makedirs(timeseries_dir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(raw_output_csv)), exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(output_csv)), exist_ok=True)

    all_raw_runs = []
    if append_raw and os.path.exists(raw_output_csv):
        with open(raw_output_csv, "r", encoding="utf-8") as rf:
            all_raw_runs.extend(list(csv.DictReader(rf)))

    for seq_order in sequence_orders:
        for bs in batch_sizes:
            for trial_idx in range(1, trials + 1):
                trial_seed = base_seed + (trial_idx - 1)
                for proto in protocols:
                    summary = run_single_protocol_experiment(
                        protocol=proto,
                        batch_size=bs,
                        phase1_sec=p1_sec,
                        phase2_sec=p2_sec,
                        phase3_sec=p3_sec,
                        target_fps=target_fps,
                        timeseries_dir=timeseries_dir,
                        sequence_order=seq_order,
                        trial_id=trial_idx,
                        total_trials=trials,
                        trial_seed=trial_seed,
                        wan_bw_kbps=wan_bw_kbps,
                        wan_rtt_ms=wan_rtt_ms,
                    )
                    all_raw_runs.append(summary)

                    with open(raw_output_csv, "w", newline="", encoding="utf-8") as f:
                        writer = csv.DictWriter(f, fieldnames=list(all_raw_runs[0].keys()))
                        writer.writeheader()
                        writer.writerows(all_raw_runs)

                    aggregate_multi_trial_results(all_raw_runs, output_csv, stats_output_json)

    agg_rows, _ = aggregate_multi_trial_results(all_raw_runs, output_csv, stats_output_json)
    print_terminal_summary_table(agg_rows)

    print("\n" + "=" * 96, flush=True)
    print(f"SCENARIO COMPLETED! Summary: {output_csv} | Raw: {raw_output_csv}", flush=True)
    print("=" * 96, flush=True)


# ==============================================================================
# 4. CAMPAIGN MATRIX ORCHESTRATOR
# ==============================================================================


def load_matrix():
    if not os.path.exists(CONFIG_FILE):
        print(f"[!] Error: Configuration file not found at {CONFIG_FILE}", file=sys.stderr)
        sys.exit(1)
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def estimate_scenario_runs(scenario):
    num_protos = len(scenario["protocols"])
    num_batches = len(scenario["batch_sizes"])
    num_trials = scenario.get("trials", 1)
    seq_orders = scenario.get("sequence_order", "default").split(",")
    num_seqs = len(seq_orders)

    total_runs = num_protos * num_batches * num_trials * num_seqs
    single_duration_s = parse_phase_total_seconds(scenario["phase_durations"])
    total_duration_m = (total_runs * (single_duration_s + 15)) / 60.0  # +15s container teardown/startup overhead
    return total_runs, total_duration_m


def list_campaigns(matrix):
    print("=" * 104)
    print(" REPRODUCIBLE RESEARCH EXPERIMENT MATRIX FOR EDGE-CLOUD CONTINUUM")
    print("=" * 104)
    print(f"Target Hardware : {matrix['metadata']['target_hardware']}")
    print(
        f"Container Limits: CPU={matrix['metadata']['container_limits']['cpu']} | "
        f"MEM={matrix['metadata']['container_limits']['memory']}"
    )
    print(f"Protocol Matrix : {', '.join(matrix['metadata']['protocols'])}")
    print("-" * 104)
    print(f"{'Campaign ID':<22} | {'Estimated (min)':<15} | {'Scenarios':<9} | {'Description'}")
    print("-" * 104)
    for c_id, c_data in matrix["campaigns"].items():
        n_scenarios = len(c_data["scenarios"])
        est_min = c_data.get("estimated_duration_minutes", 0)
        desc = c_data["name"]
        print(f"{c_id:<22} | {est_min:<15} | {n_scenarios:<9} | {desc}")
    print("=" * 104)


def dry_run(matrix, target_campaign=None, output_dir=DEFAULT_RESULTS_DIR):
    campaigns = matrix["campaigns"]
    if target_campaign and target_campaign != "all":
        if target_campaign not in campaigns:
            print(f"[!] Unknown campaign '{target_campaign}'. Choose from: {list(campaigns.keys())}")
            return
        campaigns = {target_campaign: campaigns[target_campaign]}

    data_dir = os.path.join(output_dir, "data")
    total_suite_runs = 0
    total_suite_minutes = 0.0

    print("\n" + "=" * 104)
    print(" DRY RUN PREVIEW: PLANNED EXECUTION SEQUENCES (main.py)")
    print("=" * 104)
    for c_id, c_data in campaigns.items():
        print(f"\n[+] Campaign: {c_data['name']} (ID: {c_id})")
        print(f"    Description: {c_data['description']}")
        for sc in c_data["scenarios"]:
            runs, dur_m = estimate_scenario_runs(sc)
            total_suite_runs += runs
            total_suite_minutes += dur_m
            protos = ",".join(sc["protocols"])
            batches = ",".join(str(b) for b in sc["batch_sizes"])
            out_csv = os.path.join(data_dir, sc["output_csv"])
            raw_csv = os.path.join(data_dir, f"raw_{sc['output_csv']}")
            print(f"    -> Scenario ID : {sc['scenario_id']}")
            print(
                f"       Total Runs  : {runs} | Est. Time: ~{dur_m:.1f} min | "
                f"Phases: {sc['phase_durations']} | Trials: {sc['trials']}"
            )
            print(
                f"       Parameters  : protocols=[{protos}] | batch_sizes=[{batches}] | "
                f"seq={sc.get('sequence_order', 'default')} | "
                f"WAN={sc.get('wan_bw_kbps', 0)} KB/s, {sc.get('wan_rtt_ms', 0)} ms RTT"
            )
            print(f"       Outputs     : summary={out_csv} | raw={raw_csv}")
    print("\n" + "-" * 104)
    print(f"TOTAL SUITE RUNS        : {total_suite_runs} execution trials")
    print(f"TOTAL ESTIMATED RUNTIME : ~{total_suite_minutes:.1f} minutes (~{total_suite_minutes / 60:.2f} hours)")
    print("Tip: Run `sudo python3 main.py --campaign smoketest` to verify end-to-end execution (~2 min).")
    print("=" * 104 + "\n")


def execute_campaign(matrix, campaign_id: str, output_dir: str = DEFAULT_RESULTS_DIR, seed: int = None, fps: int = 25):
    if campaign_id != "all" and campaign_id not in matrix["campaigns"]:
        print(f"[!] Error: Campaign '{campaign_id}' not found. Use --list to view valid campaigns.", file=sys.stderr)
        sys.exit(1)

    targets = matrix["campaigns"] if campaign_id == "all" else {campaign_id: matrix["campaigns"][campaign_id]}
    base_seed = seed if seed is not None else int(matrix.get("metadata", {}).get("default_seed", 42))

    data_dir = os.path.join(output_dir, "data")
    timeseries_dir = os.path.join(data_dir, "timeseries")
    stats_json = os.path.join(output_dir, "statistical_analysis.json")

    print("\n" + "=" * 96)
    print(f" EXECUTING EXPERIMENTAL CAMPAIGN(S): {list(targets.keys())}")
    print(f" Output Directory: {output_dir}")
    print("=" * 96)

    t_suite_start = time.monotonic()
    completed_scenarios = 0

    for c_id, c_data in targets.items():
        print(f"\n>>> Starting Campaign [{c_id}]: {c_data['name']} <<<", flush=True)
        for sc in c_data["scenarios"]:
            sc_id = sc["scenario_id"]
            p1, p2, p3 = parse_phase_durations(sc["phase_durations"], 120, 180, 180)
            protocols = [p.strip().upper() for p in sc["protocols"]]
            batch_sizes = [int(b) for b in sc["batch_sizes"]]
            seq_orders = [s.strip().lower() for s in sc.get("sequence_order", "default").split(",") if s.strip()]
            out_csv = os.path.join(data_dir, sc["output_csv"])
            raw_csv = os.path.join(data_dir, f"raw_{sc['output_csv']}")

            print(f"\n[*] Launching Scenario: {sc_id}", flush=True)
            t0 = time.monotonic()
            run_scenario(
                protocols=protocols,
                batch_sizes=batch_sizes,
                sequence_orders=seq_orders,
                trials=int(sc.get("trials", 1)),
                p1_sec=p1,
                p2_sec=p2,
                p3_sec=p3,
                target_fps=fps,
                base_seed=base_seed,
                wan_bw_kbps=int(sc.get("wan_bw_kbps", 0)),
                wan_rtt_ms=int(sc.get("wan_rtt_ms", 0)),
                output_csv=out_csv,
                raw_output_csv=raw_csv,
                stats_output_json=stats_json,
                timeseries_dir=timeseries_dir,
                append_raw=True,
            )
            dur = time.monotonic() - t0
            completed_scenarios += 1
            print(f"[+] Scenario {sc_id} completed successfully in {dur / 60:.2f} minutes.", flush=True)

    total_dur = time.monotonic() - t_suite_start
    print("\n" + "=" * 96)
    print(f"ALL {completed_scenarios} SCENARIOS EXECUTED SUCCESSFULLY in {total_dur / 60:.2f} minutes!")
    print("=" * 96 + "\n")


# ==============================================================================
# 5. STATISTICAL ANALYSIS & PLOTTING DISPATCHER (analysis/)
# ==============================================================================


def run_analysis(data_dir: str = None, output_dir: str = DEFAULT_RESULTS_DIR):
    script = os.path.join(ANALYSIS_DIR, "analyze_factorial_matrix.py")
    cmd = [sys.executable, script, "--output-dir", output_dir]
    if data_dir:
        cmd.extend(["--data-dir", data_dir])
    print(f"\n[*] Running statistical analysis: {' '.join(cmd)}", flush=True)
    res = subprocess.run(cmd, cwd=SCRIPT_DIR)
    if res.returncode != 0:
        print(f"[!] Statistical analysis failed with exit code {res.returncode}", file=sys.stderr)
        sys.exit(res.returncode)


def run_plots(data_dir: str = None, figures_dir: str = DEFAULT_FIGURES_DIR):
    print("\n" + "=" * 96)
    print(f" GENERATING 300 DPI PUBLICATION FIGURES -> {figures_dir}")
    print("=" * 96, flush=True)
    for script_name in PLOT_SCRIPTS:
        script = os.path.join(ANALYSIS_DIR, script_name)
        cmd = [sys.executable, script, "--figures-dir", figures_dir]
        if data_dir and script_name != "plot_architecture_fig1.py":
            cmd.extend(["--data-dir", data_dir])
        print(f"\n[*] Running {script_name}...", flush=True)
        res = subprocess.run(cmd, cwd=SCRIPT_DIR)
        if res.returncode != 0:
            print(f"[!] Plot script {script_name} failed with exit code {res.returncode}", file=sys.stderr)
            sys.exit(res.returncode)
    print("\n[+] All plotting scripts completed successfully!", flush=True)


# ==============================================================================
# 6. UNIFIED CLI ENTRY POINT
# ==============================================================================


def build_parser():
    parser = argparse.ArgumentParser(
        description="Unified Control Script for Edge-Cloud Offline-First Telemetry Recovery Research",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # Primary campaign / pipeline actions
    ctrl = parser.add_argument_group("Primary Research Control")
    ctrl.add_argument("--list", action="store_true", help="List all configured campaigns in experiment_matrix.json")
    ctrl.add_argument("--dry-run", action="store_true", help="Preview planned scenarios and runtime estimates")
    ctrl.add_argument(
        "--campaign",
        type=str,
        help="Execute campaign: 'smoketest', 'batch_ablation', 'baseline_lan', 'wan_spectrum', 'workload_robustness', or 'all'",
    )
    ctrl.add_argument(
        "--analyze",
        action="store_true",
        help="Run 5-way factorial statistical analysis (analysis/analyze_factorial_matrix.py)",
    )
    ctrl.add_argument(
        "--plot",
        action="store_true",
        help="Generate all 300 DPI publication figures (analysis/plot_*.py)",
    )

    # Shared I/O paths
    paths = parser.add_argument_group("Directory Overrides")
    paths.add_argument(
        "--data-dir",
        type=str,
        default=None,
        help="Optional input CSV/timeseries directory for --analyze / --plot (auto-detects src/results/data then ../results/data)",
    )
    paths.add_argument(
        "--output-dir",
        type=str,
        default=DEFAULT_RESULTS_DIR,
        help=f"Base output directory for experiment CSVs and statistical JSON (default: {DEFAULT_RESULTS_DIR})",
    )
    paths.add_argument(
        "--figures-dir",
        type=str,
        default=DEFAULT_FIGURES_DIR,
        help=f"Output directory for generated 300 DPI figures (default: {DEFAULT_FIGURES_DIR})",
    )

    # Custom single-scenario options
    custom = parser.add_argument_group("Custom Ad-Hoc Scenario Mode (--custom)")
    custom.add_argument("--custom", action="store_true", help="Run a custom single scenario instead of experiment_matrix.json")
    custom.add_argument(
        "--protocols",
        default="MQTT_JSON,MQTT_PROTO,REST_JSON,REST_PROTO,GRPC_PROTO",
        help="Comma-separated protocols (default: all 5 factorial protocols)",
    )
    custom.add_argument("--batch-sizes", default="500", help="Comma-separated batch sizes (default: 500)")
    custom.add_argument("--trials", type=int, default=3, help="Repeated trials per config (default: 3)")
    custom.add_argument(
        "--sequence-order",
        default="default",
        help="MOT20 sequence order: 'default', 'reverse', 'random', or comma-separated",
    )
    custom.add_argument(
        "--phase-durations",
        default="",
        help="Phase durations as P1/P2/P3 (e.g. '10s/20s/20s' or '120s/180s/180s')",
    )
    custom.add_argument("--phase1", type=int, default=120, help="Phase 1 Normal duration in seconds (default: 120)")
    custom.add_argument("--phase2", type=int, default=180, help="Phase 2 Blackout duration in seconds (default: 180)")
    custom.add_argument("--phase3", type=int, default=180, help="Phase 3 Recovery duration in seconds (default: 180)")
    custom.add_argument("--fps", type=int, default=25, help="Target FPS for MOT20 injection (default: 25)")
    custom.add_argument("--seed", type=int, default=42, help="Base deterministic random seed (default: 42)")
    custom.add_argument("--wan-bw-kbps", type=int, default=0, help="WAN bandwidth cap in KB/s via Toxiproxy (0 = uncapped)")
    custom.add_argument("--wan-rtt-ms", type=int, default=0, help="WAN RTT latency in ms via Toxiproxy (0 = LAN)")
    custom.add_argument("--output", default=None, help="Custom summary CSV path")
    custom.add_argument("--raw-output", default=None, help="Custom raw per-trial CSV path")
    custom.add_argument("--stats-output", default=None, help="Custom incremental statistical JSON path")
    custom.add_argument("--timeseries-dir", default=None, help="Custom directory for 100ms timeseries CSV logs")
    custom.add_argument("--append-raw", action="store_true", help="Append to existing raw CSV and re-aggregate")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    has_action = any([args.list, args.dry_run, args.campaign, args.custom, args.analyze, args.plot])

    if args.list:
        matrix = load_matrix()
        list_campaigns(matrix)
        return

    if args.dry_run or not has_action:
        matrix = load_matrix()
        dry_run(matrix, args.campaign, output_dir=args.output_dir)
        return

    if args.campaign:
        matrix = load_matrix()
        execute_campaign(matrix, args.campaign, output_dir=args.output_dir, seed=args.seed, fps=args.fps)

    if args.custom:
        p1, p2, p3 = parse_phase_durations(args.phase_durations, args.phase1, args.phase2, args.phase3)
        protocols = [p.strip().upper() for p in args.protocols.split(",") if p.strip()]
        batch_sizes = [int(b.strip()) for b in args.batch_sizes.split(",") if b.strip()]
        seq_orders = [s.strip().lower() for s in args.sequence_order.split(",") if s.strip()]

        data_dir = os.path.join(args.output_dir, "data")
        output_csv = args.output or os.path.join(data_dir, "results_custom.csv")
        raw_csv = args.raw_output or os.path.join(data_dir, "raw_results_custom.csv")
        stats_json = args.stats_output or os.path.join(args.output_dir, "statistical_analysis.json")
        ts_dir = args.timeseries_dir or os.path.join(data_dir, "timeseries")

        run_scenario(
            protocols=protocols,
            batch_sizes=batch_sizes,
            sequence_orders=seq_orders,
            trials=args.trials,
            p1_sec=p1,
            p2_sec=p2,
            p3_sec=p3,
            target_fps=args.fps,
            base_seed=args.seed,
            wan_bw_kbps=args.wan_bw_kbps,
            wan_rtt_ms=args.wan_rtt_ms,
            output_csv=output_csv,
            raw_output_csv=raw_csv,
            stats_output_json=stats_json,
            timeseries_dir=ts_dir,
            append_raw=args.append_raw,
        )

    if args.analyze:
        run_analysis(data_dir=args.data_dir, output_dir=args.output_dir)

    if args.plot:
        run_plots(data_dir=args.data_dir, figures_dir=args.figures_dir)


if __name__ == "__main__":
    main()

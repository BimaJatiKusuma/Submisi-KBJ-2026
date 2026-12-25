"""One experiment run (CLAUDE.md section 8): reset, warm-up, inject, observe, drain, snapshot.

Everything lands in results/<run_id>/; manifest.json gets "complete": true only when every phase
and the oracle finished, so matrix.py can skip completed runs.

Usage:
    .venv/bin/python harness/run.py --list
    .venv/bin/python harness/run.py --cell a-rename.dto.json --rep 1
    .venv/bin/python harness/run.py --cell a-rename.dto.json --rep 0 --dur warmup=30 --dur observe=60
"""

from __future__ import annotations

import argparse
import io
import json
import os
import platform
import struct
import subprocess
import sys
import threading
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

import confluent_kafka
import fastavro
import psycopg
import requests
import yaml
from confluent_kafka import Consumer, ConsumerGroupState, KafkaException, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic

import oracle
from common import ROOT, load_config, log, now_ms
from lag import group_lag

CELLS_PATH = ROOT / "scenarios" / "cells.yaml"
# matrix.py sets these: a scratch results folder for its own dry run, and the session of each run.
RESULTS = Path(os.environ.get("KBJ_RESULTS_DIR") or ROOT / "results")
SESSION_ID = os.environ.get("KBJ_SESSION_ID")
os.environ["PATH"] = f"{Path.home() / '.local' / 'bin'}:{os.environ['PATH']}"

PROM_QUERIES = {
    "consumergroup_lag": 'kafka_consumergroup_lag{{consumergroup="{group}",topic="{topic}"}}',
    "consumergroup_current_offset": 'kafka_consumergroup_current_offset{{consumergroup="{group}",topic="{topic}"}}',
    "consumergroup_members": 'kafka_consumergroup_members{{consumergroup="{group}"}}',
    "topic_partition_current_offset": 'kafka_topic_partition_current_offset{{topic="{topic}"}}',
}


class HostSuspended(RuntimeError):
    """The host slept during the run: loadgen (monotonic) and pod/host (wall) clocks diverged."""


class ClockGuard:
    """Compares elapsed wall-clock time with elapsed monotonic time at every phase boundary.
    A drift above the limit means the VM was paused (host sleep/hibernate); the run is invalid."""

    def __init__(self, limit_ms: float, record: list[dict]):
        self.limit_ms, self.record = limit_ms, record
        self.wall0, self.mono0 = now_ms(), time.monotonic()

    def check(self, phase: str) -> None:
        drift = (now_ms() - self.wall0) - (time.monotonic() - self.mono0) * 1000
        self.record.append({"phase": phase, "ts": now_ms(), "drift_ms": round(drift)})
        if abs(drift) > self.limit_ms:
            raise HostSuspended(f"clock drift {drift / 1000:.1f} s at {phase} (host sleep?)")


def clock_precheck(seconds: float, limit_ms: float) -> dict:
    """Measures wall-vs-monotonic drift over a quiet window before the run starts. A VM that is being
    paused periodically by the host (DEBUGLOG 2026-11-09: ~2.7 s every ~33 s) shows up as drift here."""
    wall0, mono0 = now_ms(), time.monotonic()
    while time.monotonic() - mono0 < seconds:
        time.sleep(0.5)
    drift = (now_ms() - wall0) - (time.monotonic() - mono0) * 1000
    return {"seconds": seconds, "drift_ms": round(drift), "ok": abs(drift) <= limit_ms}


def rfc3339(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_json(path: Path, data) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------------------------------------
# Cell catalogue


GRID_FACTORS = ("payload", "serde", "order", "error_policy")  # order of the parts of a cell id


def load_catalogue() -> dict:
    with open(CELLS_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def all_cells(cat: dict) -> list[dict]:
    """The grid cells (every change of a group x every level of the group's factors), then the
    extra cells listed explicitly."""
    cells = []
    for g in cat["grid"]:
        factors = [(k, g[k]) for k in GRID_FACTORS if k in g]
        for change, cdef in cat["changes"].items():
            if cdef["group"] != g["group"]:
                continue
            combos = [{}]
            for k, levels in factors:
                combos = [{**c, k: v} for c in combos for v in levels]
            for c in combos:
                cid = ".".join([change] + [c[k] for k, _ in factors])
                cells.append({"id": cid, "change": change, "group": g["group"], **c})
    return cells + [{**c, "group": cat["changes"][c["change"]]["group"], "extra": True} for c in cat.get("cells", [])]


def change_steps(cdef: dict, cell: dict) -> list[dict]:
    """V1b: roll out the v2 contract on both sides in the cell's deploy order (V4), with
    durations_s.deploy_gap in between. Other groups list their steps explicitly."""
    if "contract" not in cdef:
        return cdef["steps"]
    first, second = ("producer", "consumer") if cell["order"] == "producer-first" else ("consumer", "producer")
    steps = [
        {"action": "image", "deploy": first, "contract": cdef["contract"]},
        {"action": "wait", "duration": "deploy_gap"},
        {"action": "image", "deploy": second, "contract": cdef["contract"]},
    ]
    if cell.get("register") == "ci":  # pre-deploy check gates the producer rollout (DECISIONS 2026-11-22)
        for s in steps:
            if s.get("deploy") == "producer":
                s["schema_check"] = cell["payload"]
    return steps


def load_cell(cell_id: str) -> tuple[dict, dict]:
    cat = load_catalogue()
    for cell in all_cells(cat):
        if cell["id"] == cell_id:
            cdef = cat["changes"][cell["change"]]
            return cat, {**cell, "change_def": {**cdef, "steps": change_steps(cdef, cell)}}
    sys.exit(f"unknown cell: {cell_id}")


def cell_env(cat: dict, cell: dict) -> tuple[dict, dict, str | None]:
    """Baseline env of producer and consumer for this cell, and the SR compatibility (avro only)."""
    penv = dict(cat["baseline"]["producer_env"])
    cenv = dict(cat["baseline"]["consumer_env"])
    serde = "json" if cell["serde"] == "json" else "avro"
    penv["PAYLOAD"] = cenv["PAYLOAD"] = cell["payload"]  # consumer: selects the Avro reader schema
    penv["SERDE"] = cenv["SERDE"] = serde
    if "error_policy" in cell:
        cenv["ERROR_POLICY"] = cell["error_policy"]
    if cell.get("register") == "ci":
        penv["AVRO_REGISTER"] = "ci"
    compat = {"avro-backward": "BACKWARD", "avro-full": "FULL"}.get(cell["serde"])
    return penv, cenv, compat


# ---------------------------------------------------------------------------------------------
# Infrastructure helpers


class Kube:
    def __init__(self, cfg: dict):
        self.base = ["kubectl", "--context", cfg["k8s"]["context"], "-n", cfg["k8s"]["namespace"]]

    def run(self, *args: str, timeout: float = 300, check: bool = True) -> str:
        r = subprocess.run(self.base + list(args), capture_output=True, text=True, timeout=timeout)
        if check and r.returncode != 0:
            raise RuntimeError(f"kubectl {' '.join(args)}: {r.stderr.strip()}")
        return r.stdout

    def json(self, *args: str) -> dict:
        return json.loads(self.run(*args, "-o", "json"))

    def set_env(self, deploy: str, env: dict) -> None:
        self.run("set", "env", f"deploy/{deploy}", *[f"{k}={v}" for k, v in env.items()])

    def rollout(self, deploy: str, timeout_s: int) -> None:
        self.run("rollout", "status", f"deploy/{deploy}", f"--timeout={timeout_s}s", timeout=timeout_s + 10)


def run_sql(dsn: str, rel_path: str) -> None:
    sql = (ROOT / rel_path).read_text(encoding="utf-8")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(sql)


def recreate_topic(admin: AdminClient, topic: str, partitions: int, rf: int, timeout_s: int = 90) -> None:
    if topic in admin.list_topics(timeout=10).topics:
        for f in admin.delete_topics([topic], operation_timeout=30).values():
            f.result()
    deadline = time.monotonic() + timeout_s
    while True:  # deletion is asynchronous; creation fails until the old topic is gone
        try:
            for f in admin.create_topics([NewTopic(topic, partitions, rf)]).values():
                f.result()
            break
        except KafkaException:
            if time.monotonic() > deadline:
                raise
            time.sleep(1)
    while True:  # wait until every partition has a leader
        parts = admin.list_topics(topic, timeout=10).topics[topic].partitions
        if len(parts) == partitions and all(p.leader >= 0 for p in parts.values()):
            return
        if time.monotonic() > deadline:
            raise RuntimeError(f"topic {topic}: partitions without leader")
        time.sleep(0.5)


def delete_group(admin: AdminClient, group: str) -> None:
    try:
        for f in admin.delete_consumer_groups([group], request_timeout=15).values():
            f.result()
    except KafkaException as e:
        if "GROUP_ID_NOT_FOUND" not in str(e):
            raise


def wait_group_stable(admin: AdminClient, group: str, members: int, timeout_s: int) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            d = admin.describe_consumer_groups([group], request_timeout=10)[group].result()
            if d.state == ConsumerGroupState.STABLE and len(d.members) == members:
                return
        except KafkaException:
            pass
        time.sleep(1)
    raise RuntimeError(f"consumer group {group} not stable with {members} members after {timeout_s}s")


def avro_schema_body(payload: str, version: str) -> str:
    """SR request body for scenarios/avro/pegawai-<payload>.<version>.avsc."""
    path = ROOT / "scenarios" / "avro" / f"pegawai-{payload}.{version}.avsc"
    return json.dumps({"schema": json.dumps(json.loads(path.read_text(encoding="utf-8")))})


SR_HEADERS = {"Content-Type": "application/vnd.schemaregistry.v1+json"}


def sr_register(url: str, subject: str, body: str) -> int:
    r = requests.post(f"{url}/subjects/{subject}/versions", data=body, headers=SR_HEADERS, timeout=10)
    r.raise_for_status()
    return r.json()["id"]


def sr_check(url: str, subject: str, body: str) -> dict:
    """Compatibility of a schema with the latest registered version, under the subject's mode."""
    r = requests.post(f"{url}/compatibility/subjects/{subject}/versions/latest?verbose=true",
                      data=body, headers=SR_HEADERS, timeout=10)
    r.raise_for_status()
    return r.json()


def reset_sr(url: str, subject: str, compat: str | None) -> None:
    for suffix in ("", "?permanent=true"):  # soft delete, then hard delete
        r = requests.delete(f"{url}/subjects/{subject}{suffix}", timeout=10)
        if r.status_code not in (200, 404):
            r.raise_for_status()
    if compat:
        requests.put(f"{url}/config/{subject}", json={"compatibility": compat}, timeout=10).raise_for_status()
    else:
        r = requests.delete(f"{url}/config/{subject}", timeout=10)
        if r.status_code not in (200, 404):
            r.raise_for_status()


# ---------------------------------------------------------------------------------------------
# Background samplers


class LagSampler(threading.Thread):
    """Total and per-partition consumer group lag -> lag.jsonl."""

    def __init__(self, cfg: dict, path: Path):
        super().__init__(daemon=True)
        self.cfg, self.path, self.stop = cfg, path, threading.Event()

    def run(self) -> None:
        interval = self.cfg["sampling"]["lag_interval_s"]
        with open(self.path, "a", encoding="utf-8") as out:
            while not self.stop.is_set():
                t = now_ms()
                try:
                    lag = group_lag(self.cfg["endpoints"]["kafka_bootstrap"], self.cfg["kafka"]["consumer_group"],
                                    self.cfg["kafka"]["topic"])
                    out.write(json.dumps({"ts": t, "lag": sum(lag.values()), "per_partition": lag}) + "\n")
                except Exception as e:  # noqa: BLE001 - a missed sample must not stop the run
                    out.write(json.dumps({"ts": t, "error": str(e)[:200]}) + "\n")
                out.flush()
                self.stop.wait(interval)


class PodWatcher(threading.Thread):
    """Samples producer/consumer pods -> pods.jsonl and follows the log of every pod into
    logs/<pod>.log. Following during the run is required: pods replaced by a rolling update take
    their logs with them when they are deleted."""

    def __init__(self, cfg: dict, kube: Kube, out_dir: Path, since_ms: int):
        super().__init__(daemon=True)
        self.cfg, self.kube, self.stop = cfg, kube, threading.Event()
        self.pods_path = out_dir / "pods.jsonl"
        self.log_dir = out_dir / "logs"
        self.log_dir.mkdir(exist_ok=True)
        self.since = rfc3339(since_ms - 1000)
        self.followers: dict[str, subprocess.Popen] = {}

    def sample(self) -> list[dict]:
        items = self.kube.json("get", "pods", "-l", "app in (producer,consumer)")["items"]
        pods = []
        for p in items:
            cs = (p["status"].get("containerStatuses") or [{}])[0]
            pods.append({
                "name": p["metadata"]["name"],
                "app": p["metadata"]["labels"].get("app"),
                "rs": p["metadata"]["labels"].get("pod-template-hash"),
                "image": p["spec"]["containers"][0]["image"],
                "phase": p["status"].get("phase"),
                "ready": bool(cs.get("ready")),
                "started": "running" in cs.get("state", {}) or "terminated" in cs.get("state", {}),
                "deleting": "deletionTimestamp" in p["metadata"],
            })
        return pods

    def follow(self, pods: list[dict]) -> None:
        for p in pods:
            name = p["name"]
            proc = self.followers.get(name)
            if proc is not None and not (proc.poll() not in (None, 0) and self._empty(name)):
                continue
            if not p["started"]:
                continue
            self.followers[name] = subprocess.Popen(
                self.kube.base + ["logs", "-f", name, f"--since-time={self.since}"],
                stdout=open(self.log_dir / f"{name}.log", "ab"), stderr=subprocess.DEVNULL)

    def _empty(self, name: str) -> bool:
        f = self.log_dir / f"{name}.log"
        return not f.exists() or f.stat().st_size == 0

    def run(self) -> None:
        interval = self.cfg["sampling"]["pods_interval_s"]
        with open(self.pods_path, "a", encoding="utf-8") as out:
            while not self.stop.is_set():
                t = now_ms()
                try:
                    pods = self.sample()
                    out.write(json.dumps({"ts": t, "pods": pods}) + "\n")
                    out.flush()
                    self.follow(pods)
                except Exception as e:  # noqa: BLE001
                    out.write(json.dumps({"ts": t, "error": str(e)[:200]}) + "\n")
                self.stop.wait(interval)

    def close(self) -> None:
        self.stop.set()
        self.join(timeout=30)
        time.sleep(3)  # let followers flush the last lines
        for proc in self.followers.values():
            if proc.poll() is None:
                proc.terminate()
        for proc in self.followers.values():
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


# ---------------------------------------------------------------------------------------------
# Snapshot


def dump_table(dsn: str, table: str, path: Path) -> None:
    with psycopg.connect(dsn) as conn, open(path, "wb") as f:
        with conn.cursor().copy(
                f"COPY (SELECT * FROM {table} ORDER BY id) TO STDOUT WITH (FORMAT csv, HEADER, NULL '\\N')") as cp:
            for chunk in cp:
                f.write(chunk)


def decode_value(raw: bytes, sr_url: str, schemas: dict) -> tuple[int | None, object]:
    """Confluent Avro wire format (magic 0 + 4-byte schema id) is decoded with the writer schema
    from Schema Registry; anything else is parsed as JSON. Returns (schema_id, value)."""
    if raw and len(raw) > 5 and raw[0] == 0:
        sid = struct.unpack(">I", raw[1:5])[0]
        if sid not in schemas:
            r = requests.get(f"{sr_url}/schemas/ids/{sid}", timeout=10)
            r.raise_for_status()
            schemas[sid] = fastavro.parse_schema(json.loads(r.json()["schema"]))
        return sid, fastavro.schemaless_reader(io.BytesIO(raw[5:]), schemas[sid])
    return None, json.loads(raw)


def dump_topic(bootstrap: str, sr_url: str, topic: str, path: Path) -> int:
    """Every message from offset 0 to the high watermark, decoded (JSON or Avro)."""
    c = Consumer({"bootstrap.servers": bootstrap, "group.id": "run-snapshot", "enable.auto.commit": False})
    n, schemas = 0, {}
    try:
        parts = c.list_topics(topic, timeout=10).topics[topic].partitions
        end, tps = {}, []
        for p in parts:
            lo, hi = c.get_watermark_offsets(TopicPartition(topic, p), timeout=10)
            end[p] = hi
            if hi > lo:
                tps.append(TopicPartition(topic, p, lo))
        c.assign(tps)
        remaining = {tp.partition for tp in tps}
        with open(path, "w", encoding="utf-8") as out:
            while remaining:
                m = c.poll(10)
                if m is None:
                    break
                if m.error():
                    continue
                raw = m.value()
                rec = {
                    "partition": m.partition(), "offset": m.offset(), "timestamp": m.timestamp()[1],
                    "key": m.key().decode() if m.key() else None,
                    "headers": {k: (v.decode() if v is not None else None) for k, v in (m.headers() or [])},
                    "schema_id": None, "value": None, "decode_error": None,
                }
                try:
                    rec["schema_id"], rec["value"] = decode_value(raw, sr_url, schemas)
                except Exception as e:  # noqa: BLE001 - an undecodable value is recorded, not fatal
                    rec["decode_error"] = f"{type(e).__name__}: {e}"[:200]
                    rec["value_raw"] = raw.decode("utf-8", "replace") if raw else None
                # default=str: fastavro returns uuid.UUID for logicalType uuid.
                out.write(json.dumps(rec, default=str) + "\n")
                n += 1
                if m.offset() + 1 >= end[m.partition()]:
                    remaining.discard(m.partition())
    finally:
        c.close()
    return n


def dump_prometheus(cfg: dict, start_ms: int, end_ms: int, path: Path) -> None:
    out = {}
    for name, q in PROM_QUERIES.items():
        query = q.format(group=cfg["kafka"]["consumer_group"], topic=cfg["kafka"]["topic"])
        try:
            r = requests.get(f"{cfg['endpoints']['prometheus']}/api/v1/query_range", timeout=30, params={
                "query": query, "start": start_ms / 1000, "end": end_ms / 1000,
                "step": cfg["sampling"]["lag_interval_s"]})
            out[name] = {"query": query, "result": r.json()}
        except requests.RequestException as e:
            out[name] = {"query": query, "error": str(e)}
    write_json(path, out)


def sh(*cmd: str) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else f"error: {r.stderr.strip()[:200]}"


def host_info() -> dict:
    mem = {}
    for line in open("/proc/meminfo"):
        k, v = line.split(":", 1)
        if k in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
            mem[k] = v.strip()
    return {
        "cpus": os.cpu_count(), "loadavg": open("/proc/loadavg").read().split()[:3], "mem": mem,
        "containers_running": sh("docker", "ps", "--format", "{{.Names}}").splitlines(),
    }


def versions(kube: Kube) -> dict:
    data = ["kafka-1", "schema-registry", "db-source", "db-sink", "prometheus", "kafka-exporter"]
    return {
        "git_commit": sh("git", "-C", str(ROOT), "rev-parse", "HEAD"),
        "git_dirty": bool(sh("git", "-C", str(ROOT), "status", "--porcelain")),
        "python": platform.python_version(),
        "confluent_kafka": confluent_kafka.version()[0], "librdkafka": confluent_kafka.libversion()[0],
        "kubectl": sh("kubectl", "version", "--client", "-o", "json"),
        "data_images": {c: sh("docker", "inspect", "-f", "{{.Config.Image}}", c) for c in data},
    }


def deploy_images(kube: Kube) -> dict:
    out = {}
    for d in ("producer", "consumer"):
        image = kube.run("get", f"deploy/{d}", "-o", "jsonpath={.spec.template.spec.containers[0].image}")
        out[d] = {"image": image, "id": sh("docker", "image", "inspect", "-f", "{{.Id}}", image)}
    return out


# ---------------------------------------------------------------------------------------------
# Phases


def reset(cfg: dict, kube: Kube, admin: AdminClient, contract: str, penv: dict, cenv: dict,
          compat: str | None) -> int | None:
    """Returns the id of the v1 schema registered by the harness (AVRO_REGISTER=ci), else None."""
    k, d = cfg["kafka"], cfg["durations_s"]
    roll = int(d["reset_max"])
    kube.run("set", "image", "deploy/producer", f"producer=producer:{contract}")
    kube.set_env("producer", penv)  # explicit env overrides the ConfigMap; rolls only on change
    kube.rollout("producer", roll)

    kube.run("scale", "deploy/consumer", "--replicas=0")
    kube.run("wait", "--for=delete", "pod", "-l", "app=consumer", "--timeout=120s", timeout=130, check=False)
    kube.run("set", "image", "deploy/consumer", f"consumer=consumer:{contract}")
    kube.set_env("consumer", cenv)

    recreate_topic(admin, k["topic"], k["partitions"], k["replication_factor"])
    delete_group(admin, k["consumer_group"])
    reset_sr(cfg["endpoints"]["schema_registry"], k["subject"], compat)
    v1_id = None
    if penv.get("AVRO_REGISTER") == "ci":  # the producer will not register: do it as the pipeline would
        v1_id = sr_register(cfg["endpoints"]["schema_registry"], k["subject"],
                            avro_schema_body(penv["PAYLOAD"], contract))
    run_sql(cfg["endpoints"]["db_source"], "scenarios/migrations/baseline_source.sql")
    run_sql(cfg["endpoints"]["db_sink"], "scenarios/migrations/baseline_sink.sql")

    kube.run("scale", "deploy/consumer", f"--replicas={cfg['replicas']['consumer']}")
    kube.rollout("consumer", roll)
    wait_group_stable(admin, k["consumer_group"], cfg["replicas"]["consumer"], roll)
    return v1_id


def inject(cfg: dict, kube: Kube, change: dict, events: list[dict]) -> list[threading.Thread]:
    """Apply the change steps in order. A producer/consumer rollout is awaited in a background
    thread so the observation keeps running; its end time is filled into the event. A "wait"
    step (V1b deploy gap) blocks here while the load generator keeps running."""
    rollers = []
    for step in change["steps"]:
        ev = {"action": step["action"], "t_start": now_ms()}
        events.append(ev)
        deploy = None
        if step["action"] == "sql":
            ev["file"] = step["file"]
            run_sql(cfg["endpoints"][f"db_{step['db']}"], step["file"])
        elif step["action"] in ("producer_env", "consumer_env"):
            deploy = step["action"].split("_")[0]
            ev["env"] = step["env"]
            kube.set_env(deploy, step["env"])
        elif step["action"] == "image":
            deploy = step["deploy"]
            ev.update(deploy=deploy, image=f"{deploy}:{step['contract']}")
            if step.get("schema_check"):
                # Pre-deploy registration: check the new writer schema, register it, or block the rollout.
                url, subject = cfg["endpoints"]["schema_registry"], cfg["kafka"]["subject"]
                body = avro_schema_body(step["schema_check"], step["contract"])
                res = sr_check(url, subject, body)
                ev["schema_check"] = {"compatible": res["is_compatible"], "messages": res.get("messages", [])}
                if not res["is_compatible"]:
                    ev["blocked_pre_deploy"] = True
                    deploy = None  # no rollout to wait for
                    ev["t_end"] = now_ms()
                    continue
                ev["schema_check"]["id"] = sr_register(url, subject, body)
            kube.run("set", "image", f"deploy/{deploy}", f"{deploy}={deploy}:{step['contract']}")
        elif step["action"] == "wait":
            ev["seconds"] = cfg["durations_s"][step["duration"]]
            time.sleep(ev["seconds"])
        else:
            raise ValueError(f"unknown step action: {step['action']}")
        ev["t_end"] = now_ms()

        if deploy:
            def wait_rollout(deploy=deploy, ev=ev):
                try:
                    kube.rollout(deploy, int(cfg["durations_s"]["observe"]))
                    ev["t_rollout_done"] = now_ms()
                except Exception as e:  # noqa: BLE001
                    ev["rollout_error"] = str(e)[:300]

            rollers.append(threading.Thread(target=wait_rollout, daemon=True))
            rollers[-1].start()
    return rollers


def wait_loadgen_start(log_path: Path, proc: subprocess.Popen, timeout_s: float = 30) -> int:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if log_path.exists():
            for line in log_path.read_text(encoding="utf-8").splitlines():
                if '"loadgen_start"' in line:
                    return json.loads(line)["t0_ms"]
        if proc.poll() is not None:
            raise RuntimeError(f"loadgen exited early (rc={proc.returncode}), see {log_path}")
        time.sleep(0.2)
    raise RuntimeError("loadgen did not start")


def drain(cfg: dict, limit_s: float) -> tuple[bool, int]:
    t0 = time.monotonic()
    while True:
        try:
            lag = sum(group_lag(cfg["endpoints"]["kafka_bootstrap"], cfg["kafka"]["consumer_group"],
                                cfg["kafka"]["topic"]).values())
        except Exception:  # noqa: BLE001
            lag = -1
        if lag == 0:
            return True, 0
        if time.monotonic() - t0 >= limit_s:
            return False, lag
        time.sleep(2)


def main() -> None:
    cfg = load_config()
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true", help="print every cell id with its group and exit")
    ap.add_argument("--cell")
    ap.add_argument("--rep", type=int)
    ap.add_argument("--dur", action="append", default=[], metavar="NAME=SECONDS",
                    help="override durations_s.NAME for this run (development / dry runs)")
    args = ap.parse_args()
    if args.list:
        for c in all_cells(load_catalogue()):
            print(c["group"], c["id"])
        return
    if args.cell is None or args.rep is None:
        ap.error("--cell and --rep are required")
    for o in args.dur:
        name, value = o.split("=", 1)
        if name not in cfg["durations_s"]:
            sys.exit(f"unknown duration: {name}")
        cfg["durations_s"][name] = float(value)
    d = cfg["durations_s"]

    cat, cell = load_cell(args.cell)
    penv, cenv, compat = cell_env(cat, cell)
    contract = cat["baseline"]["contract"]
    seed = (cfg["seed"] + zlib.crc32(f"{args.cell}:{args.rep}".encode())) % 2**31

    g = cfg["guards"]
    precheck = clock_precheck(g["precheck_s"], g["precheck_drift_max_ms"]) if g["precheck_s"] > 0 else None
    if precheck:
        log("clock_precheck", **precheck)
        if not precheck["ok"]:
            # Refuse before creating results/<run_id>: nothing to clean up, the run is simply not started.
            sys.exit(f"host clock unstable: drift {precheck['drift_ms']} ms over {precheck['seconds']} s")

    started = now_ms()
    run_id = f"{args.cell}.r{args.rep}.{datetime.now():%Y%m%d-%H%M%S}"
    out = RESULTS / run_id
    out.mkdir(parents=True)
    phases: dict[str, int] = {"t_reset_start": started}
    injection: list[dict] = []
    clock: list[dict] = []
    guard = ClockGuard(cfg["guards"]["clock_drift_max_ms"], clock)
    manifest = {
        "run_id": run_id, "cell": args.cell, "rep": args.rep, "session_id": SESSION_ID, "seed": seed, "cell_def": cell,
        "baseline": cat["baseline"], "env": {"producer": penv, "consumer": cenv}, "compatibility": compat,
        "durations_s": d, "config": cfg, "phases": phases, "injection": injection, "clock_checks": clock,
        "clock_precheck": precheck, "complete": False,
    }
    mpath = out / "manifest.json"
    write_json(mpath, manifest)

    kube = Kube(cfg)
    admin = AdminClient({"bootstrap.servers": cfg["endpoints"]["kafka_bootstrap"]})
    loadgen = watcher = sampler = None
    try:
        manifest["host_start"] = host_info()
        manifest["versions"] = versions(kube)

        log("phase", run_id=run_id, phase="reset")
        manifest["registered_v1_id"] = reset(cfg, kube, admin, contract, penv, cenv, compat)
        phases["t_reset_end"] = now_ms()
        guard.check("reset")
        manifest["reset_s"] = round((phases["t_reset_end"] - started) / 1000, 1)
        manifest["reset_over_limit"] = manifest["reset_s"] > d["reset_max"]
        manifest["images"] = deploy_images(kube)

        watcher = PodWatcher(cfg, kube, out, started)
        watcher.start()
        sampler = LagSampler(cfg, out / "lag.jsonl")
        sampler.start()

        log("phase", run_id=run_id, phase="warmup", seconds=d["warmup"])
        lg_log = out / "loadgen.log"
        loadgen = subprocess.Popen(
            [sys.executable, str(ROOT / "harness" / "loadgen.py"), "--duration", str(d["warmup"] + d["observe"]),
             "--seed", str(seed), "--out", str(out / "loadgen.jsonl")],
            cwd=ROOT / "harness", stdout=subprocess.DEVNULL, stderr=open(lg_log, "w"))
        phases["t_load_start"] = wait_loadgen_start(lg_log, loadgen)
        time.sleep(max(0.0, (phases["t_load_start"] + d["warmup"] * 1000 - now_ms()) / 1000))
        guard.check("warmup")  # abort before injecting: a paused warm-up is not a clean baseline

        log("phase", run_id=run_id, phase="inject", change=cell["change"])
        t_inject_phase = now_ms()
        rollers = inject(cfg, kube, cell["change_def"], injection)
        # t_inject = start of the first step: requests in flight when the ALTER commits already
        # fail before psycopg returns, so the step end would give negative time-to-detect.
        # A baseline cell (change "none") has no steps: the start of the inject phase is used.
        phases["t_inject"] = injection[0]["t_start"] if injection else t_inject_phase
        phases["t_observe_end"] = phases["t_load_start"] + int((d["warmup"] + d["observe"]) * 1000)
        write_json(mpath, manifest)

        log("phase", run_id=run_id, phase="observe", seconds=d["observe"])
        loadgen.wait()
        phases["t_load_end"] = now_ms()
        guard.check("observe")
        manifest["loadgen_rc"] = loadgen.returncode
        for roller in rollers:
            roller.join(timeout=5)

        log("phase", run_id=run_id, phase="drain", max_seconds=d["drain_max"])
        drained, lag_left = drain(cfg, d["drain_max"])
        phases["t_drain_end"] = now_ms()
        guard.check("drain")
        manifest["drain"] = {"drained": drained, "lag_left": lag_left,
                             "seconds": round((phases["t_drain_end"] - phases["t_load_end"]) / 1000, 1)}

        log("phase", run_id=run_id, phase="snapshot")
        sampler.stop.set()
        watcher.close()
        dump_table(cfg["endpoints"]["db_source"], "pegawai", out / "source.csv")
        dump_table(cfg["endpoints"]["db_sink"], "pegawai_replika", out / "sink.csv")
        manifest["topic_messages"] = dump_topic(cfg["endpoints"]["kafka_bootstrap"],
                                                cfg["endpoints"]["schema_registry"], cfg["kafka"]["topic"],
                                                out / "topic.jsonl")
        phases["t_snapshot_end"] = now_ms()
        dump_prometheus(cfg, started, phases["t_snapshot_end"], out / "prometheus.json")
        (out / "k8s.json").write_text(kube.run("get", "deploy,rs,pods", "-o", "json"), encoding="utf-8")
        manifest["host_end"] = host_info()
        guard.check("snapshot")
        write_json(mpath, manifest)

        result = oracle.analyze(out)
        manifest["oracle"] = {"run_class": result["run_class"], "labels": result["labels"]}
        manifest["complete"] = True
        write_json(mpath, manifest)
        oracle.print_summary(result)
    except BaseException as e:
        manifest["error"] = f"{type(e).__name__}: {e}"
        if isinstance(e, HostSuspended):
            manifest["invalid"] = "host_suspend"
        write_json(mpath, manifest)
        log("run_failed", run_id=run_id, error=manifest["error"])
        if loadgen and loadgen.poll() is None:
            loadgen.terminate()
        if sampler:
            sampler.stop.set()
        if watcher:
            watcher.close()
        raise
    log("run_done", run_id=run_id, seconds=round((now_ms() - started) / 1000, 1), out=str(out))


if __name__ == "__main__":
    main()

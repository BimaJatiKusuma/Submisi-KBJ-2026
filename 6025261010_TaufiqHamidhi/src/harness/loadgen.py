"""Open-loop load generator: constant rate POST /api/pegawai, one unique event_id per request.

Requests are fired on a fixed schedule (t0 + i / rate) regardless of how long earlier requests
take, so a slow or failing producer does not lower the offered load. One JSON line per request
is written to --out:

    {"seq", "event_id", "t_sched", "t_sent", "t_done", "status", "latency_ms", "late_ms",
     "error", "body", "req"}

`req` is the request body; the oracle falls back to it for v1 fields whose source column was
dropped (a-drop).

Usage:
    .venv/bin/python harness/loadgen.py --duration 600 --out results/x/loadgen.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import signal
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import requests

from common import load_config, log, now_ms

UNITS = [
    "Direktorat Sumber Daya Manusia",
    "Direktorat Keuangan",
    "Fakultas Teknologi Elektro dan Informatika Cerdas",
    "Fakultas Sains dan Analitika Data",
    "Biro Umum dan Hukum",
    "Pusat Pengembangan Akademik",
]
NAMES = ["Budi", "Siti", "Agus", "Dewi", "Rina", "Andi", "Wulan", "Hadi", "Lestari", "Yusuf"]
SURNAMES = ["Santoso", "Rahmawati", "Wijaya", "Pratama", "Hidayat", "Saputra", "Kusuma", "Nugroho"]


def make_record(rng: random.Random, event_id: str) -> dict:
    """A plausible pegawai row. NIP is always 18 digits (relevant for c-change-type).
    email is not stored in db-source; only producer v2-add-required puts it in the payload. It is
    derived from the NIP so the random stream (and every other field) is unchanged."""
    masuk = date(1995, 1, 1) + timedelta(days=rng.randrange(0, 30 * 365))
    lahir = masuk - timedelta(days=rng.randrange(22 * 365, 35 * 365))
    nip = f"{lahir:%Y%m%d}{masuk:%Y%m}{rng.randrange(1, 3)}{rng.randrange(1, 999):03d}"
    return {
        "event_id": event_id,
        "nip": nip,
        "nama": f"{rng.choice(NAMES)} {rng.choice(SURNAMES)}",
        "unit_kerja": rng.choice(UNITS),
        "gaji_pokok": rng.randrange(2_000_000, 7_000_000, 100),
        "tanggal_masuk": masuk.isoformat(),
        "email": f"{nip}@pegawai.example.id",
    }


def main() -> None:
    cfg = load_config()
    ap = argparse.ArgumentParser()
    ap.add_argument("--duration", type=float, required=True, help="seconds")
    ap.add_argument("--rate", type=float, default=cfg["load"]["rate_per_s"])
    ap.add_argument("--url", default=cfg["endpoints"]["producer_url"])
    ap.add_argument("--seed", type=int, default=cfg["seed"])
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    total = int(round(args.duration * args.rate))
    timeout = cfg["load"]["timeout_s"]
    session = requests.Session()
    adapter = requests.adapters.HTTPAdapter(pool_maxsize=cfg["load"]["max_in_flight"])
    session.mount("http://", adapter)

    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())

    out = open(args.out, "a", encoding="utf-8")
    out_lock = threading.Lock()
    counts = {"sent": 0, "ok": 0, "fail": 0}

    # The schedule and the durations (latency_ms, late_ms) use the monotonic clock. The epoch
    # timestamps use the wall clock, like pod logs, t_inject, message headers and Prometheus: the
    # WSL monotonic clock falls ~0.25 % behind the wall clock (DEBUGLOG 2026-11-09 step 8), so
    # timestamps derived from it drift ~2 s from every other source over one run. A clock step
    # (host sleep) is caught by the run.py clock guard instead.
    t0 = time.monotonic()
    t0_ms = now_ms()

    def fire(seq: int, due: float, record: dict) -> None:
        m_sent, t_sent = time.monotonic(), now_ms()
        status, error, body = None, None, None
        try:
            r = session.post(args.url, json=record, headers={"Accept": "application/json"}, timeout=timeout)
            status, body = r.status_code, r.text[:300]
        except requests.RequestException as e:
            error = f"{type(e).__name__}: {e}"[:300]
        m_done, t_done = time.monotonic(), now_ms()
        late_ms = int((m_sent - due) * 1000)
        line = {
            "seq": seq, "event_id": record["event_id"], "t_sched": t_sent - late_ms, "t_sent": t_sent,
            "t_done": t_done, "status": status, "latency_ms": int((m_done - m_sent) * 1000),
            "late_ms": late_ms, "error": error, "body": body, "req": record,
        }
        with out_lock:
            out.write(json.dumps(line) + "\n")
            counts["ok" if status is not None and 200 <= status < 300 else "fail"] += 1

    log("loadgen_start", rate=args.rate, duration_s=args.duration, total=total, url=args.url, t0_ms=t0_ms)
    with ThreadPoolExecutor(max_workers=cfg["load"]["max_in_flight"]) as pool:
        for seq in range(total):
            due = t0 + seq / args.rate
            delay = due - time.monotonic()
            if delay > 0 and stop.wait(delay):
                break
            if stop.is_set():
                break
            record = make_record(rng, str(uuid.UUID(int=rng.getrandbits(128), version=4)))
            pool.submit(fire, seq, due, record)
            counts["sent"] += 1
    out.close()
    log("loadgen_done", **counts, elapsed_s=round(time.monotonic() - t0, 1))


if __name__ == "__main__":
    main()

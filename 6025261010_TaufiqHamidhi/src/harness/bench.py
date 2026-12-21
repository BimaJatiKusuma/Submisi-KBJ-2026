"""Diagnostic: closed-loop throughput of POST /api/pegawai at several concurrency levels.

Usage: .venv/bin/python harness/bench.py [--path /api/pegawai] [--n 60] [--levels 1,4,12]
"""

from __future__ import annotations

import argparse
import random
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import requests

from common import load_config
from loadgen import make_record


def main() -> None:
    cfg = load_config()
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=cfg["endpoints"]["producer_url"].rsplit("/api/", 1)[0])
    ap.add_argument("--path", default="/api/pegawai")
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--levels", default="1,4,12")
    args = ap.parse_args()
    rng = random.Random(1)
    s = requests.Session()
    s.mount("http://", requests.adapters.HTTPAdapter(pool_maxsize=64))

    def one(_):
        t = time.monotonic()
        if args.path == "/up":
            r = s.get(args.base + "/up", timeout=60)
        else:
            r = s.post(args.base + args.path, json=make_record(rng, str(uuid.uuid4())), timeout=60)
        return r.status_code, (time.monotonic() - t) * 1000

    for c in map(int, args.levels.split(",")):
        t0 = time.monotonic()
        with ThreadPoolExecutor(c) as pool:
            res = list(pool.map(one, range(args.n)))
        el = time.monotonic() - t0
        lat = sorted(x[1] for x in res)
        bad = sum(1 for x in res if not 200 <= x[0] < 300)
        print(f"{args.path} c={c:2d}: {args.n/el:5.1f} req/s  p50={lat[len(lat)//2]:6.0f}ms  "
              f"max={lat[-1]:6.0f}ms  non2xx={bad}")


if __name__ == "__main__":
    main()

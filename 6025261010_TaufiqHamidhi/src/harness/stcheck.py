"""Step 4 check: compare event_id sets and v1 values across S (db-source), T (topic), D (db-sink).

Temporary helper until oracle.py (step 5). JSON serde only.

Usage:
    .venv/bin/python harness/stcheck.py [--loadgen results/x/loadgen.jsonl]
"""

from __future__ import annotations

import argparse
import json
from collections import Counter

import psycopg
from confluent_kafka import Consumer, TopicPartition

from common import load_config

V1_FIELDS = ["id", "nip", "nama", "unit_kerja", "gaji_pokok", "tanggal_masuk"]


def read_db(dsn: str, table: str) -> dict[str, dict]:
    with psycopg.connect(dsn) as conn:
        cur = conn.execute(f"select event_id::text, {', '.join(V1_FIELDS)} from {table}")
        cols = [d.name for d in cur.description]
        rows = {}
        for r in cur:
            row = dict(zip(cols, r))
            row["tanggal_masuk"] = row["tanggal_masuk"].isoformat() if row["tanggal_masuk"] else None
            rows[row.pop("event_id")] = row
        return rows


def read_topic(bootstrap: str, topic: str) -> tuple[dict[str, dict], Counter]:
    """Read every partition from offset 0 to the high watermark at call time."""
    c = Consumer({"bootstrap.servers": bootstrap, "group.id": "stcheck", "enable.auto.commit": False})
    parts = c.list_topics(topic, timeout=10).topics[topic].partitions
    end = {}
    tps = []
    for p in parts:
        lo, hi = c.get_watermark_offsets(TopicPartition(topic, p), timeout=10)
        end[p] = hi
        if hi > lo:
            tps.append(TopicPartition(topic, p, lo))
    c.assign(tps)
    msgs, per_part = {}, Counter()
    done = {tp.partition for tp in tps}
    remaining = set(done)
    while remaining:
        m = c.poll(5)
        if m is None:
            break
        if m.error():
            continue
        body = json.loads(m.value())
        msgs[body["event_id"]] = {k: body.get(k) for k in V1_FIELDS}
        per_part[m.partition()] += 1
        if m.offset() + 1 >= end[m.partition()]:
            remaining.discard(m.partition())
    c.close()
    return msgs, per_part


def main() -> None:
    cfg = load_config()
    ap = argparse.ArgumentParser()
    ap.add_argument("--loadgen")
    args = ap.parse_args()

    S = read_db(cfg["endpoints"]["db_source"], "pegawai")
    D = read_db(cfg["endpoints"]["db_sink"], "pegawai_replika")
    T, per_part = read_topic(cfg["endpoints"]["kafka_bootstrap"], cfg["kafka"]["topic"])

    if args.loadgen:
        statuses = Counter()
        sent = set()
        with open(args.loadgen, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                statuses[r["status"]] += 1
                sent.add(r["event_id"])
        print(f"loadgen: requests={sum(statuses.values())} unique_event_id={len(sent)} status={dict(statuses)}")

    print(f"S rows={len(S)}  T msgs={len(T)} per_partition={dict(sorted(per_part.items()))}  D rows={len(D)}")
    s, t, d = set(S), set(T), set(D)
    print(f"S==T: {s == t}  T==D: {t == d}  S==D: {s == d}  |S&T&D|={len(s & t & d)}")
    print(f"S-T={len(s - t)}  T-S={len(t - s)}  T-D={len(t - d)}  D-T={len(d - t)}")

    mismatch_t = [e for e in s & t if S[e] != T[e]]
    mismatch_d = [e for e in s & d if S[e] != D[e]]
    print(f"value mismatches: S vs T={len(mismatch_t)}  S vs D={len(mismatch_d)}")
    for e in (mismatch_t + mismatch_d)[:3]:
        print("  example", e, "S=", S[e], "T=", T.get(e), "D=", D.get(e))

    ok = s == t == d and not mismatch_t and not mismatch_d
    print("RESULT:", "IDENTICAL" if ok else "DIFFERENT")


if __name__ == "__main__":
    main()

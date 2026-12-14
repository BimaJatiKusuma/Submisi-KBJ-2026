"""Consumer group lag (sum over partitions of high watermark - committed offset).

Avoids kafka-consumer-groups.sh, which starts a JVM per call.
Usage: .venv/bin/python harness/lag.py [--group G] [--topic T] [--per-partition]
"""

from __future__ import annotations

import argparse

from confluent_kafka import Consumer, TopicPartition

from common import load_config


def group_lag(bootstrap: str, group: str, topic: str) -> dict[int, int]:
    c = Consumer({"bootstrap.servers": bootstrap, "group.id": group, "enable.auto.commit": False})
    try:
        parts = sorted(c.list_topics(topic, timeout=10).topics[topic].partitions)
        committed = c.committed([TopicPartition(topic, p) for p in parts], timeout=10)
        lag = {}
        for tp in committed:
            _, hi = c.get_watermark_offsets(TopicPartition(topic, tp.partition), timeout=10)
            off = tp.offset if tp.offset >= 0 else 0
            lag[tp.partition] = max(0, hi - off)
        return lag
    finally:
        c.close()


def main() -> None:
    cfg = load_config()
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", default=cfg["kafka"]["consumer_group"])
    ap.add_argument("--topic", default=cfg["kafka"]["topic"])
    ap.add_argument("--per-partition", action="store_true")
    args = ap.parse_args()
    lag = group_lag(cfg["endpoints"]["kafka_bootstrap"], args.group, args.topic)
    print(lag if args.per_partition else sum(lag.values()))


if __name__ == "__main__":
    main()

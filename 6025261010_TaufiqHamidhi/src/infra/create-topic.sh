#!/usr/bin/env bash
# (Re)create the experiment topic. Used by step 2 and by the harness reset phase.
set -euo pipefail

TOPIC="${TOPIC:-pegawai.events}"
PARTITIONS="${PARTITIONS:-3}"
RF="${RF:-3}"
KT="docker exec kafka-1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka-1:9092"

if $KT --list | grep -qx "$TOPIC"; then
  $KT --delete --topic "$TOPIC"
  # Topic deletion is async; wait until the name is gone before recreating.
  for _ in $(seq 1 60); do
    $KT --list | grep -qx "$TOPIC" || break
    sleep 1
  done
fi

$KT --create --topic "$TOPIC" --partitions "$PARTITIONS" --replication-factor "$RF"
$KT --describe --topic "$TOPIC"

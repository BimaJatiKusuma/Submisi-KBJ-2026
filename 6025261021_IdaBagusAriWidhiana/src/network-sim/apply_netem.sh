#!/usr/bin/env bash

set -e

PROFILE=${1:-status}
CONTAINERS=("kbj-rest" "kbj-graphql" "kbj-grpc")

function reset_netem() {
  for c in "${CONTAINERS[@]}"; do
    docker exec "$c" tc qdisc del dev eth0 root 2>/dev/null || true
  done
  echo "=> [RESET] All tc netem qdisc rules cleared (ideal network / no limit)."
}

function show_status() {
  echo "================ ACTIVE NETWORK CONFIGURATION ================"
  for c in "${CONTAINERS[@]}"; do
    echo -n "[$c eth0]: "
    docker exec "$c" tc qdisc show dev eth0
  done
  echo "=============================================================="
}

case "$PROFILE" in
  baseline|tier1)
    reset_netem
    echo "=> [BASELINE NETWORK] Applied: Delay 0 ms, Bandwidth Unlimited, Packet Loss 0%"
    show_status
    ;;

  medium|tier2)
    reset_netem
    for c in "${CONTAINERS[@]}"; do
      docker exec "$c" tc qdisc add dev eth0 root netem delay 30ms loss 0.5% rate 20mbit
    done
    echo "=> [MEDIUM NETWORK] Applied: Delay 30 ms, Bandwidth 20 Mbps, Packet Loss 0.5%"
    show_status
    ;;

  poor|tier3)
    reset_netem
    for c in "${CONTAINERS[@]}"; do
      docker exec "$c" tc qdisc add dev eth0 root netem delay 50ms loss 2.0% rate 10mbit
    done
    echo "=> [POOR NETWORK] Applied: Delay 50 ms, Bandwidth 10 Mbps, Packet Loss 2.0%"
    show_status
    ;;

  reset)
    reset_netem
    show_status
    ;;

  status)
    show_status
    ;;

  *)
    echo "Usage: $0 {baseline|medium|poor|status|reset}"
    echo "  baseline (tier1) : Delay 0 ms, Bandwidth Unlimited, Loss 0%"
    echo "  medium   (tier2) : Delay 30 ms, Bandwidth 20 Mbps, Loss 0.5%"
    echo "  poor     (tier3) : Delay 50 ms, Bandwidth 10 Mbps, Loss 2.0%"
    echo "  status           : Show active qdisc on container eth0 interfaces"
    echo "  reset            : Remove netem qdisc rules"
    exit 1
    ;;
esac

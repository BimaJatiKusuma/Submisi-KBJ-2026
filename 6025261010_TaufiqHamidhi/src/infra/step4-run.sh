#!/usr/bin/env bash
# Step 4 acceptance run: reset, 10 req/s for DURATION seconds, drain to lag 0, S/T/D check.
set -uo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
DURATION="${DURATION:-600}"
DRAIN_MAX="${DRAIN_MAX:-300}"
OUT="results/step4-baseline-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT"
K="kubectl --context kind-kbj -n kbj"

lag() { .venv/bin/python harness/lag.py 2>/dev/null || echo "?"; }

bash infra/reset.sh || { echo "reset failed" >&2; exit 1; }
sleep 10   # consumers join the group

( while true; do
    docker stats --no-stream --format '{"ts":'"$(date +%s)"',"name":"{{.Name}}","cpu":"{{.CPUPerc}}","mem":"{{.MemUsage}}"}'
    sleep 30
  done ) > "$OUT/docker-stats.jsonl" &
STATS_PID=$!

echo "load: $DURATION s at 10 req/s -> $OUT"
.venv/bin/python harness/loadgen.py --duration "$DURATION" --out "$OUT/loadgen.jsonl"

t0=$(date +%s)
while true; do
  l=$(lag); el=$(( $(date +%s) - t0 ))
  echo "drain: lag=$l after ${el}s"
  [ "$l" = "0" ] && break
  [ "$el" -ge "$DRAIN_MAX" ] && echo "drain limit reached" && break
  sleep 5
done
kill $STATS_PID 2>/dev/null

$K logs -l app=producer --tail=-1 --prefix > "$OUT/producer.log" 2>&1
$K logs -l app=consumer --tail=-1 --prefix > "$OUT/consumer.log" 2>&1

echo "=== S/T/D check ==="
.venv/bin/python harness/stcheck.py --loadgen "$OUT/loadgen.jsonl" | tee "$OUT/stcheck.txt"
echo "=== latency (ms) ==="
.venv/bin/python - "$OUT/loadgen.jsonl" <<'PY'
import json, sys, statistics as st
r = [json.loads(l) for l in open(sys.argv[1])]
lat = sorted(x["latency_ms"] for x in r); late = sorted(x["late_ms"] for x in r)
q = lambda a, p: a[min(len(a) - 1, int(p * len(a)))]
print(f"request latency p50={q(lat,.5)} p95={q(lat,.95)} p99={q(lat,.99)} max={lat[-1]}")
print(f"schedule lateness p50={q(late,.5)} p99={q(late,.99)} max={late[-1]}")
PY
echo "=== log error lines ==="
grep -c '"level":"error"' "$OUT/producer.log" "$OUT/consumer.log"
echo "=== peak memory per container (MiB) ==="
.venv/bin/python - "$OUT/docker-stats.jsonl" <<'PY'
import json, re, sys
peak = {}
for l in open(sys.argv[1]):
    d = json.loads(l); m = re.match(r"([\d.]+)(\w+)", d["mem"])
    v = float(m[1]) * {"KiB": 1/1024, "MiB": 1, "GiB": 1024}.get(m[2], 1)
    peak[d["name"]] = max(peak.get(d["name"], 0), v)
for k, v in sorted(peak.items()): print(f"{k:20s} {v:7.0f}")
print(f"{'TOTAL':20s} {sum(peak.values()):7.0f}")
PY

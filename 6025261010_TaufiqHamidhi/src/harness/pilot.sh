#!/usr/bin/env bash
# Step 8 pilot: 2 incidents x 2 configurations x 3 reps, full durations from config.yaml.
cd ~/kbj-testbed/harness
P=../results/pilot; mkdir -p "$P"
OUT=$P/runs.tsv
printf 'order\tcell\trep\trc\tdir\n' > "$OUT"
# memory sampler: docker stats per container + WSL2 VM meminfo, every 10 s
(
  while true; do
    ts=$(date +%s%3N)
    docker stats --no-stream --format '{{json .}}' | sed "s/^{/{\"ts\":$ts,/" >> "$P/docker-stats.jsonl"
    awk -v ts="$ts" '/MemTotal|MemAvailable|SwapTotal|SwapFree/{gsub(":","",$1);m[$1]=$2}
      END{printf "{\"ts\":%s,\"mem_total_kb\":%s,\"mem_avail_kb\":%s,\"swap_total_kb\":%s,\"swap_free_kb\":%s}\n",ts,m["MemTotal"],m["MemAvailable"],m["SwapTotal"],m["SwapFree"]}' /proc/meminfo >> "$P/vm-mem.jsonl"
    sleep 10
  done
) &
SAMPLER=$!
trap 'kill $SAMPLER 2>/dev/null' EXIT
mapfile -t PLAN < <(../.venv/bin/python - <<'PY'
import random, yaml
seed = yaml.safe_load(open("config.yaml"))["seed"]
cells = ["a-rename.dto.json", "a-rename.dto.avro-backward", "c-rename.dto.json.skip", "c-rename.dto.json.retry"]
runs = [(c, r) for c in cells for r in (1, 2, 3)]
random.Random(seed).shuffle(runs)
for c, r in runs:
    print(c, r)
PY
)
echo "runs: ${#PLAN[@]}  start $(date +%T)"
i=0
for line in "${PLAN[@]}"; do
  i=$((i + 1)); set -- $line; cell=$1; rep=$2
  ../.venv/bin/python run.py --cell "$cell" --rep "$rep" > "$P/run-$i.log" 2>&1
  rc=$?
  R=$(ls -td ../results/"$cell".r"$rep".* | head -1)
  printf '%s\t%s\t%s\t%s\t%s\n' "$i" "$cell" "$rep" "$rc" "$(basename "$R")" >> "$OUT"
  cls=$(../.venv/bin/python -c "import json;o=json.load(open('$R/oracle.json'));d=o['detection'];print(o['run_class'],d.get('first_point'),d.get('ttd_ms'))" 2>/dev/null)
  echo "[$i/${#PLAN[@]}] $(date +%T) $cell r$rep rc=$rc $cls"
done
echo "done $(date +%T)"

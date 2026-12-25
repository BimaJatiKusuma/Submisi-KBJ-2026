#!/usr/bin/env bash

set -e

DATE_SUFFIX=${DATE_SUFFIX:-"07-11-2026"}
COOLDOWN_SLEEP=${COOLDOWN_SLEEP:-"0.5"}
REPLICATIONS=${REPLICATIONS:-10}

export DATE_SUFFIX

NETWORKS=("baseline" "medium" "poor")
PROTOCOLS=("rest" "graphql" "grpc")
SCENARIOS=("flat" "nested")
CONCURRENT_LIST=(100 500 1000)

mkdir -p results/raw

TOTAL_TESTS=$((${#NETWORKS[@]} * ${#PROTOCOLS[@]} * ${#SCENARIOS[@]} * ${#CONCURRENT_LIST[@]} * REPLICATIONS))
CURRENT_TEST=0
START_TIME=$(date +%s)

echo "=========================================================================="
echo "  STARTING BENCHMARK EXECUTION (REST vs GraphQL vs gRPC) - 10X REPLICATIONS"
echo "  Model          : Concurrent Requests (100, 500, 1000 Requests)"
echo "  Date Suffix    : ${DATE_SUFFIX}"
echo "  Replications   : ${REPLICATIONS}x per scenario"
echo "  Total Runs     : ${TOTAL_TESTS} runs"
echo "  Monitoring     : CPU Usage (%) & Memory Usage (MB) via docker stats"
echo "  Resource Limit : 1.0 vCPU & 512 MB per API container"
echo "=========================================================================="

for net in "${NETWORKS[@]}"; do
  echo ""
  echo ">>> [APPLY NETWORK] Setting network profile to: ${net} ..."
  ./network-sim/apply_netem.sh "${net}"
  sleep 2

  for proto in "${PROTOCOLS[@]}"; do
    SCRIPT="benchmarks/scenarios/${proto}.js"
    TARGET_CONTAINER="kbj-${proto}"

    for scen in "${SCENARIOS[@]}"; do
      ALL_DONE=true
      for reqs in "${CONCURRENT_LIST[@]}"; do
        for rep in $(seq 1 $REPLICATIONS); do
          OUT_JSON="results/raw/${proto}_${scen}_${net}_${reqs}req_rep${rep}_${DATE_SUFFIX}.json"
          if [[ ! -s "${OUT_JSON}" ]]; then
            ALL_DONE=false
            break 2
          fi
        done
      done

      if [[ "$ALL_DONE" == "false" ]]; then
        echo -n "[WARM-UP] ${proto} | ${scen} | ${net} | 50 Req ... "
        k6 run --quiet \
          -e PROTOCOL="${proto}" \
          -e SCENARIO="${scen}" \
          -e CONCURRENT_REQUESTS="50" \
          "${SCRIPT}" > /dev/null 2>&1 || true
        echo "Done."
      fi

      for reqs in "${CONCURRENT_LIST[@]}"; do
        for rep in $(seq 1 $REPLICATIONS); do
          CURRENT_TEST=$((CURRENT_TEST + 1))
          OUT_JSON="results/raw/${proto}_${scen}_${net}_${reqs}req_rep${rep}_${DATE_SUFFIX}.json"
          OUT_RES="results/raw/resources_${proto}_${scen}_${net}_${reqs}req_rep${rep}_${DATE_SUFFIX}.csv"

          if [[ -s "${OUT_JSON}" && -s "${OUT_RES}" && $(wc -c <"${OUT_JSON}") -gt 100 ]]; then
            echo "[${CURRENT_TEST}/${TOTAL_TESTS}] ${proto} | ${scen} | ${net} | ${reqs} Req | Rep ${rep}/${REPLICATIONS} ... EXISTS (Skip)"
            continue
          fi

          echo -n "[${CURRENT_TEST}/${TOTAL_TESTS}] ${proto} | ${scen} | ${net} | ${reqs} Req | Rep ${rep}/${REPLICATIONS} ... "

          docker stats --format "{{.Name}},{{.CPUPerc}},{{.MemUsage}},{{.MemPerc}}" "$TARGET_CONTAINER" kbj-postgres > "$OUT_RES" 2>/dev/null &
          MON_PID=$!

          k6 run --quiet \
            --summary-export="${OUT_JSON}" \
            -e PROTOCOL="${proto}" \
            -e SCENARIO="${scen}" \
            -e CONCURRENT_REQUESTS="${reqs}" \
            "${SCRIPT}" > /dev/null 2>&1 || true

          kill -9 $MON_PID 2>/dev/null || true
          wait $MON_PID 2>/dev/null || true

          echo "OK"
          sleep "${COOLDOWN_SLEEP}"
        done
      done
    done
  done
done

echo ""
echo ">>> [RESET NETWORK] Restoring ideal network conditions..."
./network-sim/apply_netem.sh reset

END_TIME=$(date +%s)
ELAPSED=$((END_TIME - START_TIME))
echo ""
echo "=========================================================================="
echo "  BENCHMARK COMPLETED!"
echo "  Total Elapsed : ${ELAPSED} seconds ($((ELAPSED / 60)) minutes)"
echo "=========================================================================="

echo ""
echo ">>> [DATA AGGREGATION] Aggregating JSON & Resource CSV files..."
python3 analysis/parse_results.py

echo ""
echo ">>> [FIGURES & STATS] Generating charts & ANOVA statistical tests..."
python3 analysis/generate_charts.py

echo ""
echo ">>> [JUPYTER NOTEBOOK] Building interactive notebook/notebook.ipynb..."
python3 analysis/build_full_notebook.py

echo ""
echo "Final outputs ready for analysis:"
echo "1. Raw Data: results/benchmark_raw_${DATE_SUFFIX}.csv"
echo "2. Aggregated Data: results/benchmark_aggregated_${DATE_SUFFIX}.csv"
echo "3. Notebook: notebook/notebook.ipynb"
echo "4. Figures: analysis/figures/*_${DATE_SUFFIX}.png"

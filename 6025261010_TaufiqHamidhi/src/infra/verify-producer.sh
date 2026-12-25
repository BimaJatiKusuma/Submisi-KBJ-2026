#!/usr/bin/env bash
# Step 3 acceptance check: one POST -> one row in db-source and one message in the topic.
set -uo pipefail
export PATH="$HOME/.local/bin:$PATH"
CTX="${KUBE_CONTEXT:-kind-kbj}"
TOPIC=pegawai.events
EID=$(cat /proc/sys/kernel/random/uuid)

count_rows() { docker exec db-source psql -U kbj -d sdm -tAc "select count(*) from pegawai"; }
count_msgs() {
  docker exec kafka-1 /opt/kafka/bin/kafka-get-offsets.sh --bootstrap-server kafka-1:9092 --topic "$TOPIC" \
    | awk -F: '{s+=$3} END {print s+0}'
}

rows0=$(count_rows); msgs0=$(count_msgs)
echo "before: rows=$rows0 msgs=$msgs0"

echo "=== POST /api/pegawai (event_id=$EID) ==="
curl -s -w '\nHTTP %{http_code} in %{time_total}s\n' -X POST localhost:30080/api/pegawai \
  -H 'Content-Type: application/json' -H 'Accept: application/json' \
  -d "{\"event_id\":\"$EID\",\"nip\":\"198001012005011001\",\"nama\":\"Budi Santoso\",\"unit_kerja\":\"Direktorat SDM\",\"gaji_pokok\":4500000,\"tanggal_masuk\":\"2005-01-01\"}"

rows1=$(count_rows); msgs1=$(count_msgs)
echo "after:  rows=$rows1 msgs=$msgs1  (delta rows=$((rows1-rows0)) msgs=$((msgs1-msgs0)))"

echo "=== db-source row ==="
docker exec db-source psql -U kbj -d sdm -c "select * from pegawai where event_id='$EID'"

echo "=== topic message ==="
docker exec kafka-1 /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server kafka-1:9092 --topic "$TOPIC" \
  --from-beginning --timeout-ms 8000 \
  --property print.key=true --property print.headers=true --property print.partition=true --property print.offset=true \
  2>/dev/null | grep "$EID"

echo "=== producer log line ==="
kubectl --context "$CTX" -n kbj logs -l app=producer --tail=200 --prefix 2>/dev/null | grep "$EID"

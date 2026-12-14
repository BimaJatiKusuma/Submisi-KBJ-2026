#!/usr/bin/env bash
# Baseline reset: stop consumers, recreate topic, drop consumer group, re-apply both baseline
# schemas, then bring consumers back. Precursor of the reset phase in harness/run.py.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
K="kubectl --context ${KUBE_CONTEXT:-kind-kbj} -n kbj"
GROUP="${GROUP:-pegawai-replika}"

# Undo injected images and env left by run.py (explicit env overrides the ConfigMap).
$K set image deploy/producer producer=producer:v1 >/dev/null
$K set image deploy/consumer consumer=consumer:v1 >/dev/null
$K set env deploy/producer PAYLOAD=dto SERDE=json SOURCE_COLUMN_MAP= AVRO_REGISTER=auto >/dev/null
$K set env deploy/consumer PAYLOAD=dto SERDE=json ERROR_POLICY=skip >/dev/null
$K scale deploy/consumer --replicas=0 >/dev/null
$K wait --for=delete pod -l app=consumer --timeout=120s >/dev/null 2>&1 || true

infra/create-topic.sh >/dev/null
docker exec kafka-1 /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka-1:9092 \
  --delete --group "$GROUP" >/dev/null 2>&1 || true

docker exec -i db-source psql -U kbj -d sdm -q -v ON_ERROR_STOP=1 < scenarios/migrations/baseline_source.sql
docker exec -i db-sink psql -U kbj -d sdm_replika -q -v ON_ERROR_STOP=1 < scenarios/migrations/baseline_sink.sql

$K scale deploy/consumer --replicas=3 >/dev/null
$K rollout status deploy/consumer --timeout=180s >/dev/null
$K rollout status deploy/producer --timeout=180s >/dev/null
echo "reset done: topic recreated, group $GROUP deleted, baseline schemas applied"

#!/usr/bin/env bash
# Step 2 acceptance checks: topic ISR, DNS from a kind pod, Prometheus scraping the exporter,
# external listener from WSL, baseline tables.
set -uo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
CTX="${KUBE_CONTEXT:-kind-kbj}"

echo "=== 1. topic describe (expect Isr with 3 brokers per partition) ==="
docker exec kafka-1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka-1:9092 --describe --topic pegawai.events

echo "=== 2. kind pod resolves and reaches kafka-1 / schema-registry / db-source ==="
# Not `run -i --rm`: the pod finishes before attach and the first lines get lost.
kubectl --context "$CTX" delete pod netcheck --ignore-not-found >/dev/null
kubectl --context "$CTX" run netcheck --restart=Never --image=busybox:1.37 -- sh -c "$(cat infra/netcheck.sh)" >/dev/null
kubectl --context "$CTX" wait pod/netcheck --for=jsonpath='{.status.phase}'=Succeeded --timeout=90s >/dev/null
kubectl --context "$CTX" logs netcheck
kubectl --context "$CTX" delete pod netcheck --ignore-not-found >/dev/null
echo "docker IPs:"; for c in kafka-1 kafka-2 kafka-3 schema-registry db-source db-sink; do
  docker inspect -f "  {{.Name}} {{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}" "$c"; done

echo "=== 3. Prometheus target health and a kafka-exporter metric ==="
curl -s localhost:9090/api/v1/targets | .venv/bin/python -c 'import json,sys; [print(t["labels"]["job"], t["health"], t.get("lastError","")) for t in json.load(sys.stdin)["data"]["activeTargets"]]'
curl -s 'localhost:9090/api/v1/query?query=kafka_topic_partitions%7Btopic%3D%22pegawai.events%22%7D' | .venv/bin/python -c 'import json,sys; r=json.load(sys.stdin)["data"]["result"]; print("kafka_topic_partitions{pegawai.events} =", r[0]["value"][1] if r else "MISSING")'
curl -s 'localhost:9090/api/v1/query?query=kafka_brokers' | .venv/bin/python -c 'import json,sys; r=json.load(sys.stdin)["data"]["result"]; print("kafka_brokers =", r[0]["value"][1] if r else "MISSING")'

echo "=== 4. external listener from WSL (harness path) ==="
.venv/bin/python - <<'PY'
from confluent_kafka.admin import AdminClient
md = AdminClient({"bootstrap.servers": "localhost:19091,localhost:19092,localhost:19093"}).list_topics(timeout=10)
print("brokers:", sorted(f"{b.id}@{b.host}:{b.port}" for b in md.brokers.values()))
t = md.topics["pegawai.events"]
print("pegawai.events partitions:", {p: sorted(v.isrs) for p, v in t.partitions.items()})
PY
curl -s localhost:8081/subjects; echo "  <- SR subjects via localhost:8081"

echo "=== 5. baseline tables ==="
docker exec db-source psql -U kbj -d sdm -c '\d pegawai'
docker exec db-sink psql -U kbj -d sdm_replika -c '\d pegawai_replika'

echo "=== 6. memory ==="
docker stats --no-stream --format 'table {{.Name}}\t{{.MemUsage}}'

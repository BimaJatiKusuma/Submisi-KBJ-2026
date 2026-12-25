#!/usr/bin/env bash
# Start-of-session check for harness/matrix.py: after a host reboot the data stack and the kind node
# have to come back before any run. Brings them up, then verifies brokers, Schema Registry, contract
# images in the kind node and Ready deployments. Exit 0 = ready.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
CTX="${KUBE_CONTEXT:-kind-kbj}"
CLUSTER="${KIND_CLUSTER:-kbj}"
K="kubectl --context $CTX -n kbj"
fail() { echo "preflight FAILED: $*" >&2; exit 1; }

docker info >/dev/null 2>&1 || fail "docker not reachable (Docker Desktop running?)"

# Guest NTP fights Hyper-V time sync whenever the Windows clock is off NTP, and the wall clock then
# jumps by seconds (DEBUGLOG 2026-11-11). The guest clock must follow the host only.
! systemctl is-active --quiet systemd-timesyncd ||
  fail "systemd-timesyncd active (run: sudo systemctl disable --now systemd-timesyncd)"

kind get clusters 2>/dev/null | grep -qx "$CLUSTER" || fail "kind cluster $CLUSTER missing"
NODE="$CLUSTER-control-plane"
[ "$(docker inspect -f '{{.State.Running}}' "$NODE")" = true ] || docker start "$NODE" >/dev/null
docker compose -f infra/docker-compose.yml up -d >/dev/null 2>&1 || fail "docker compose up"

for i in $(seq 60); do $K get nodes 2>/dev/null | grep -q " Ready " && break; sleep 2; done
$K get nodes | grep -q " Ready " || fail "kind node not Ready"

# Every contract image the catalogue can deploy must already be in the kind node.
CONTRACTS=$(.venv/bin/python -c '
import yaml
c = yaml.safe_load(open("scenarios/cells.yaml"))
print(" ".join(sorted({c["baseline"]["contract"]} | {d["contract"] for d in c["changes"].values() if "contract" in d})))')
NODE_IMAGES=$(docker exec "$NODE" crictl images 2>/dev/null)
for app in producer consumer; do
  for v in $CONTRACTS; do
    if ! grep -qE "docker.io/library/$app +$v " <<<"$NODE_IMAGES"; then
      docker image inspect "$app:$v" >/dev/null 2>&1 || fail "image $app:$v missing (run infra/build-app.sh $app $v)"
      kind load docker-image "$app:$v" --name "$CLUSTER" >/dev/null
      echo "loaded $app:$v into $NODE"
    fi
  done
done

for i in $(seq 60); do curl -sf localhost:8081/subjects >/dev/null && break; sleep 2; done
curl -sf localhost:8081/subjects >/dev/null || fail "schema registry not answering on :8081"
.venv/bin/python - <<'PY' || fail "kafka brokers"
from confluent_kafka.admin import AdminClient
import time
for _ in range(30):
    try:
        md = AdminClient({"bootstrap.servers": "localhost:19091,localhost:19092,localhost:19093"}).list_topics(timeout=5)
        if len(md.brokers) == 3:
            break
    except Exception:
        pass
    time.sleep(2)
else:
    raise SystemExit("fewer than 3 brokers")
PY

$K rollout status deploy/producer --timeout=180s >/dev/null || fail "producer not Ready"
$K rollout status deploy/consumer --timeout=180s >/dev/null || fail "consumer not Ready"
echo "preflight ok: 3 brokers, schema registry, contracts [$CONTRACTS] in $NODE, deployments Ready"

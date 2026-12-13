#!/usr/bin/env bash
# Helper script to manually compile proto/telemetry.proto for local Go development.
# Note: Both cloud-grpc-server/Dockerfile and edge-daemon/Dockerfile automatically
# compile proto/telemetry.proto during `docker compose build`.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"

for target in "cloud-grpc-server/pb" "edge-daemon/pb"; do
    mkdir -p "$ROOT_DIR/$target"
    protoc -I="$SCRIPT_DIR" \
        --go_out="$ROOT_DIR/$target" --go_opt=paths=source_relative \
        --go-grpc_out="$ROOT_DIR/$target" --go-grpc_opt=paths=source_relative \
        "$SCRIPT_DIR/telemetry.proto"
    echo "[compile_proto] Generated Go Protobuf bindings in $target"
done

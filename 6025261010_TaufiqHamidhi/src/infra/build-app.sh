#!/usr/bin/env bash
# Build <app>:<CONTRACT> (app = producer | consumer) and load it into the kind cluster.
#   infra/build-app.sh producer v1
#   infra/build-app.sh consumer v1
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"

APP="${1:?usage: build-app.sh <producer|consumer> [CONTRACT]}"
CONTRACT="${2:-v1}"
PHP_VERSION="${PHP_VERSION:-8.5}"
CLUSTER="${KIND_CLUSTER:-kbj}"

docker image inspect "kbj-php:$PHP_VERSION" >/dev/null 2>&1 \
  || docker build --build-arg PHP_VERSION="$PHP_VERSION" -t "kbj-php:$PHP_VERSION" infra/php

docker build \
  --build-arg BASE_IMAGE="kbj-php:$PHP_VERSION" \
  --build-arg CONTRACT="$CONTRACT" \
  --build-context avro=scenarios/avro \
  -t "$APP:$CONTRACT" "$APP"

kind load docker-image "$APP:$CONTRACT" --name "$CLUSTER"

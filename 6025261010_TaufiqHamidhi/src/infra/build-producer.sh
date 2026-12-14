#!/usr/bin/env bash
# Kept for step 3 compatibility; use infra/build-app.sh.
exec "$(dirname "$0")/build-app.sh" producer "${1:-v1}"

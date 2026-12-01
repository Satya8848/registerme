#!/usr/bin/env bash
# Show only the failed steps' logs of a GitHub Actions run. Usage: 52-ci-failed-log.sh <run-id>
source "$(dirname "$0")/lib.sh"
need gh
ID=${1:?run id}; [[ $ID =~ ^[0-9]+$ ]] || { echo "!! bad run id"; exit 2; }
run gh run view "$ID" --log-failed

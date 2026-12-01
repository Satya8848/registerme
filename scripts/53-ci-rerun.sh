#!/usr/bin/env bash
# Re-run only the failed jobs of a GitHub Actions run and follow it. Usage: 53-ci-rerun.sh <run-id>
source "$(dirname "$0")/lib.sh"
need gh
ID=${1:?run id}; [[ $ID =~ ^[0-9]+$ ]] || { echo "!! bad run id"; exit 2; }
run gh run rerun "$ID" --failed
sleep 5
run gh run watch "$ID" --exit-status

#!/usr/bin/env bash
# Last 100 log lines from every backend pod (prefixed with the pod name).
source "$(dirname "$0")/lib.sh"
need kubectl
run kubectl logs -n "$NS" -l app=backend --tail=100 --prefix --max-log-requests=10

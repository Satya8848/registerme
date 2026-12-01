#!/usr/bin/env bash
# Roll a deployment back to its previous revision. Usage: 35-rollback.sh [deployment]
source "$(dirname "$0")/lib.sh"
need kubectl
D=${1:-backend}
run kubectl rollout history -n "$NS" "deploy/$D"
run kubectl rollout undo -n "$NS" "deploy/$D"
wait_rollout "deploy/$D"

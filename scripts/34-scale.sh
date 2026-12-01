#!/usr/bin/env bash
# Set the backend autoscaler floor. Usage: 34-scale.sh <min> [max]
# (kubectl scale would be undone by the HPA, so we change the HPA itself.)
source "$(dirname "$0")/lib.sh"
need kubectl
MIN=${1:?min replicas}; MAX=${2:-8}
[[ $MIN =~ ^[0-9]+$ && $MAX =~ ^[0-9]+$ && $MIN -ge 1 && $MAX -ge $MIN && $MAX -le 20 ]] || { echo "!! need 1 <= min <= max <= 20"; exit 2; }
run kubectl patch hpa backend -n "$NS" --type=merge -p "{\"spec\":{\"minReplicas\":$MIN,\"maxReplicas\":$MAX}}"
sleep 5
wait_rollout deploy/backend
run kubectl get hpa,deploy/backend -n "$NS"

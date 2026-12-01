#!/usr/bin/env bash
# Rolling restart of one workload, tracked until it is healthy. Usage: 36-restart.sh <deployment>
source "$(dirname "$0")/lib.sh"
need kubectl
D=${1:?deployment name}
KIND=deploy; [[ $D == postgres ]] && KIND=statefulset
run kubectl rollout restart -n "$NS" "$KIND/$D"
wait_rollout "$KIND/$D" 240s

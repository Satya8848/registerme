#!/usr/bin/env bash
# Snapshot of nodes, workloads, autoscaler and resource usage.
source "$(dirname "$0")/lib.sh"
need kubectl
run kubectl get nodes
run kubectl get deploy,statefulset,svc,ingress,hpa -n "$NS"
run kubectl get pods -n "$NS" -o wide
step "CPU / memory (needs metrics-server)"
kubectl top pods -n "$NS" 2>&1 || true

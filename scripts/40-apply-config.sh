#!/usr/bin/env bash
# Apply edited manifests/config to the cluster and restart the backend so env changes load.
source "$(dirname "$0")/lib.sh"
need kubectl
step "Preview what changes"
kubectl diff -k k8s/overlays/local || true
step "Apply"
run kubectl apply -k k8s/overlays/local
run kubectl rollout restart -n "$NS" deploy/backend
wait_rollout deploy/backend
run kubectl get configmap registerme-config -n "$NS" -o yaml

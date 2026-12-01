#!/usr/bin/env bash
# Argo CD sync + health of the app, and which image tag is deployed.
source "$(dirname "$0")/lib.sh"
need kubectl
run kubectl get application registerme -n argocd \
  -o custom-columns='APP:.metadata.name,SYNC:.status.sync.status,HEALTH:.status.health.status,REVISION:.status.sync.revision'
run kubectl get deploy -n "$NS" -o custom-columns='NAME:.metadata.name,IMAGE:.spec.template.spec.containers[0].image,READY:.status.readyReplicas'

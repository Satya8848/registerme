#!/usr/bin/env bash
# Deploy the app to kind with your locally built images and wait until it is healthy.
source "$(dirname "$0")/lib.sh"
need kubectl
cluster_up || { echo "!! cluster not found — run 'Create cluster' first"; exit 1; }
if kubectl get application registerme -n argocd >/dev/null 2>&1; then
  echo "!! Argo CD manages this app. It will replace local images with the GHCR ones."
  echo "!! Use 'Commit & push' to deploy through GitOps instead."
fi

step "Namespace and database secret"
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
if kubectl get secret registerme-db -n "$NS" >/dev/null 2>&1; then
  ok "secret registerme-db exists (kept)"
else
  PASS=$(head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24)
  kubectl create secret generic registerme-db -n "$NS" \
    --from-literal=POSTGRES_PASSWORD="$PASS" \
    --from-literal=DATABASE_URL="postgresql+psycopg://registerme:$PASS@postgres:5432/registerme"
  ok "secret registerme-db created with a random password"
fi

step "Apply manifests (kustomize overlay: local)"
run kubectl apply -k k8s/overlays/local
step "Restart app pods so they pick up the newly loaded images"
run kubectl rollout restart -n "$NS" deploy/backend deploy/frontend

step "Track rollout"
wait_rollout statefulset/postgres 240s
wait_rollout deploy/redis
wait_rollout deploy/backend
wait_rollout deploy/frontend

step "Smoke test through the ingress"
for _ in $(seq 1 20); do curl -sf http://localhost/api/info >/dev/null && break; sleep 2; done
run curl -sf http://localhost/api/info
echo; run kubectl get pods -n "$NS" -o wide
ok "App is live at http://localhost"

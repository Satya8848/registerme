#!/usr/bin/env bash
# Install Argo CD and point it at this repo (GitOps: git push = deploy).
source "$(dirname "$0")/lib.sh"
need kubectl
kubectl create namespace argocd --dry-run=client -o yaml | kubectl apply -f -
step "Install Argo CD"
run kubectl apply -n argocd --server-side --force-conflicts \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
step "Serve the UI over plain HTTP behind our ingress"
run kubectl patch configmap argocd-cmd-params-cm -n argocd --type=merge -p '{"data":{"server.insecure":"true"}}'
run kubectl rollout restart deploy/argocd-server -n argocd
run kubectl rollout status deploy/argocd-server -n argocd --timeout=300s
run kubectl apply -f k8s/argocd/ingress.yaml

step "Make sure the DB secret exists (Argo does not manage secrets)"
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
if ! kubectl get secret registerme-db -n "$NS" >/dev/null 2>&1; then
  PASS=$(head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24)
  kubectl create secret generic registerme-db -n "$NS" \
    --from-literal=POSTGRES_PASSWORD="$PASS" \
    --from-literal=DATABASE_URL="postgresql+psycopg://registerme:$PASS@postgres:5432/registerme"
fi

step "Register the application"
run kubectl apply -f k8s/argocd/application.yaml
echo
echo "Argo CD UI: http://argocd.localtest.me"
echo "user: admin   password: $(kubectl get secret argocd-initial-admin-secret -n argocd -o jsonpath='{.data.password}' | base64 -d)"

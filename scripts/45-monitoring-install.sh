#!/usr/bin/env bash
# Install Prometheus + Grafana and the RegisterMe dashboard.
source "$(dirname "$0")/lib.sh"
need helm; need kubectl
run helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update
run helm repo update prometheus-community
step "Install kube-prometheus-stack (takes 3-6 min)"
run helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  -n monitoring --create-namespace -f k8s/monitoring/values.yaml --wait --timeout 10m
step "Scrape the backend and load the dashboard"
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
run kubectl apply -f k8s/monitoring/servicemonitor.yaml
kubectl create configmap registerme-dashboard -n monitoring \
  --from-file=registerme.json=k8s/monitoring/dashboard.json --dry-run=client -o yaml | kubectl apply -f -
run kubectl label configmap registerme-dashboard -n monitoring grafana_dashboard=1 --overwrite
ok "Grafana: http://grafana.localtest.me  (admin / registerme) → Dashboards → RegisterMe"

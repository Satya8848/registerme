#!/usr/bin/env bash
# Start Locust inside the cluster with its web UI.
source "$(dirname "$0")/lib.sh"
need kubectl
kubectl create configmap locustfile -n "$NS" --from-file=locustfile.py=loadtest/locustfile.py \
  --dry-run=client -o yaml | kubectl apply -f -
run kubectl apply -f k8s/loadtest/locust.yaml
run kubectl rollout restart deploy/locust -n "$NS"
wait_rollout deploy/locust
ok "Locust UI: http://locust.localtest.me  → try 200 users, ramp 10/s. Watch the Cluster tab + Grafana."

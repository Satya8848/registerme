#!/usr/bin/env bash
# Create a 3-node kind cluster, then install ingress-nginx and metrics-server.
source "$(dirname "$0")/lib.sh"
need docker; need kind; need kubectl
if cluster_up; then
  ok "cluster '$CLUSTER' already exists"
else
  step "Create cluster (first run downloads the node image, ~2-4 min)"
  run kind create cluster --config k8s/kind.yaml --wait 120s
fi
run kubectl config use-context "kind-$CLUSTER"
run kubectl get nodes -o wide

step "Install ingress-nginx (routes http://localhost into the cluster)"
run kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/main/deploy/static/provider/kind/deploy.yaml
run kubectl wait -n ingress-nginx --for=condition=ready pod -l app.kubernetes.io/component=controller --timeout=180s

step "Install metrics-server (needed by the autoscaler)"
run kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
# kind's kubelets use self-signed certs, so metrics-server must skip TLS verification.
kubectl get deploy metrics-server -n kube-system -o jsonpath='{.spec.template.spec.containers[0].args}' | grep -q kubelet-insecure-tls || \
  run kubectl patch deploy metrics-server -n kube-system --type=json \
    -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
run kubectl rollout status deploy/metrics-server -n kube-system --timeout=180s
ok "Cluster ready. Next: Build images, then Deploy."

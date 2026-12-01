#!/usr/bin/env bash
# Install kubectl, kind and helm into ~/.local/bin (no sudo needed).
source "$(dirname "$0")/lib.sh"
BIN="$HOME/.local/bin"; mkdir -p "$BIN"
ARCH=$(uname -m); case $ARCH in x86_64) ARCH=amd64 ;; aarch64|arm64) ARCH=arm64 ;; esac
latest() { curl -fsSL "https://api.github.com/repos/$1/releases/latest" | grep -m1 '"tag_name"' | cut -d'"' -f4; }

if ! command -v kubectl >/dev/null; then
  step "kubectl"
  KV=$(curl -fsSL https://dl.k8s.io/release/stable.txt)
  run curl -fsSLo "$BIN/kubectl" "https://dl.k8s.io/release/$KV/bin/linux/$ARCH/kubectl"
  chmod +x "$BIN/kubectl"
fi
if ! command -v kind >/dev/null; then
  step "kind"
  KIND_V=$(latest kubernetes-sigs/kind)
  run curl -fsSLo "$BIN/kind" "https://kind.sigs.k8s.io/dl/$KIND_V/kind-linux-$ARCH"
  chmod +x "$BIN/kind"
fi
if ! command -v helm >/dev/null; then
  step "helm"
  HELM_V=$(latest helm/helm)
  TMP=$(mktemp -d)
  run curl -fsSLo "$TMP/helm.tgz" "https://get.helm.sh/helm-$HELM_V-linux-$ARCH.tar.gz"
  tar -xzf "$TMP/helm.tgz" -C "$TMP" && mv "$TMP/linux-$ARCH/helm" "$BIN/helm" && rm -rf "$TMP"
fi
step "Installed versions"
kubectl version --client | head -1; kind --version; helm version --short

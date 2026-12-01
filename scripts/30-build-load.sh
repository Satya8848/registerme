#!/usr/bin/env bash
# Build both images on your machine and copy them into the kind nodes.
source "$(dirname "$0")/lib.sh"
need docker; need kind
VERSION="local-$(git rev-parse --short HEAD 2>/dev/null || echo dev)-$(date +%H%M%S)"
step "Build backend ($VERSION)"
run docker build --build-arg APP_VERSION="$VERSION" -t registerme-backend:local backend
step "Build frontend"
run docker build -t registerme-frontend:local frontend
cluster_up || { echo "!! cluster not found — run 'Create cluster' first"; exit 1; }
step "Load images into kind nodes"
run kind load docker-image registerme-backend:local registerme-frontend:local --name "$CLUSTER"
ok "Images loaded. Next: Deploy."

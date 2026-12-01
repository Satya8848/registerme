#!/usr/bin/env bash
# Run all 4 containers locally with docker compose.
source "$(dirname "$0")/lib.sh"
need docker
step "Build and start containers"
run docker compose up -d --build
step "Wait for the backend to be ready"
for _ in $(seq 1 40); do curl -sf localhost:8071/ready >/dev/null && break; sleep 2; done
run curl -sf localhost:8071/ready
echo; run docker compose ps
ok "App: http://localhost:8070   API docs: http://localhost:8071/docs"

#!/usr/bin/env bash
# Stop the compose stack (the database volume is kept).
source "$(dirname "$0")/lib.sh"
run docker compose down

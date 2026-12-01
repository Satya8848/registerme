#!/usr/bin/env bash
# Recent GitHub Actions runs.
source "$(dirname "$0")/lib.sh"
need gh
run gh run list --limit 10

#!/usr/bin/env bash
# Remove Locust from the cluster.
source "$(dirname "$0")/lib.sh"
need kubectl
run kubectl delete -f k8s/loadtest/locust.yaml --ignore-not-found

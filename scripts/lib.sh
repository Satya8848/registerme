# Shared helpers for every step script. Each script sources this file.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLUSTER=registerme
NS=registerme
export PATH="$HOME/.local/bin:$PATH"
cd "$ROOT"

step() { printf '\n==> %s\n' "$*"; }
LAST_CMD=""
run() { LAST_CMD="$*"; printf '$ %s\n' "$*"; "$@"; LAST_CMD=""; }
ok() { printf '✔ %s\n' "$*"; }
need() { command -v "$1" >/dev/null || { echo "!! missing tool: $1 — run step 'Install tools' first"; exit 127; }; }

cluster_up() { kind get clusters 2>/dev/null | grep -qx "$CLUSTER"; }

# Print what is wrong in the namespace: the "traceback" for Kubernetes failures.
diagnose() {
  command -v kubectl >/dev/null || return 0
  kubectl get ns "$NS" --request-timeout=5s >/dev/null 2>&1 || return 0
  echo; echo "---------- DIAGNOSTICS ----------"
  echo "--- pods"; kubectl get pods -n "$NS" -o wide || true
  echo "--- warning events (latest 15)"
  kubectl get events -n "$NS" --field-selector type=Warning --sort-by=.lastTimestamp 2>/dev/null | tail -15 || true
  local bad
  bad=$(kubectl get pods -n "$NS" -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[*].ready}{"\n"}{end}' 2>/dev/null | awk '/false/ || NF==1 {print $1}')
  for pod in $bad; do
    echo; echo "--- pod $pod: events"
    kubectl describe pod -n "$NS" "$pod" | sed -n '/^Events:/,$p' | tail -12 || true
    echo "--- pod $pod: last logs"
    kubectl logs -n "$NS" "$pod" --all-containers --tail=30 2>&1 || true
    echo "--- pod $pod: logs from previous (crashed) container"
    kubectl logs -n "$NS" "$pod" --all-containers --previous --tail=30 2>&1 || true
  done
  echo "---------------------------------"
}

on_error() {
  local code=$? cmd=$1 i
  [[ -n $LAST_CMD ]] && cmd=$LAST_CMD
  echo
  echo "!! STEP FAILED (exit $code)"
  echo "!! command: $cmd"
  echo "!! traceback (most recent call last):"
  for ((i = ${#FUNCNAME[@]} - 1; i >= 1; i--)); do
    echo "!!   ${BASH_SOURCE[i]#"$ROOT/"}:${BASH_LINENO[i-1]}  in ${FUNCNAME[i]}"
  done
  diagnose || true
  exit "$code"
}
trap 'on_error "$BASH_COMMAND"' ERR

wait_rollout() {  # wait_rollout <kind/name> [timeout]
  run kubectl rollout status -n "$NS" "$1" --timeout="${2:-180s}"
}

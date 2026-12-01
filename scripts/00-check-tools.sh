#!/usr/bin/env bash
# Show which tools are installed and whether Docker is running.
source "$(dirname "$0")/lib.sh"
trap - ERR; set +e
for tool in docker kubectl kind helm gh git; do
  if command -v "$tool" >/dev/null; then
    case $tool in
      kubectl) v=$(kubectl version --client 2>/dev/null | head -1) ;;
      helm)    v=$(helm version --short 2>/dev/null) ;;
      *)       v=$($tool --version 2>/dev/null | head -1) ;;
    esac
    printf '✔ %-8s %s\n' "$tool" "$v"
  else
    printf '✘ %-8s not installed\n' "$tool"
  fi
done
echo
docker info >/dev/null 2>&1 && echo "✔ docker daemon is running" || echo "✘ docker daemon is NOT running"
gh auth status 2>&1 | grep -E 'Logged in|account' | head -1

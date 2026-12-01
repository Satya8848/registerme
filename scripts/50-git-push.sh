#!/usr/bin/env bash
# Commit everything and push to GitHub. CI/CD starts automatically. Usage: 50-git-push.sh "message"
source "$(dirname "$0")/lib.sh"
MSG=${1:-"update from control panel"}
run git status --short
run git add -A
if git diff --cached --quiet; then
  ok "nothing new to commit"
else
  run git commit -m "$MSG"
fi
run git pull --rebase origin main
run git push origin main
ok "Pushed. Watch it in the CI/CD tab."

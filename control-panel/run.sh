#!/usr/bin/env bash
# Start the Control Panel on http://localhost:7070 (localhost only).
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/uvicorn ]]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
echo "Control Panel → http://localhost:7070"
exec .venv/bin/uvicorn app:app --host 127.0.0.1 --port 7070 "$@"

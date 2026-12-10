#!/usr/bin/env bash
# Start the analyzer on http://localhost:8501 (localhost only, no telemetry).
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH="src${PYTHONPATH:+:$PYTHONPATH}"
exec .venv/bin/python -m streamlit run src/analyzer/app.py \
  --server.address localhost \
  --browser.gatherUsageStats false \
  "$@"

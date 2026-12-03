#!/usr/bin/env sh
set -eu
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e 'backend[test]'
(
  cd frontend
  npm ci
)
printf '%s\n' "Setup complete. Start the API and frontend using the README commands."


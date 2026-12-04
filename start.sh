#!/usr/bin/env bash
# Start Neural on Mac/Linux:  ./start.sh   (needs internet only the first time)
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "First run: setting things up, this takes a few minutes..."
  python3 -m venv .venv
fi
# Install anything missing (also fixes a .venv that was made without packages).
if ! .venv/bin/python -c "import flask, torch, tokenizers, spellchecker, requests, pptx" >/dev/null 2>&1; then
  echo "Installing what Neural needs (this can take a few minutes)..."
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python launcher.py

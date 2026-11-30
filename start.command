#!/usr/bin/env bash
# Double-click this on a Mac to start Neural (opens in Terminal).
# Needs internet only the first time.
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 isn't installed. Get it from https://www.python.org/downloads/ and run this again."
  read -r -p "Press Enter to close..."
  exit 1
fi
if [ ! -x .venv/bin/python ]; then
  echo "First run: setting things up, this takes a few minutes..."
  python3 -m venv .venv
fi
# Install anything missing (also fixes a .venv that was made without packages).
if ! .venv/bin/python -c "import flask, torch, tokenizers, spellchecker" >/dev/null 2>&1; then
  echo "Installing what Neural needs (this can take a few minutes)..."
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python launcher.py

#!/usr/bin/env bash
# Start Neural on a Mac. No administrator password needed:
# it gets its own Python with "uv" (installed into your user folder).
# Needs internet only the first time.
cd "$(dirname "$0")" || exit 1

fail() {
  echo ""
  echo "Something went wrong: $1"
  read -r -p "Press Enter to close..."
  exit 1
}

# Clear macOS's "downloaded from the internet" flag on this folder,
# so next time you can just double-click start.command.
xattr -dr com.apple.quarantine . 2>/dev/null

export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "First run: getting uv (a tool that installs Python without admin)..."
  curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh || fail "couldn't download uv. Are you online?"
fi

if [ ! -x .venv/bin/python ] || ! .venv/bin/python -c "import sys; assert sys.version_info >= (3, 10)" >/dev/null 2>&1; then
  echo "Setting up Python for Neural (a few minutes the first time)..."
  rm -rf .venv
  uv venv --seed --python 3.12 .venv || fail "couldn't set up Python."
fi

# Install anything missing (also fixes a .venv that was made without packages).
if ! .venv/bin/python -c "import flask, torch, tokenizers, spellchecker, requests, pptx" >/dev/null 2>&1; then
  echo "Installing what Neural needs (this can take a few minutes)..."
  uv pip install --python .venv/bin/python -r requirements.txt || fail "couldn't install the packages."
fi

exec .venv/bin/python launcher.py

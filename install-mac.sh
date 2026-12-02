#!/usr/bin/env bash
# Install (or update) Neural on a Mac with one line in Terminal, no admin needed:
#
#   curl -fsSL https://raw.githubusercontent.com/ninjasam111411/trial_AI/main/install-mac.sh | bash
#
# Puts Neural in your home folder (~/Neural) and starts it. Files downloaded this
# way aren't blocked by macOS, so later you can just double-click
# ~/Neural/start.command. Your saved chats and training (~/Neural/saved) are kept.
set -e
REPO="${NEURAL_REPO:-ninjasam111411/trial_AI}"
BRANCH="${NEURAL_BRANCH:-main}"
DEST="${NEURAL_DIR:-$HOME/Neural}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "Downloading Neural..."
curl -fsSL "https://codeload.github.com/$REPO/zip/refs/heads/$BRANCH" -o "$TMP/neural.zip"
unzip -q "$TMP/neural.zip" -d "$TMP"
SRC="$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -n 1)"

mkdir -p "$DEST"
# Copy the new files in; never touch your saved folder or Python setup.
(cd "$SRC" && find . -type f ! -path "./saved/*" ! -path "./.venv/*" -print0 |
  while IFS= read -r -d '' f; do mkdir -p "$DEST/$(dirname "$f")"; cp "$f" "$DEST/$f"; done)
chmod +x "$DEST/start.command" "$DEST/start.sh" 2>/dev/null || true
echo "Neural is in $DEST"

if [ -z "$NEURAL_NO_START" ]; then
  echo "Starting Neural..."
  # (reads the keyboard from Terminal, not from the download)
  exec bash "$DEST/start.command" < /dev/tty
fi

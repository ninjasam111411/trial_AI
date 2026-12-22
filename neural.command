#!/usr/bin/env bash
# Neural in the terminal (Mac or Linux). Run start.command once first.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "Open start.command once first. It sets up Python for Neural."
  read -r -p "Press Enter to close..."
  exit 1
fi
.venv/bin/python neural_cli.py "$@"
[ $# -eq 0 ] && read -r -p "Press Enter to close..."
exit 0

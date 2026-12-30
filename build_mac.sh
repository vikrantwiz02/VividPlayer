#!/bin/bash
# Builds dist/VividPlayer.app (needs: brew install mpv; Python 3.10-3.13)
set -e
cd "$(dirname "$0")"
[ -d .venv ] || { python3 -m venv .venv; .venv/bin/pip install -r requirements.txt pyinstaller==6.22.3; }
.venv/bin/pyinstaller --noconfirm VividPlayer.spec
echo "Built: dist/VividPlayer.app"

#!/usr/bin/env bash
# Sync the Windows checkout into WSL's native FS and build what the raylib UI needs.
set -e
SRC=/mnt/c/Users/mostafa/Dev/openpilot
DST=~/op-ui
mkdir -p "$DST"
rsync -a --delete --exclude .venv --exclude '__pycache__' --exclude '*.so' --exclude '*.o' --exclude '*.a' --exclude '.sconsign*' "$SRC/" "$DST/"
cd "$DST"
export PATH="$HOME/.local/bin:$PATH"
uv sync --frozen --extra testing --extra tools 2>&1 | tail -5
set -o pipefail
source .venv/bin/activate
scons -j"$(nproc)" openpilot/common msgq_repo openpilot/cereal 2>&1 | tail -20

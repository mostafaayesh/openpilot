#!/usr/bin/env bash
# Run the scripted UI replay headless, then dump de-duplicated frames as PNGs: wsl_ui_shots.sh [mici] [tizi]
set -eo pipefail
SRC=/mnt/c/Users/mostafa/Dev/openpilot
cd ~/op-ui
rsync -a --exclude .venv --exclude __pycache__ --exclude '*.so' "$SRC/openpilot/" ~/op-ui/openpilot/
export PATH="$HOME/.local/bin:$PATH"
source .venv/bin/activate
export PYTHONPATH="$PWD"
OUT=$SRC/ui_shots
REPORT=openpilot/selfdrive/ui/tests/diff/report
for v in ${@:-mici tizi}; do
  flag=""; size="536 240"; [ "$v" = tizi ] && flag="--big" && size="2160 1080"
  python -m openpilot.selfdrive.ui.tests.diff.replay $flag 2>&1 | grep -vE "^\s*(openpilot|Name|---|TOTAL)|%$" | tail -15
  rm -rf "$OUT/$v" "$OUT/${v}"_sheet*.png
  python "$SRC/tools/scripts/ui_frames.py" "$REPORT/${v}_ui_replay.mp4" "$OUT/$v" $size
  python "$SRC/tools/scripts/ui_sheets.py" "$OUT/$v"
done

#!/usr/bin/env python3
"""Dump visually distinct frames of a UI replay video as PNGs: ui_frames.py <video> <out_dir> <w> <h>"""
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

video, out, w, h = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
proc = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', video, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
size = w * h * 3
last, pending, n = None, None, 0
# keep a frame once the screen has changed (>1% of pixels) and then held still for a frame, skipping mid-animation frames
while (buf := proc.stdout.read(size)) and len(buf) == size:
  frame = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
  if pending is not None and np.array_equal(frame, pending):
    Image.fromarray(frame).save(out / f"{n:04d}.png")
    n, last, pending = n + 1, frame, None
  elif last is None or (np.abs(frame.astype(np.int16) - last).max(axis=2) > 16).mean() > 0.01:
    pending = frame
  else:
    pending = None
proc.wait()
print(f"{out}: {n} frames")

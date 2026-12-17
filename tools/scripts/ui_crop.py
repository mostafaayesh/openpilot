#!/usr/bin/env python3
"""Stack crops of UI shots: ui_crop.py <out.png> <shot.png:x0,y0,x1,y1> ..."""
import sys

from PIL import Image

crops = []
for arg in sys.argv[2:]:
  path, box = arg.rsplit(":", 1)
  crops.append(Image.open(path).convert("RGB").crop(tuple(map(int, box.split(",")))))
sheet = Image.new("RGB", (max(c.width for c in crops), sum(c.height + 10 for c in crops)), "gray")
y = 0
for c in crops:
  sheet.paste(c, (0, y))
  y += c.height + 10
sheet.save(sys.argv[1])

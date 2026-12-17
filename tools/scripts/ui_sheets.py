#!/usr/bin/env python3
"""Tile PNGs into numbered contact sheets: ui_sheets.py <dir> (writes <dir>_sheetN.png, 20 per sheet)"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw

d = Path(sys.argv[1])
files = sorted(d.glob("*.png"))
tw, cols, per = 540, 4, 20
for s in range(0, len(files), per):
  ims = [Image.open(f).convert("RGB") for f in files[s:s + per]]
  th = round(ims[0].height * tw / ims[0].width)
  sheet = Image.new("RGB", (cols * (tw + 4), -(-len(ims) // cols) * (th + 4)), "gray")
  for i, (f, im) in enumerate(zip(files[s:s + per], ims)):
    x, y = (i % cols) * (tw + 4), (i // cols) * (th + 4)
    sheet.paste(im.resize((tw, th)), (x, y))
    ImageDraw.Draw(sheet).text((x + 4, y + 2), f.stem, fill="yellow")
  sheet.save(f"{d}_sheet{s // per}.png")

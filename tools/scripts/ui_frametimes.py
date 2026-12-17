#!/usr/bin/env python3
"""Run the tizi replay headless, no coverage, and report frame times per phase plus a profile of a frame range:
ui_frametimes.py [profile_start profile_end]"""
import contextlib
import cProfile
import pstats
import sys
import time
import types

args = [int(a) for a in sys.argv[1:3]]
SHOTS = {int(a) for a in sys.argv[3:]}  # replay frames to save as /tmp/shot_N.png
sys.argv = ["replay", "--big"]

from openpilot.selfdrive.ui.tests.diff import replay  # noqa: E402


class NoCoverage:
  def __init__(self, *a, **k): pass
  @contextlib.contextmanager
  def collect(self): yield
  def save(self): pass
  def report(self): pass
  def html_report(self, **k): pass


replay.coverage = types.SimpleNamespace(Coverage=NoCoverage)

times: list[float] = []
frame = [0]
prof = cProfile.Profile()
orig_setup = replay.setup_state


def setup_and_instrument():
  orig_setup()
  from openpilot.selfdrive.ui.ui_state import ui_state  # needs the replay's params prefix, which exists once setup_state runs

  last = [time.perf_counter()]
  orig_update = ui_state.update

  def update():
    now = time.perf_counter()
    times.append((now - last[0]) * 1000)
    frame[0] += 1
    if frame[0] in SHOTS:
      import numpy as np
      from PIL import Image
      import raylib_nb as rl
      Image.fromarray(np.ascontiguousarray(rl.cpu.screen()[::-1, :, :3])).resize((540, 270)).save(f"/tmp/shot_{frame[0]}.png")
    if args and frame[0] == args[0]:
      prof.enable()
    if args and frame[0] == args[1]:
      prof.disable()
    last[0] = time.perf_counter()
    orig_update()

  ui_state.update = update


replay.setup_state = setup_and_instrument
try:
  replay.main()
finally:
  print(f"frames {len(times)}, median {sorted(times)[len(times) // 2]:.1f} ms")
  for i in range(0, len(times), 100):
    chunk = times[i:i + 100]
    print(f"  {i:5d}-{i + len(chunk):5d} mean {sum(chunk) / len(chunk):5.1f} max {max(chunk):5.0f}")
  if len(args) == 2 and args[1] > args[0]:
    pstats.Stats(prof).sort_stats("tottime").print_stats(14)

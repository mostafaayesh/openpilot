import functools

import numpy as np
import raylib_nb as rl

from openpilot.system.ui.lib.application import gui_app

# The glass is baked once per (radius, color, pressed) into a small nine-slice texture, so a frame only pays a few
# textured quads. A software renderer can't blur what's behind, so the look comes from the surface itself:
# a translucent tint, light pooling at the top and darkening at the bottom, a soft inner glow, and a rim that is
# brightest where it faces the light (top left), still faintly visible all round and with a weak reflection opposite.
AUTO_RADIUS = 0.35  # of the shorter side, matches the comma four squircle cards closely enough
RADIUS_STEP = 8  # radii are rounded to this to keep the number of textures down
MID = 9  # width of the flat band that gets stretched, so the software renderer can't pick up a neighbouring texel while stretching
FILL_OPACITY = 0.88
LIGHT = np.array([-0.5, -0.866])  # towards the light, in x/y image coordinates
RIM_WIDTH = 1.5
RIM_BASE, RIM_LIT, RIM_REFLECT = 0.22, 0.65, 0.16
GLOW_WIDTH, GLOW_ALPHA = 9.0, 0.07
SHEEN, SHADE = 0.14, 0.16  # lightening at the top, darkening at the bottom


def glass_radius(rect: rl.Rectangle, radius: float | None = None) -> float:
  r = AUTO_RADIUS * min(rect.width, rect.height) if radius is None else radius
  return min(r, min(rect.width, rect.height) / 2)


def _over(top_rgb_premult: np.ndarray, top_a: np.ndarray, rgb_premult: np.ndarray, a: np.ndarray):
  return top_rgb_premult + rgb_premult * (1 - top_a[..., None]), top_a + a * (1 - top_a)


@functools.cache
def _glass_texture(radius: int, color: tuple[int, int, int, int], pressed: bool, px: float) -> tuple[rl.Texture, int, rl.Color]:
  slice_ = radius + 4
  size = 2 * slice_ + MID
  n = round(size * px)
  c = (np.arange(n) + 0.5) / px
  x, y = np.meshgrid(c, c)

  # signed distance to the rounded rect, negative inside
  half = size / 2
  qx, qy = np.abs(x - half) - (half - radius), np.abs(y - half) - (half - radius)
  d = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - radius
  coverage = np.clip(0.5 - d * px, 0, 1)
  depth = np.maximum(-d, 0)

  # tint, lit at the top and shaded at the bottom (the stretched middle row sits at neither)
  rgb = np.array(color[:3], dtype=np.float64) / 255
  light = float(np.clip((rgb @ [0.2126, 0.7152, 0.0722] - 0.5) / 0.3, 0, 1))  # 1 for pale surfaces: they stay opaque, keep their colour and get a dark rim

  sheen = np.clip(1 - y / slice_, 0, 1) ** 1.5 * (SHEEN + (0.06 if pressed else 0)) * (1 - 0.75 * light)
  shade = np.clip(1 - (size - y) / slice_, 0, 1) ** 1.5 * SHADE * (1 - 0.4 * light)
  tinted = rgb[None, None, :] * (1 - shade[..., None]) + sheen[..., None]
  alpha = np.full_like(d, color[3] / 255 * (FILL_OPACITY + (1 - FILL_OPACITY) * light))
  out_rgb, out_a = np.clip(tinted, 0, 1) * alpha[..., None], alpha

  # soft inner glow, then the rim on top
  glow_a = np.clip(1 - depth / slice_, 0, 1) * np.exp(-depth / GLOW_WIDTH) * GLOW_ALPHA * (1.5 if pressed else 1.0) * (1 - light)
  out_rgb, out_a = _over(glow_a[..., None] * np.ones(3), glow_a, out_rgb, out_a)

  gy, gx = np.gradient(d)
  norm = np.maximum(np.hypot(gx, gy), 1e-6)
  facing = (gx * LIGHT[0] + gy * LIGHT[1]) / norm  # +1 facing the light, -1 facing away
  falloff = np.exp(-depth / RIM_WIDTH) * (1.3 if pressed else 1.0)
  # pale surfaces take a dark all-round rim for definition, with the light only catching the top
  base_a = np.clip(falloff * (RIM_BASE + RIM_REFLECT * np.maximum(-facing, 0)) * (1 - 0.35 * light), 0, 1)
  out_rgb, out_a = _over(base_a[..., None] * (1 - light) * np.ones(3), base_a, out_rgb, out_a)
  lit_a = np.clip(falloff * RIM_LIT * np.maximum(facing, 0), 0, 1)
  out_rgb, out_a = _over(lit_a[..., None] * np.ones(3), lit_a, out_rgb, out_a)

  out_rgb, out_a = out_rgb * coverage[..., None], out_a * coverage
  rgba = np.empty((n, n, 4), dtype=np.uint8)
  rgba[..., :3] = np.clip(np.rint(255 * out_rgb / np.maximum(out_a, 1e-6)[..., None]), 0, 255)
  rgba[..., 3] = np.clip(np.rint(255 * out_a), 0, 255)

  texture = rl.load_texture_from_image(rl.Image(None, n, n, 1, rl.PixelFormat.PIXELFORMAT_UNCOMPRESSED_R8G8B8A8))
  rl.update_texture(texture, rgba)
  rl.set_texture_filter(texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
  rl.set_texture_wrap(texture, rl.TextureWrap.TEXTURE_WRAP_CLAMP)
  texture.width = texture.height = size
  return texture, slice_, rl.Color(*(int(v) for v in rgba[n // 2, n // 2]))


def _slices(start: float, length: float, slice_: int) -> list[tuple[float, float, float, float]]:
  """(texture start, texture length, start, length) of the near edge, stretched middle, and far edge along one axis"""
  s = min(slice_, length / 2)
  return [(0, s, start, s), (slice_, MID, start + s, length - 2 * s), (2 * slice_ + MID - s, s, start + length - s, s)]


def draw_glass(rect: rl.Rectangle, color: rl.Color, radius: float | None = None, pressed: bool = False):
  """Rounded glass surface, the one shape every tizi button, dialog and card shares."""
  r = glass_radius(rect, radius)
  r = max(RADIUS_STEP, min(round(r / RADIUS_STEP) * RADIUS_STEP, int(min(rect.width, rect.height) / 2)))
  texture, slice_, flat = _glass_texture(r, (color.r, color.g, color.b, color.a), pressed, gui_app._scale)
  for sy, sh, dy, dh in _slices(rect.y, rect.height, slice_):
    for sx, sw, dx, dw in _slices(rect.x, rect.width, slice_):
      if dw > 0 and dh > 0:
        dst = rl.Rectangle(dx, dy, dw, dh)
        if sx == slice_ and sy == slice_:
          rl.draw_rectangle_rec(dst, flat)  # the flat middle is most of the area, and a fill is far cheaper than a stretched texture
        else:
          rl.draw_texture_pro(texture, rl.Rectangle(sx, sy, sw, sh), dst, rl.Vector2(0, 0), 0.0, rl.WHITE)

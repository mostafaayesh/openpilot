import raylib_nb as rl

from openpilot.common.params import Params
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.mici.widgets.button import GreyBigButton
from openpilot.system.ui.lib.application import gui_app, FontWeight, TextAlignmentVertical
from openpilot.system.ui.lib.multilang import tr, tr_noop
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.scroller import NavScroller

CARDS = [
  tr_noop("openpilot learns to drive by watching humans, like you, drive."),
  tr_noop("Firehose Mode maximizes your training data uploads to improve openpilot."),
  tr_noop("More data means bigger models, which means better driving."),
  tr_noop("For maximum effectiveness, bring your device inside weekly."),
  tr_noop("Connect it to a good USB-C adapter and Wi-Fi."),
  tr_noop("Firehose Mode can also work while you're driving if connected to a hotspot or unlimited SIM card."),
]

class FirehoseLayoutBase(Widget):
  PARAM_KEY = "ApiCache_FirehoseStats"
  GREEN = rl.Color(46, 204, 113, 255)
  RED = rl.Color(231, 76, 60, 255)
  GRAY = rl.Color(68, 68, 68, 255)
  LIGHT_GRAY = rl.Color(228, 228, 228, 255)

  def __init__(self):
    super().__init__()
    self._params = Params()
    # the comma backend is disabled in this fork, so the count stays at whatever was last cached
    self._segment_count = self._get_segment_count()

  def _get_segment_count(self) -> int:
    stats = self._params.get(self.PARAM_KEY)
    if not stats:
      return 0
    try:
      return int(stats.get("firehose", 0))
    except Exception:
      cloudlog.exception(f"Failed to decode firehose stats: {stats}")
      return 0

  @staticmethod
  def _is_active() -> bool:
    # connected to an unmetered network
    return not ui_state.sm["deviceState"].networkMetered and ui_state.sm["deviceState"].networkType != 0

  def _get_status(self) -> tuple[str, rl.Color]:
    if self._is_active():
      return tr("ACTIVE"), self.GREEN
    else:
      return tr("INACTIVE: connect to an unmetered network"), self.RED


class SegmentCountCard(GreyBigButton):
  def __init__(self):
    super().__init__(tr("uploaded segments:"), "0")
    self._label.set_font_weight(FontWeight.DISPLAY_REGULAR)
    self._sub_label.set_font_weight(FontWeight.BOLD)
    self._sub_label.set_font_size(64)
    self._sub_label.set_alignment_vertical(TextAlignmentVertical.BOTTOM)
    self._sub_label.set_text_color(rl.WHITE)


class StatusCard(GreyBigButton):
  ICON_SIZE = 32
  ICON_SPACING = 14

  def __init__(self):
    super().__init__("firehose mode", "", gui_app.texture("icons_mici/settings/firehose.png", 52, 62))
    self._check_icon = gui_app.texture("icons_mici/setup/driver_monitoring/dm_check.png", self.ICON_SIZE, self.ICON_SIZE)
    self.active = False

  def _draw_subtitle(self, rect: rl.Rectangle):
    if not self.active:
      super()._draw_subtitle(rect)
      return

    # check to the left of the status text
    offset = self.ICON_SIZE + self.ICON_SPACING
    text_rect = rl.Rectangle(rect.x + offset, rect.y, rect.width - offset, rect.height)
    text_height = self._sub_label.get_content_height(int(text_rect.width))
    icon_y = rect.y + rect.height - (text_height + self.ICON_SIZE) / 2
    rl.draw_texture_v(self._check_icon, rl.Vector2(rect.x, icon_y), rl.Color(255, 255, 255, int(255 * 0.9)))
    super()._draw_subtitle(text_rect)


class FirehoseLayout(NavScroller, FirehoseLayoutBase):
  def __init__(self):
    super().__init__()

    self._status_card = StatusCard()
    self._segments_card = SegmentCountCard()
    self._segments_card.set_visible(lambda: self._segment_count > 0)

    self._scroller.add_widgets([
      self._status_card,
      self._segments_card,
      *[GreyBigButton("", tr(text)) for text in CARDS],
    ])

  def _update_state(self):
    super()._update_state()

    self._status_card.active = self._is_active()
    status_text = tr("active") if self._status_card.active else tr("connect to an\nunmetered network")
    if self._status_card.get_value() != status_text:
      self._status_card.set_value(status_text)

    segments_text = f"{self._segment_count:,}"
    if self._segments_card.get_value() != segments_text:
      self._segments_card.set_value(segments_text)

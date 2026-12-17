import math
import time

import raylib_nb as rl
from collections.abc import Callable

from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.version import RELEASE_BRANCHES
from openpilot.common.hardware import HARDWARE
from openpilot.selfdrive.ui.mici.layouts.home import (MiciHomeLayout, NetworkIcon, NETWORK_TYPES, WAKE_TITLE, WAKE_VERSION,
                                                      WAKE_ICONS_START, WAKE_ICON_STAGGER, WAKE_ICON_DURATION)
from openpilot.selfdrive.ui.mici.layouts.offroad_alerts import AlertItem, NotificationItem, OffroadAlertsList
from openpilot.selfdrive.ui.ui_state import ui_state, ChestnutState
from openpilot.system.ui.lib.application import gui_app, FontWeight, MousePos
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.widgets import Widget, DialogResult
from openpilot.system.ui.widgets.confirm_dialog import ConfirmDialog
from openpilot.system.ui.widgets.icon_widget import IconWidget
from openpilot.system.ui.widgets.label import UnifiedLabel
from openpilot.system.ui.widgets.layouts import HBoxLayout

# Same design language as the comma four home, laid out for 2160x1080: the greeting and device status on the left,
# with the room to show every alert card at once on the right instead of behind a pill.
PADDING = 64
ALERTS_WIDTH = 960
ICON_SCALE = 1.75  # comma four status icons, sized for this screen
WAKE_SCALE = 2.5  # slide distances

ThermalStatus = log.DeviceState.ThermalStatus

GRAY = rl.Color(150, 150, 150, 255)
WARNING = rl.Color(255, 179, 0, 255)
DANGER = rl.Color(255, 64, 64, 255)


class TiziAlertItem(AlertItem):
  ALERT_WIDTH = ALERTS_WIDTH
  NOTIFICATION_HEIGHT = 440
  ALERT_PADDING = 48
  ICON_SIZE = 104
  ICON_MARGIN = 24
  TITLE_BODY_SPACING = 32
  TITLE_FONT_SIZE = 60
  BODY_FONT_SIZE = 48


class TiziNotificationItem(NotificationItem):
  ITEM = TiziAlertItem

  def _show_menu(self):
    # the comma four menu is a swipeable card stack, here the cards' text fits in one dialog
    text = "\n\n".join(f"{card['title']}\n{card['text']}" for card in self._menu if "title" in card)
    gui_app.push_widget(ConfirmDialog(text, tr("Dismiss"), tr("Close"),
                                      callback=lambda res: res == DialogResult.CONFIRM and ui_state.notifications.dismiss(self.notification["id"])))


class TiziOffroadAlerts(OffroadAlertsList):
  ALERT_ITEM = TiziAlertItem
  NOTIFICATION_ITEM = TiziNotificationItem
  SPACING = 24
  PAD = PADDING

  def __init__(self):
    super().__init__()
    self._empty_label.set_text("")  # the empty column needs no label on a screen this size
    update_item = next(item for item in self.alert_items if item.alert_data.key == "UpdateAvailable")
    update_item.set_click_callback(self._confirm_update)

  def _confirm_update(self):
    notes = ui_state.params.get("UpdaterNewReleaseNotes") or ""
    notes = notes.decode() if isinstance(notes, bytes) else notes
    gui_app.push_widget(ConfirmDialog(notes or "<h2>" + tr("No release notes available.") + "</h2>", tr("Reboot and Update"), tr("Later"),
                                      rich=True, callback=lambda res: res == DialogResult.CONFIRM and HARDWARE.reboot()))

  def _confirm_uninstall(self):
    # Excessive actuation: acknowledge, like the release notes ask, instead of the comma four's uninstall
    gui_app.push_widget(ConfirmDialog(tr("Acknowledge excessive actuation?"), tr("Acknowledge"),
                                      callback=lambda res: res == DialogResult.CONFIRM and self.params.remove("Offroad_ExcessiveActuation")))


class HomeLayout(Widget):
  def __init__(self):
    super().__init__()
    self.params = Params()
    self._on_settings_click: Callable | None = None

    self._alerts = self._child(TiziOffroadAlerts())
    self._version_text = MiciHomeLayout.get_version_text()

    def icon(path: str, w: int, h: int, opacity: float = 1.0) -> IconWidget:
      return IconWidget(path, (round(w * ICON_SCALE), round(h * ICON_SCALE)), opacity)

    self._network_icon = NetworkIcon(ICON_SCALE)
    self._usb_icon = icon("icons_mici/usb.png", 62, 40)
    self._chestnut_icon = icon("icons_mici/chestnut_green.png", 54, 40)
    self._chestnut_loading_icon = icon("icons_mici/chestnut.png", 68, 40)
    self._chestnut_failed_icon = icon("icons_mici/chestnut_orange.png", 68, 40)
    self._body_icon = icon("icons_mici/body.png", 54, 37)
    self._mic_icon = icon("icons_mici/microphone.png", 32, 46)
    self._status_bar = HBoxLayout([icon("icons_mici/settings.png", 48, 48, 0.9), self._network_icon, self._usb_icon, self._chestnut_icon,
                                   self._chestnut_loading_icon, self._chestnut_failed_icon, self._body_icon, self._mic_icon], spacing=40)

    self._title_label = UnifiedLabel("openpilot", font_size=184, font_weight=FontWeight.DISPLAY, wrap_text=False)
    self._version_label = UnifiedLabel("", font_size=72, font_weight=FontWeight.ROMAN, wrap_text=False)
    self._details_label = UnifiedLabel("", font_size=72, text_color=GRAY, font_weight=FontWeight.ROMAN, wrap_text=False, scroll=True)
    self._commit_label = UnifiedLabel("", font_size=72, text_color=GRAY, font_weight=FontWeight.ROMAN, wrap_text=False)
    # what the old sidebar showed, as a line of text: what's wrong, or that all is well
    self._status_labels = [UnifiedLabel("", font_size=56, font_weight=FontWeight.ROMAN, wrap_text=False) for _ in range(4)]

    self._wake_pending = True  # greet on boot
    self._wake_start: float | None = None

  def set_callbacks(self, on_settings: Callable | None = None):
    self._on_settings_click = on_settings

  def play_wake_animation(self):
    self._wake_pending = True

  @property
  def wake_animating(self) -> bool:
    return self._wake_pending or self._wake_start is not None

  def _wake_progress(self, start: float, duration: float) -> float:
    if self._wake_start is None:
      return 1.0
    return min(max((rl.get_time() - self._wake_start - start) / duration, 0.0), 1.0)

  @staticmethod
  def _fade_in(rect: rl.Rectangle, progress: float):
    # background is black, so fading in is drawing black over it
    if progress < 1.0:
      rl.draw_rectangle_rec(rect, rl.Color(0, 0, 0, int(255 * (1.0 - progress))))

  def _left_width(self) -> float:
    return self._rect.width - (ALERTS_WIDTH + PADDING if self._alerts.active_alerts() else 0)

  def _handle_mouse_release(self, mouse_pos: MousePos):
    # the alert cards handle their own taps, the rest of home opens settings like on the comma four
    if mouse_pos.x - self._rect.x < self._left_width() and self._on_settings_click:
      self._on_settings_click()

  def _update_state(self):
    ds = ui_state.sm['deviceState']
    last_ping = ds.lastAthenaPingTime
    statuses = [
      (tr(NETWORK_TYPES.get(ds.networkType.raw, "Offline")).lower(), rl.WHITE if ds.networkType != log.DeviceState.NetworkType.none else WARNING),
      (tr("vehicle online"), rl.WHITE) if ui_state.panda_type != log.PandaState.PandaType.unknown else (tr("no vehicle"), DANGER),
      (tr("comma connect offline"), WARNING) if last_ping == 0 else
      (tr("comma connect online"), rl.WHITE) if time.monotonic_ns() - last_ping < 80e9 else (tr("comma connect error"), DANGER),
      (tr("temperature good"), rl.WHITE) if ds.thermalStatus == ThermalStatus.ok else (tr("temperature high"), DANGER),
    ]
    for label, (text, color) in zip(self._status_labels, statuses, strict=True):
      label.set_text(text)
      label.set_text_color(color)

    usb_connected, usb_unknown, chestnut = ui_state.usb_connected, ui_state.usb_unknown, ui_state.chestnut_state
    chestnut_failed = chestnut in (ChestnutState.UNCOMPILED, ChestnutState.FAILED)
    self._usb_icon.set_visible(usb_connected and usb_unknown and not chestnut_failed)
    self._chestnut_icon.set_visible(not usb_unknown and chestnut not in (ChestnutState.LOADING, ChestnutState.UNCOMPILED, ChestnutState.FAILED) and
                                    (usb_connected or chestnut in (ChestnutState.READY, ChestnutState.ACTIVE)))
    self._chestnut_loading_icon.set_visible(not usb_unknown and chestnut == ChestnutState.LOADING)
    self._chestnut_loading_icon.set_opacity(0.35 + 0.65 * (0.5 - 0.5 * math.cos(rl.get_time() * 6.0)))
    self._chestnut_failed_icon.set_visible(chestnut_failed)
    self._body_icon.set_visible(bool(ui_state.is_body))
    self._mic_icon.set_visible(ui_state.recording_audio)

  def _render(self, _):
    if self._wake_pending:
      self._wake_pending = False
      self._wake_start = rl.get_time()

    x = self._rect.x + PADDING
    left_w = self._left_width() - PADDING * 2
    fade_w = self._left_width()

    # greeting: title, then version
    title_progress = self._wake_progress(*WAKE_TITLE[:2])
    title_y = self._rect.y + PADDING - 40 + WAKE_TITLE[2] * WAKE_SCALE * (1.0 - title_progress) ** 3
    self._title_label.set_max_width(int(left_w))
    self._title_label.set_position(x - 8, title_y)
    self._title_label.render()
    self._fade_in(rl.Rectangle(self._rect.x, title_y, fade_w, self._title_label.font_size + 40), title_progress)

    y = self._rect.y + PADDING + self._title_label.font_size + 10
    if self._version_text is not None:
      version, branch, commit, date = self._version_text
      release_branch = branch in RELEASE_BRANCHES
      version_progress = self._wake_progress(*WAKE_VERSION[:2])
      version_y = y + WAKE_VERSION[2] * WAKE_SCALE * (1.0 - version_progress) ** 3

      self._version_label.set_text(version)
      self._version_label.set_max_width(int(left_w))
      self._version_label.set_position(x, version_y)
      self._version_label.render()
      details_x = x + self._version_label.text_width + 28
      self._details_label.set_text(f"{date}   {'release' if release_branch else branch}")
      self._details_label.set_max_width(int(x + left_w - details_x))
      self._details_label.set_position(details_x, version_y)
      self._details_label.render()
      lines = 1
      if not release_branch:
        self._commit_label.set_text(commit)
        self._commit_label.set_max_width(int(left_w))
        self._commit_label.set_position(x, version_y + self._version_label.font_size + 12)
        self._commit_label.render()
        lines = 2

      version_h = (self._version_label.font_size + 12) * lines
      self._fade_in(rl.Rectangle(self._rect.x, version_y, fade_w, version_h), version_progress)
      y += version_h

    # device status, above the icons
    footer_h = round(54 * ICON_SCALE)
    status_y = self._rect.y + self._rect.height - PADDING - footer_h - 40 - len(self._status_labels) * 70
    status_rects = []
    for i, label in enumerate(self._status_labels):
      label.set_max_width(int(left_w))
      label.set_position(x, status_y + i * 70)
      label.render()
      status_rects.append(rl.Rectangle(self._rect.x, status_y + i * 70, fade_w, 70))

    footer = rl.Rectangle(x, self._rect.y + self._rect.height - PADDING - footer_h, left_w, footer_h)
    self._status_bar.render(footer)

    alerts_rect = rl.Rectangle(self._rect.x + self._rect.width - ALERTS_WIDTH - PADDING, self._rect.y, ALERTS_WIDTH, self._rect.height)
    self._alerts.render(alerts_rect)

    # status and icons fade in one after another, alerts last
    if self._wake_start is not None:
      rects = status_rects + [w.rect for w in self._status_bar.widgets if w.is_visible] + ([alerts_rect] if self._alerts.active_alerts() else [])
      for i, rect in enumerate(rects):
        self._fade_in(rect, self._wake_progress(WAKE_ICONS_START + i * WAKE_ICON_STAGGER, WAKE_ICON_DURATION))
      if self._wake_progress(WAKE_ICONS_START + len(rects) * WAKE_ICON_STAGGER, WAKE_ICON_DURATION) >= 1.0:
        self._wake_start = None

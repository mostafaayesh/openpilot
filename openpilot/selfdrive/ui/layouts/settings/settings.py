import raylib_nb as rl
from dataclasses import dataclass, field
from enum import IntEnum
from openpilot.selfdrive.ui.layouts.settings.developer import DeveloperLayout
from openpilot.selfdrive.ui.layouts.settings.device import DeviceLayout
from openpilot.selfdrive.ui.layouts.settings.firehose import FirehoseLayout
from openpilot.selfdrive.ui.layouts.settings.software import SoftwareLayout
from openpilot.selfdrive.ui.layouts.settings.toggles import TogglesLayout
from openpilot.system.ui.lib.application import gui_app, FontWeight, MousePos
from openpilot.system.ui.lib.glass import draw_glass
from openpilot.system.ui.lib.multilang import tr, tr_noop
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.lib.wifi_manager import WifiManager
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.nav_widget import NavWidget
from openpilot.system.ui.widgets.network import NetworkUI

# Same panels and cards as the comma four settings, but side by side: the screen fits the list and a panel at once
NAV_WIDTH = 560
NAV_PADDING = 40
CLOSE_BTN_SIZE = 150
CLOSE_ICON_SIZE = 56
NAV_BTN_HEIGHT = 128
NAV_ICON_BOX = 104
NAV_FONT_SIZE = 64
PANEL_MARGIN = 50

NAV_SELECTED_COLOR = rl.Color(48, 48, 48, 255)
PANEL_COLOR = rl.Color(16, 16, 16, 255)
PANEL_RADIUS = 56
TEXT_NORMAL = rl.Color(255, 255, 255, 110)
TEXT_SELECTED = rl.WHITE
CLOSE_BTN_COLOR = rl.Color(41, 41, 41, 255)
CLOSE_BTN_PRESSED = rl.Color(59, 59, 59, 255)


class PanelType(IntEnum):
  DRIVING = 0
  NETWORK = 1
  DEVICE = 2
  SOFTWARE = 3
  FIREHOSE = 4
  DEVELOPER = 5


@dataclass
class PanelInfo:
  name: str
  instance: Widget
  icon: str
  icon_size: tuple[int, int]
  button_rect: rl.Rectangle = field(default_factory=lambda: rl.Rectangle(0, 0, 0, 0))


class SettingsLayout(NavWidget):
  def __init__(self):
    super().__init__()
    self._current_panel = PanelType.DRIVING

    # Panel configuration
    wifi_manager = WifiManager()
    wifi_manager.set_active(False)

    # comma four order and icons
    self._panels = {
      PanelType.DRIVING: PanelInfo(tr_noop("driving"), TogglesLayout(), "icons_mici/wheel.png", (64, 64)),
      PanelType.NETWORK: PanelInfo(tr_noop("network"), NetworkUI(wifi_manager), "icons_mici/settings/network/wifi_strength_full.png", (76, 56)),
      PanelType.DEVICE: PanelInfo(tr_noop("device"), DeviceLayout(), "icons_mici/settings/device_icon.png", (72, 58)),
      PanelType.SOFTWARE: PanelInfo(tr_noop("software"), SoftwareLayout(), "icons_mici/settings/software.png", (64, 75)),
      PanelType.FIREHOSE: PanelInfo(tr_noop("firehose"), FirehoseLayout(), "icons_mici/settings/firehose.png", (52, 62)),
      PanelType.DEVELOPER: PanelInfo(tr_noop("developer"), DeveloperLayout(), "icons_mici/settings/developer_icon.png", (64, 60)),
    }
    self._icons = {panel_type: gui_app.texture(info.icon, *info.icon_size) for panel_type, info in self._panels.items()}

    self._font = gui_app.font(FontWeight.DISPLAY)
    self._close_icon = gui_app.texture("icons/close2.png", CLOSE_ICON_SIZE, CLOSE_ICON_SIZE)
    self._close_btn_rect = rl.Rectangle(0, 0, 0, 0)


  def _in_dismiss_area(self, pos: MousePos) -> bool:
    # only a swipe down on the list starts dismissing, the panels scroll vertically
    return pos.x < NAV_WIDTH

  def _render(self, rect: rl.Rectangle):
    self._draw_nav(rl.Rectangle(rect.x, rect.y, NAV_WIDTH, rect.height))
    self._draw_current_panel(rl.Rectangle(rect.x + NAV_WIDTH, rect.y, rect.width - NAV_WIDTH, rect.height))

  def _draw_nav(self, rect: rl.Rectangle):
    # Close button
    self._close_btn_rect = rl.Rectangle(rect.x + NAV_PADDING, rect.y + NAV_PADDING, CLOSE_BTN_SIZE, CLOSE_BTN_SIZE)
    pressed = self.is_pressed and rl.check_collision_point_rec(rl.Vector2(*gui_app.last_mouse_event.pos), self._close_btn_rect)
    center = rl.Vector2(self._close_btn_rect.x + CLOSE_BTN_SIZE / 2, self._close_btn_rect.y + CLOSE_BTN_SIZE / 2)
    draw_glass(self._close_btn_rect, CLOSE_BTN_PRESSED if pressed else CLOSE_BTN_COLOR, CLOSE_BTN_SIZE / 2, pressed)
    rl.draw_texture_v(self._close_icon, rl.Vector2(center.x - CLOSE_ICON_SIZE / 2, center.y - CLOSE_ICON_SIZE / 2), rl.WHITE)

    # Panel cards, the selected one raised
    y = self._close_btn_rect.y + CLOSE_BTN_SIZE + NAV_PADDING
    for panel_type, panel_info in self._panels.items():
      button_rect = rl.Rectangle(rect.x + NAV_PADDING / 2, y, rect.width - NAV_PADDING, NAV_BTN_HEIGHT)
      panel_info.button_rect = button_rect
      selected = panel_type == self._current_panel
      if selected:
        draw_glass(button_rect, NAV_SELECTED_COLOR)

      color = TEXT_SELECTED if selected else TEXT_NORMAL
      icon = self._icons[panel_type]
      icon_x = button_rect.x + NAV_PADDING + (NAV_ICON_BOX - icon.width) / 2
      rl.draw_texture_v(icon, rl.Vector2(icon_x, button_rect.y + (NAV_BTN_HEIGHT - icon.height) / 2), color)

      name = tr(panel_info.name)
      text_size = measure_text_cached(self._font, name, NAV_FONT_SIZE)
      text_pos = rl.Vector2(button_rect.x + NAV_PADDING * 1.5 + NAV_ICON_BOX, button_rect.y + (NAV_BTN_HEIGHT - text_size.y) / 2)
      rl.draw_text_ex(self._font, name, text_pos, NAV_FONT_SIZE, 0, color)

      y += NAV_BTN_HEIGHT + 8

  def _draw_current_panel(self, rect: rl.Rectangle):
    draw_glass(rl.Rectangle(rect.x, rect.y + NAV_PADDING / 2, rect.width - NAV_PADDING / 2, rect.height - NAV_PADDING), PANEL_COLOR, PANEL_RADIUS)
    content_rect = rl.Rectangle(rect.x + PANEL_MARGIN, rect.y + 25, rect.width - (PANEL_MARGIN * 2), rect.height - 50)
    panel = self._panels[self._current_panel]
    if panel.instance:
      panel.instance.render(content_rect)

  def _handle_mouse_release(self, mouse_pos: MousePos) -> None:
    pos = rl.Vector2(mouse_pos.x, mouse_pos.y)
    if rl.check_collision_point_rec(pos, self._close_btn_rect):
      self.dismiss()
      return

    for panel_type, panel_info in self._panels.items():
      if rl.check_collision_point_rec(pos, panel_info.button_rect):
        self.set_current_panel(panel_type)
        return

  def set_current_panel(self, panel_type: PanelType):
    if panel_type != self._current_panel:
      self._panels[self._current_panel].instance.hide_event()
      self._current_panel = panel_type
      self._panels[self._current_panel].instance.show_event()

  def show_event(self):
    super().show_event()
    self._panels[self._current_panel].instance.show_event()

  def hide_event(self):
    super().hide_event()
    self._panels[self._current_panel].instance.hide_event()

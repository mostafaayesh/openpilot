import time
import raylib_nb as rl
from enum import IntEnum
import openpilot.cereal.messaging as messaging
from openpilot.system.ui.lib.application import gui_app, MousePos
from openpilot.system.ui.widgets import Widget
from openpilot.selfdrive.ui.layouts.home import HomeLayout
from openpilot.selfdrive.ui.layouts.settings.settings import SettingsLayout, PanelType
from openpilot.selfdrive.ui.mici.layouts.main import GREET_IGNITION_OFF_TIME
from openpilot.selfdrive.ui.onroad.augmented_road_view import AugmentedRoadView
from openpilot.selfdrive.ui.ui_state import device, ui_state
from openpilot.selfdrive.ui.layouts.onboarding import OnboardingWindow
from openpilot.selfdrive.ui.body.layouts.onroad import BodyLayout

RAIL_WIDTH = 200
RAIL_ICON_SIZE = 120
BOOKMARK_FLASH_TIME = 0.5


class MainState(IntEnum):
  HOME = 0
  SETTINGS = 1
  ONROAD = 2


class OnroadRail(Widget):
  """Tapping onroad shows settings and bookmark, the two things you reach for while driving."""
  def __init__(self, on_settings, on_bookmark):
    super().__init__()
    self._on_settings = on_settings
    self._on_bookmark = on_bookmark
    self._settings_txt = gui_app.texture("icons_mici/settings.png", RAIL_ICON_SIZE, RAIL_ICON_SIZE)
    self._bookmark_txt = gui_app.texture("icons_mici/onroad/bookmark.png", RAIL_ICON_SIZE, RAIL_ICON_SIZE)
    self._bookmark_fill_txt = gui_app.texture("icons_mici/onroad/bookmark_fill.png", RAIL_ICON_SIZE, RAIL_ICON_SIZE)
    self._bookmark_time = -BOOKMARK_FLASH_TIME

  def _icon_pos(self, top: bool) -> rl.Vector2:
    x = self._rect.x + (self._rect.width - RAIL_ICON_SIZE) / 2
    y = self._rect.y + RAIL_ICON_SIZE / 2 if top else self._rect.y + self._rect.height - RAIL_ICON_SIZE * 1.5
    return rl.Vector2(x, y)

  def _handle_mouse_release(self, mouse_pos: MousePos):
    if mouse_pos.y < self._rect.y + self._rect.height / 2:
      self._on_settings()
    else:
      self._bookmark_time = rl.get_time()
      self._on_bookmark()

  def _render(self, _):
    rl.draw_rectangle_rec(self._rect, rl.BLACK)
    rl.draw_texture_ex(self._settings_txt, self._icon_pos(True), 0.0, 1.0, rl.Color(255, 255, 255, 230))
    bookmarked = rl.get_time() - self._bookmark_time < BOOKMARK_FLASH_TIME
    rl.draw_texture_ex(self._bookmark_fill_txt if bookmarked else self._bookmark_txt, self._icon_pos(False), 0.0, 1.0, rl.WHITE)


class MainLayout(Widget):
  def __init__(self):
    super().__init__()

    self._pm = messaging.PubMaster(['bookmarkButton', 'userBookmark'])

    self._current_mode = MainState.HOME
    self._prev_onroad = False
    self._rail = OnroadRail(lambda: self.open_settings(PanelType.DRIVING), self._on_bookmark_clicked)
    self._rail.set_visible(False)

    # greet when getting in the car after it's been off for a while, home already greets on boot
    self._prev_ignition = False
    self._ignition_off_time = time.monotonic()

    # Initialize layouts
    self._home_layout = HomeLayout()
    self._home_body_layout = BodyLayout()
    self._settings_layout = SettingsLayout()
    self._layouts: dict[MainState, Widget] = {
      MainState.HOME: self._home_layout,
      MainState.SETTINGS: self._settings_layout,
      MainState.ONROAD: AugmentedRoadView(),
    }

    # Set callbacks
    self._setup_callbacks()

    gui_app.push_widget(self)

    # Start onboarding if terms or training not completed, make sure to push after self
    self._onboarding_window = OnboardingWindow()
    if not self._onboarding_window.completed:
      gui_app.push_widget(self._onboarding_window)

  def _render(self, _):
    self._handle_ignition()
    self._handle_onroad_transition()
    self._render_main_content()

  def _setup_callbacks(self):
    self._home_layout.set_callbacks(on_settings=lambda: self.open_settings(PanelType.DRIVING))
    self._settings_layout.set_callbacks(on_close=self._set_mode_for_state)

    for layout in (self._layouts[MainState.ONROAD], self._home_body_layout):
      layout.set_click_callback(self._on_onroad_clicked)

    device.add_interactive_timeout_callback(self._set_mode_for_state)
    ui_state.add_on_body_changed_callbacks(self._on_body_changed)

  def _handle_ignition(self):
    if ui_state.ignition != self._prev_ignition:
      self._prev_ignition = ui_state.ignition
      if not ui_state.ignition:
        self._ignition_off_time = time.monotonic()
      elif time.monotonic() - self._ignition_off_time > GREET_IGNITION_OFF_TIME and not ui_state.is_body:
        self._home_layout.play_wake_animation()
        self._set_current_layout(MainState.HOME)

  def _handle_onroad_transition(self):
    # let the greeting finish before going onroad
    started = ui_state.started and not (self._current_mode == MainState.HOME and self._home_layout.wake_animating)
    if started != self._prev_onroad:
      self._prev_onroad = started
      self._set_mode_for_state()

  def _set_mode_for_state(self):
    # Don't go onroad if body, home is onroad
    if ui_state.is_body:
      self._set_current_layout(MainState.HOME)
      return

    self._rail.set_visible(False)
    self._set_current_layout(MainState.ONROAD if self._prev_onroad else MainState.HOME)

  def _set_current_layout(self, layout: MainState):
    if layout != self._current_mode:
      self._layouts[self._current_mode].hide_event()
      self._current_mode = layout
      self._layouts[self._current_mode].show_event()

  def open_settings(self, panel_type: PanelType):
    self._settings_layout.set_current_panel(panel_type)
    self._set_current_layout(MainState.SETTINGS)
    self._rail.set_visible(False)

  def _on_bookmark_clicked(self):
    for service in ('bookmarkButton', 'userBookmark'):
      msg = messaging.new_message(service, valid=True)
      self._pm.send(service, msg)

  def _on_onroad_clicked(self):
    self._rail.set_visible(not self._rail.is_visible)

  def _on_body_changed(self):
    self._layouts[MainState.HOME] = self._home_body_layout if ui_state.is_body else self._home_layout
    self._set_mode_for_state()

  def _render_main_content(self):
    content_rect = self._rect
    if self._rail.is_visible and self._current_mode != MainState.SETTINGS:
      self._rail.render(rl.Rectangle(self._rect.x, self._rect.y, RAIL_WIDTH, self._rect.height))
      content_rect = rl.Rectangle(self._rect.x + RAIL_WIDTH, self._rect.y, self._rect.width - RAIL_WIDTH, self._rect.height)
    self._layouts[self._current_mode].render(content_rect)

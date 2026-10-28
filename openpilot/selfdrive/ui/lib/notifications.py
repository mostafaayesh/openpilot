import threading

from openpilot.common.params import Params

# Notifications are served by the comma backend, which is disabled in this fork, so nothing ever
# arrives. The stored ones are still read and dismissable so the UI keeps working.


class Notifications:
  def __init__(self):
    self._params = Params()
    self._lock = threading.Lock()
    self._notifications: list[dict] = self._params.get("Notifications") or []

  def _set(self, notifications: list[dict]) -> None:
    self._notifications = notifications
    self._params.put("Notifications", notifications, block=True)

  @property
  def active(self) -> list[dict]:
    """The ones the user hasn't dismissed."""
    return [n for n in self._notifications if not n["dismissed"]]

  def dismiss(self, notification_id: str) -> None:
    """Dismisses the notification for good."""
    with self._lock:
      self._set([n | {"dismissed": True} if n["id"] == notification_id else n for n in self._notifications])

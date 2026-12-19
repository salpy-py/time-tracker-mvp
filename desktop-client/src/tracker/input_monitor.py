import threading
import time
from datetime import datetime, timezone
from pynput import keyboard, mouse


class ActivityMonitor:
    """Counts keyboard and mouse event frequency without ever recording key content."""

    def __init__(self, move_throttle_sec: float = 0.25) -> None:
        self._lock = threading.Lock()
        self._move_throttle_sec = move_throttle_sec
        self._last_move_ts = 0.0
        self._last_activity_ts = time.monotonic()
        self._buckets = self._empty_buckets()
        self._kb_listener: keyboard.Listener | None = None
        self._mouse_listener: mouse.Listener | None = None

    @staticmethod
    def _empty_buckets() -> list[dict[str, int]]:
        return [{"m": i, "keys": 0, "mouse": 0} for i in range(10)]

    @staticmethod
    def _current_minute_index() -> int:
        return datetime.now(timezone.utc).minute % 10

    def _on_key_press(self, _key: object) -> None:
        idx = self._current_minute_index()
        now = time.monotonic()
        with self._lock:
            self._buckets[idx]["keys"] += 1
            self._last_activity_ts = now

    def _on_mouse_click(self, _x: int, _y: int, _button: object, pressed: bool) -> None:
        if not pressed:
            return
        idx = self._current_minute_index()
        now = time.monotonic()
        with self._lock:
            self._buckets[idx]["mouse"] += 1
            self._last_activity_ts = now

    def _on_mouse_scroll(self, _x: int, _y: int, _dx: int, _dy: int) -> None:
        idx = self._current_minute_index()
        now = time.monotonic()
        with self._lock:
            self._buckets[idx]["mouse"] += 1
            self._last_activity_ts = now

    def _on_mouse_move(self, _x: int, _y: int) -> None:
        now = time.monotonic()
        if now - self._last_move_ts < self._move_throttle_sec:
            return
        self._last_move_ts = now
        idx = self._current_minute_index()
        with self._lock:
            self._buckets[idx]["mouse"] += 1
            self._last_activity_ts = now

    def seconds_since_last_activity(self) -> float:
        with self._lock:
            return max(0.0, time.monotonic() - self._last_activity_ts)

    def reset_idle_timer(self) -> None:
        with self._lock:
            self._last_activity_ts = time.monotonic()

    def start(self) -> None:
        self.reset_idle_timer()
        self._kb_listener = keyboard.Listener(on_press=self._on_key_press)
        self._mouse_listener = mouse.Listener(
            on_click=self._on_mouse_click,
            on_scroll=self._on_mouse_scroll,
            on_move=self._on_mouse_move,
        )
        self._kb_listener.start()
        self._mouse_listener.start()

    def stop(self) -> None:
        if self._kb_listener:
            self._kb_listener.stop()
            self._kb_listener = None
        if self._mouse_listener:
            self._mouse_listener.stop()
            self._mouse_listener = None

    def flush_block(self) -> list[dict[str, int]]:
        with self._lock:
            snapshot = self._buckets
            self._buckets = self._empty_buckets()
            return snapshot
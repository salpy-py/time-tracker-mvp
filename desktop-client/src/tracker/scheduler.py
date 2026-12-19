import math
import random
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from src.storage.local_queue import CapturedImage, LocalQueue
from src.tracker.input_monitor import ActivityMonitor
from src.tracker.screen_capture import capture_screens
from src.tracker.window_info import get_active_window


def snap_to_block_start(dt: datetime, block_minutes: int = 10) -> datetime:
    snapped_minute = (dt.minute // block_minutes) * block_minutes
    return dt.replace(minute=snapped_minute, second=0, microsecond=0)


class TrackingScheduler:
    def __init__(
        self,
        *,
        queue: LocalQueue,
        monitor: ActivityMonitor,
        capture_dir: Path,
        session_id: str,
        project_id: str,
        memo: str = "",
        block_minutes: int = 10,
        idle_timeout_sec: int = 300,
        on_screenshot: Callable[[list[CapturedImage]], None] | None = None,
        on_segment_queued: Callable[[str, int, int], None] | None = None,
        on_idle_detected: Callable[[datetime, int], None] | None = None,
    ) -> None:
        self.queue = queue
        self.monitor = monitor
        self.capture_dir = capture_dir
        self.session_id = session_id
        self.project_id = project_id
        self.memo = memo
        self.block_minutes = block_minutes
        self.idle_timeout_sec = idle_timeout_sec
        self.on_screenshot = on_screenshot
        self.on_segment_queued = on_segment_queued
        self.on_idle_detected = on_idle_detected

        self._stop_event = threading.Event()
        self._resume_event = threading.Event()
        self._resume_event.set()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop_event.clear()
        self._resume_event.set()
        self.monitor.start()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._resume_event.set()
        self.monitor.stop()
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None

    def resolve_idle(self, *, keep_time: bool, updated_memo: str | None = None) -> None:
        if updated_memo is not None:
            self.memo = updated_memo
        if not keep_time:
            self.monitor.flush_block()
        self.monitor.reset_idle_timer()
        self._resume_event.set()

    def _wait_interruptible(self, total_seconds: float) -> str:
        deadline = datetime.now(timezone.utc) + timedelta(seconds=total_seconds)
        while not self._stop_event.is_set():
            if (
                self.idle_timeout_sec > 0
                and self.monitor.seconds_since_last_activity() >= self.idle_timeout_sec
            ):
                return "idle"

            remaining = (deadline - datetime.now(timezone.utc)).total_seconds()
            if remaining <= 0:
                return "completed"

            self._stop_event.wait(timeout=min(1.0, remaining))

        return "stopped"

    @staticmethod
    def _delete_temp_shots(screenshots: list[CapturedImage]) -> None:
        for shot in screenshots:
            Path(shot.local_file_path).unlink(missing_ok=True)
            Path(shot.local_thumb_path).unlink(missing_ok=True)

    def _pause_for_idle(self, pending_shots: list[CapturedImage]) -> None:
        self._delete_temp_shots(pending_shots)
        idle_sec = self.monitor.seconds_since_last_activity()
        idle_started_at = datetime.now(timezone.utc) - timedelta(seconds=idle_sec)
        idle_minutes = max(1, round(idle_sec / 60))

        self._resume_event.clear()
        if self.on_idle_detected:
            self.on_idle_detected(idle_started_at, idle_minutes)
        else:
            self.resolve_idle(keep_time=False)
            return

        while not self._stop_event.is_set():
            if self._resume_event.wait(timeout=0.5):
                break

    def _commit_segment(
        self,
        *,
        segment_id: str,
        block_start: datetime,
        actual_start: datetime,
        actual_end: datetime,
        active_app: str | None,
        window_title: str | None,
        screenshots: list[CapturedImage],
    ) -> None:
        elapsed_sec = max(0.0, (actual_end - actual_start).total_seconds())
        duration_minutes = max(
            1, min(self.block_minutes, math.ceil(elapsed_sec / 60.0))
        )
        minute_activity = self.monitor.flush_block()
        self.queue.enqueue_segment(
            segment_id=segment_id,
            session_id=self.session_id,
            project_id=self.project_id,
            segment_start=block_start,
            memo=self.memo,
            active_app=active_app,
            window_title=window_title,
            minute_activity=minute_activity,
            screenshots=screenshots,
            duration_minutes=duration_minutes,
        )
        if self.on_segment_queued:
            raw_active = sum(
                1 for b in minute_activity if b["keys"] > 0 or b["mouse"] > 0
            )
            active_mins = min(duration_minutes, raw_active)
            self.on_segment_queued(segment_id, active_mins, duration_minutes)

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            now = datetime.now(timezone.utc)
            block_start = snap_to_block_start(now, self.block_minutes)
            block_end = block_start + timedelta(minutes=self.block_minutes)
            actual_start = max(now, block_start)
            segment_id = str(uuid.uuid4())

            remaining_sec = max(0.0, (block_end - now).total_seconds())
            if remaining_sec > 15:
                capture_delay = random.uniform(5.0, remaining_sec - 5.0)
            else:
                capture_delay = max(1.0, remaining_sec / 2.0)

            # 1. Wait until randomized capture timestamp
            status = self._wait_interruptible(capture_delay)
            if status == "stopped":
                stop_now = datetime.now(timezone.utc)
                if (stop_now - actual_start).total_seconds() >= 30:
                    active_win = get_active_window()
                    screenshots = capture_screens(self.capture_dir, segment_id)
                    self._commit_segment(
                        segment_id=segment_id,
                        block_start=block_start,
                        actual_start=actual_start,
                        actual_end=stop_now,
                        active_app=active_win.app_name,
                        window_title=active_win.window_title,
                        screenshots=screenshots,
                    )
                break
            if status == "idle":
                self._pause_for_idle([])
                continue

            active_win = get_active_window()
            screenshots = capture_screens(self.capture_dir, segment_id)
            if self.on_screenshot and screenshots:
                self.on_screenshot(screenshots)

            # 2. Wait until the block boundary closes
            tail_sec = max(0.0, (block_end - datetime.now(timezone.utc)).total_seconds())
            status = self._wait_interruptible(tail_sec)
            if status == "stopped":
                stop_now = datetime.now(timezone.utc)
                if (stop_now - actual_start).total_seconds() >= 30:
                    self._commit_segment(
                        segment_id=segment_id,
                        block_start=block_start,
                        actual_start=actual_start,
                        actual_end=stop_now,
                        active_app=active_win.app_name,
                        window_title=active_win.window_title,
                        screenshots=screenshots,
                    )
                else:
                    self._delete_temp_shots(screenshots)
                break
            if status == "idle":
                self._pause_for_idle(screenshots)
                continue

            # 3. Persist completed segment to local SQLite queue
            self._commit_segment(
                segment_id=segment_id,
                block_start=block_start,
                actual_start=actual_start,
                actual_end=block_end,
                active_app=active_win.app_name,
                window_title=active_win.window_title,
                screenshots=screenshots,
            )
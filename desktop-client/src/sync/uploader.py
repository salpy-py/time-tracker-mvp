import logging
import threading
from pathlib import Path
from typing import Callable

import httpx

from src.storage.local_queue import LocalQueue

logger = logging.getLogger(__name__)


class SyncWorker:
    def __init__(
        self,
        *,
        queue: LocalQueue,
        api_base_url: str,
        access_token: str,
        poll_interval_sec: float = 15.0,
        max_backoff_sec: float = 300.0,
        on_sync_event: Callable[[str], None] | None = None,
    ) -> None:
        self.queue = queue
        self.api_base_url = api_base_url.rstrip("/")
        self.access_token = access_token
        self.poll_interval_sec = poll_interval_sec
        self.max_backoff_sec = max_backoff_sec
        self.on_sync_event = on_sync_event
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.access_token}"}

    def _sync_one(self, client: httpx.Client, seg: dict) -> None:
        payload = {
            "id": seg["id"],
            "session_id": seg["session_id"],
            "project_id": seg["project_id"],
            "segment_start": seg["segment_start"],
            "memo": seg["memo"],
            "active_app": seg["active_app"],
            "window_title": seg["window_title"],
            "duration_minutes": seg.get("duration_minutes", 10),
            "active_minutes": seg["active_minutes"],
            "minute_activity": seg["minute_activity"],
            "client_created_at": seg["client_created_at"],
            "screenshots": [
                {
                    "id": s["id"],
                    "monitor_index": s["monitor_index"],
                    "width": s["width"],
                    "height": s["height"],
                    "file_size_bytes": s["file_size_bytes"],
                    "captured_at": s["captured_at"],
                }
                for s in seg["screenshots"]
            ],
        }

        resp = client.post(
            f"{self.api_base_url}/api/v1/segments/sync",
            json=payload,
            headers=self._headers(),
        )
        resp.raise_for_status()
        sync_data = resp.json()

        shots_by_id = {s["id"]: s for s in seg["screenshots"]}
        for slot in sync_data.get("upload_slots", []):
            shot_id = slot["screenshot_id"]
            shot_meta = shots_by_id.get(shot_id)
            if not shot_meta:
                continue

            full_path = Path(shot_meta["local_file_path"])
            thumb_path = Path(shot_meta["local_thumb_path"])

            if full_path.exists():
                put_full = client.put(
                    slot["full_upload_url"],
                    content=full_path.read_bytes(),
                    headers={"Content-Type": "image/webp"},
                )
                put_full.raise_for_status()

            if thumb_path.exists():
                put_thumb = client.put(
                    slot["thumb_upload_url"],
                    content=thumb_path.read_bytes(),
                    headers={"Content-Type": "image/webp"},
                )
                put_thumb.raise_for_status()

            confirm_resp = client.patch(
                f"{self.api_base_url}/api/v1/screenshots/{shot_id}/confirm",
                headers=self._headers(),
            )
            confirm_resp.raise_for_status()

            self.queue.mark_screenshot_uploaded(shot_id)
            full_path.unlink(missing_ok=True)
            thumb_path.unlink(missing_ok=True)

        self.queue.mark_segment_synced(seg["id"])
        if self.on_sync_event:
            self.on_sync_event(
                f"Synced block {seg['id'][:8]} ({seg.get('duration_minutes', 10)}m)"
            )

    def _run_loop(self) -> None:
        backoff = self.poll_interval_sec
        with httpx.Client(timeout=30.0) as client:
            while not self._stop_event.is_set():
                try:
                    queued = self.queue.fetch_queued_segments(limit=10)
                    for seg in queued:
                        if self._stop_event.is_set():
                            break
                        self._sync_one(client, seg)
                    backoff = self.poll_interval_sec
                except Exception as exc:
                    logger.warning("Sync error (retrying in %.0fs): %s", backoff, exc)
                    if self.on_sync_event:
                        self.on_sync_event(f"Offline/sync retry in {int(backoff)}s...")
                    self._stop_event.wait(timeout=backoff)
                    backoff = min(self.max_backoff_sec, backoff * 2)
                    continue

                self._stop_event.wait(timeout=self.poll_interval_sec)

        @staticmethod
        def _put_webp(client: httpx.Client, presigned_url: str, file_path: Path) -> None:
            data = file_path.read_bytes()
            res = client.put(
                presigned_url,
                content=data,
                headers={
                    "Content-Type": "image/webp",
                    "Content-Length": str(len(data)),
                },
            )
            res.raise_for_status()
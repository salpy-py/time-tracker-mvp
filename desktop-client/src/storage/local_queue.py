import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class CapturedImage:
    id: str
    monitor_index: int
    local_file_path: str
    local_thumb_path: str
    width: int
    height: int
    captured_at: str


class LocalQueue:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS queued_segments (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    segment_start TEXT NOT NULL,
                    memo TEXT NOT NULL DEFAULT '',
                    active_app TEXT,
                    window_title TEXT,
                    duration_minutes INTEGER NOT NULL DEFAULT 10,
                    active_minutes INTEGER NOT NULL,
                    minute_activity_json TEXT NOT NULL,
                    client_created_at TEXT NOT NULL,
                    sync_status TEXT NOT NULL DEFAULT 'queued'
                );

                CREATE TABLE IF NOT EXISTS queued_screenshots (
                    id TEXT PRIMARY KEY,
                    segment_id TEXT NOT NULL REFERENCES queued_segments(id) ON DELETE CASCADE,
                    monitor_index INTEGER NOT NULL,
                    local_file_path TEXT NOT NULL,
                    local_thumb_path TEXT NOT NULL,
                    width INTEGER NOT NULL,
                    height INTEGER NOT NULL,
                    file_size_bytes INTEGER NOT NULL,
                    captured_at TEXT NOT NULL,
                    uploaded INTEGER NOT NULL DEFAULT 0
                );
                """
            )
            try:
                conn.execute(
                    "ALTER TABLE queued_segments ADD COLUMN duration_minutes INTEGER NOT NULL DEFAULT 10"
                )
            except sqlite3.OperationalError:
                pass

    def enqueue_segment(
        self,
        *,
        segment_id: str,
        session_id: str,
        project_id: str,
        segment_start: datetime,
        memo: str,
        active_app: str | None,
        window_title: str | None,
        minute_activity: list[dict[str, int]],
        screenshots: list[CapturedImage],
        duration_minutes: int = 10,
    ) -> None:
        dur = max(1, min(10, int(duration_minutes)))
        raw_active = sum(
            1 for b in minute_activity if b.get("keys", 0) > 0 or b.get("mouse", 0) > 0
        )
        active_minutes = min(dur, raw_active)
        created_at = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO queued_segments (
                    id, session_id, project_id, segment_start, memo,
                    active_app, window_title, duration_minutes, active_minutes,
                    minute_activity_json, client_created_at, sync_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued')
                """,
                (
                    segment_id,
                    session_id,
                    project_id,
                    segment_start.isoformat(),
                    memo,
                    active_app,
                    window_title,
                    dur,
                    active_minutes,
                    json.dumps(minute_activity),
                    created_at,
                ),
            )
            for shot in screenshots:
                size_bytes = Path(shot.local_file_path).stat().st_size
                conn.execute(
                    """
                    INSERT OR REPLACE INTO queued_screenshots (
                        id, segment_id, monitor_index, local_file_path, local_thumb_path,
                        width, height, file_size_bytes, captured_at, uploaded
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                    """,
                    (
                        shot.id,
                        segment_id,
                        shot.monitor_index,
                        shot.local_file_path,
                        shot.local_thumb_path,
                        shot.width,
                        shot.height,
                        size_bytes,
                        shot.captured_at,
                    ),
                )

    def fetch_queued_segments(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            seg_rows = conn.execute(
                """
                SELECT * FROM queued_segments
                WHERE sync_status = 'queued'
                ORDER BY segment_start ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

            results: list[dict[str, Any]] = []
            for row in seg_rows:
                shot_rows = conn.execute(
                    "SELECT * FROM queued_screenshots WHERE segment_id = ? ORDER BY monitor_index ASC",
                    (row["id"],),
                ).fetchall()
                results.append(
                    {
                        "id": row["id"],
                        "session_id": row["session_id"],
                        "project_id": row["project_id"],
                        "segment_start": row["segment_start"],
                        "memo": row["memo"],
                        "active_app": row["active_app"],
                        "window_title": row["window_title"],
                        "duration_minutes": row["duration_minutes"],
                        "active_minutes": row["active_minutes"],
                        "minute_activity": json.loads(row["minute_activity_json"]),
                        "client_created_at": row["client_created_at"],
                        "screenshots": [dict(s) for s in shot_rows],
                    }
                )
            return results

    def count_queued(self) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM queued_segments WHERE sync_status = 'queued'"
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def mark_screenshot_uploaded(self, screenshot_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE queued_screenshots SET uploaded = 1 WHERE id = ?",
                (screenshot_id,),
            )

    def mark_segment_synced(self, segment_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE queued_segments SET sync_status = 'synced' WHERE id = ?",
                (segment_id,),
            )
import json
from datetime import datetime, timezone
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import settings
from app.core.db import get_db
from app.core.security import get_current_user_id
from app.schemas.segments import (
    ScreenshotUploadSlot,
    SegmentSyncRequest,
    SegmentSyncResponse,
)
from app.services.storage import ObjectStorage, get_storage

router = APIRouter(prefix="/api/v1", tags=["segments"])


@router.post("/segments/sync", response_model=SegmentSyncResponse)
def sync_segment(
    payload: SegmentSyncRequest,
    user_id: UUID = Depends(get_current_user_id),
    db: psycopg.Connection = Depends(get_db),
    storage: ObjectStorage = Depends(get_storage),
) -> SegmentSyncResponse:
    now_utc = datetime.now(timezone.utc)
    client_ts = payload.client_created_at
    if client_ts.tzinfo is None:
        client_ts = client_ts.replace(tzinfo=timezone.utc)

    skew_sec = int(abs((now_utc - client_ts).total_seconds()))
    if skew_sec > settings.max_allowed_clock_skew_sec:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Client clock skew too large ({skew_sec}s). Sync your system clock.",
        )

    clamped_active = min(payload.active_minutes, payload.duration_minutes)
    date_prefix = payload.segment_start.strftime("%Y/%m/%d")
    upload_slots: list[ScreenshotUploadSlot] = []

    with db.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO time_segments (
                id, session_id, user_id, project_id, segment_start,
                memo, active_app, window_title, duration_minutes, active_minutes,
                minute_activity, client_created_at
            )
            VALUES (
                %(id)s, %(session_id)s, %(user_id)s, %(project_id)s, %(segment_start)s,
                %(memo)s, %(active_app)s, %(window_title)s, %(duration_minutes)s, %(active_minutes)s,
                %(minute_activity)s::jsonb, %(client_created_at)s
            )
            ON CONFLICT (user_id, segment_start) DO NOTHING
            """,
            {
                "id": str(payload.id),
                "session_id": str(payload.session_id),
                "user_id": str(user_id),
                "project_id": str(payload.project_id),
                "segment_start": payload.segment_start,
                "memo": payload.memo,
                "active_app": payload.active_app,
                "window_title": payload.window_title,
                "duration_minutes": payload.duration_minutes,
                "active_minutes": clamped_active,
                "minute_activity": json.dumps(
                    [b.model_dump() for b in payload.minute_activity]
                ),
                "client_created_at": client_ts,
            },
        )

        cur.execute(
            "SELECT id FROM time_segments WHERE user_id = %s AND segment_start = %s",
            (str(user_id), payload.segment_start),
        )
        segment_id = cur.fetchone()["id"]

        for shot in payload.screenshots:
            storage_key = f"{date_prefix}/{user_id}/{segment_id}_{shot.monitor_index}.webp"
            thumb_key = f"{date_prefix}/{user_id}/{segment_id}_{shot.monitor_index}_thumb.webp"

            cur.execute(
                """
                INSERT INTO screenshots (
                    id, segment_id, monitor_index, storage_key, thumb_key,
                    width, height, file_size_bytes, captured_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO NOTHING
                """,
                (
                    str(shot.id),
                    str(segment_id),
                    shot.monitor_index,
                    storage_key,
                    thumb_key,
                    shot.width,
                    shot.height,
                    shot.file_size_bytes,
                    shot.captured_at,
                ),
            )

            cur.execute(
                "SELECT upload_status, storage_key, thumb_key FROM screenshots WHERE id = %s",
                (str(shot.id),),
            )
            row = cur.fetchone()
            if row["upload_status"] == "pending":
                upload_slots.append(
                    ScreenshotUploadSlot(
                        screenshot_id=shot.id,
                        full_upload_url=storage.create_presigned_put(row["storage_key"]),
                        thumb_upload_url=storage.create_presigned_put(row["thumb_key"]),
                    )
                )

    db.commit()
    return SegmentSyncResponse(
        segment_id=segment_id,
        clock_skew_seconds=skew_sec,
        upload_slots=upload_slots,
    )


@router.patch("/screenshots/{screenshot_id}/confirm", status_code=status.HTTP_204_NO_CONTENT)
def confirm_screenshot_upload(
    screenshot_id: UUID,
    user_id: UUID = Depends(get_current_user_id),
    db: psycopg.Connection = Depends(get_db),
    storage: ObjectStorage = Depends(get_storage),
) -> None:
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT s.storage_key, s.thumb_key
            FROM screenshots s
            JOIN time_segments t ON t.id = s.segment_id
            WHERE s.id = %s AND t.user_id = %s
            """,
            (str(screenshot_id), str(user_id)),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Screenshot not found")

        if not (storage.object_exists(row["storage_key"]) and storage.object_exists(row["thumb_key"])):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Screenshot objects missing in storage bucket",
            )

        cur.execute(
            "UPDATE screenshots SET upload_status = 'uploaded' WHERE id = %s",
            (str(screenshot_id),),
        )
    db.commit()


@router.delete("/segments/{segment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_segment(
    segment_id: UUID,
    user_id: UUID = Depends(get_current_user_id),
    db: psycopg.Connection = Depends(get_db),
) -> None:
    with db.cursor() as cur:
        cur.execute(
            """
            UPDATE time_segments
            SET status = 'deleted_by_user'
            WHERE id = %s AND user_id = %s
            """,
            (str(segment_id), str(user_id)),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Segment not found")
    db.commit()
from uuid import UUID
import psycopg
from psycopg.rows import dict_row
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.db import get_db
from app.core.security import get_current_user_id
from app.schemas.segments import SessionOut, SessionStartRequest

router = APIRouter(prefix="/api/v1/sessions", tags=["sessions"])


@router.post("/start", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
def start_session(
    payload: SessionStartRequest,
    user_id: UUID = Depends(get_current_user_id),
    db: psycopg.Connection = Depends(get_db),
) -> SessionOut:
    with db.cursor(row_factory=dict_row) as cur:
        # Upsert-style lookup for this user's device
        cur.execute(
            """
            SELECT id FROM devices
            WHERE user_id = %s AND device_name = %s AND os_platform = %s
            LIMIT 1
            """,
            (str(user_id), payload.device_name, payload.os_platform),
        )
        dev = cur.fetchone()
        if dev:
            device_id = dev["id"]
            cur.execute(
                "UPDATE devices SET app_version = %s, last_seen_at = now() WHERE id = %s",
                (payload.app_version, str(device_id)),
            )
        else:
            cur.execute(
                """
                INSERT INTO devices (user_id, device_name, os_platform, app_version)
                VALUES (%s, %s, %s, %s)
                RETURNING id
                """,
                (str(user_id), payload.device_name, payload.os_platform, payload.app_version),
            )
            device_id = cur.fetchone()["id"]

        cur.execute(
            """
            INSERT INTO work_sessions (user_id, project_id, device_id, status)
            VALUES (%s, %s, %s, 'active')
            RETURNING id, project_id, device_id, started_at, ended_at, status
            """,
            (str(user_id), str(payload.project_id), str(device_id)),
        )
        session_row = cur.fetchone()

    db.commit()
    return SessionOut(**session_row)


@router.post("/{session_id}/stop", response_model=SessionOut)
def stop_session(
    session_id: UUID,
    user_id: UUID = Depends(get_current_user_id),
    db: psycopg.Connection = Depends(get_db),
) -> SessionOut:
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE work_sessions
            SET ended_at = now(), status = 'completed'
            WHERE id = %s AND user_id = %s
            RETURNING id, project_id, device_id, started_at, ended_at, status
            """,
            (str(session_id), str(user_id)),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    db.commit()
    return SessionOut(**row)

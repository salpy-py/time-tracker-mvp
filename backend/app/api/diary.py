import csv
import io
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.core.db import get_db
from app.core.security import CurrentUser, get_current_user
from app.schemas.segments import DiaryScreenshotOut, DiarySegmentOut, MinuteBucket
from app.services.storage import ObjectStorage, get_storage

router = APIRouter(prefix="/api/v1/diary", tags=["work-diary"])


class ReportSummaryRow(BaseModel):
    user_id: UUID
    worker_name: str
    worker_email: str
    project_id: UUID
    project_name: str
    hourly_rate: Decimal
    blocks_count: int
    logged_minutes: int
    active_minutes: int
    activity_percent: int
    billable_amount: Decimal


def _get_live_role(db: psycopg.Connection, user_id: UUID) -> str:
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT role FROM users WHERE id = %s", (str(user_id),))
        row = cur.fetchone()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found",
        )
    return str(row["role"])


def _resolve_target_user(
    requested_user_id: UUID | None,
    current_user: CurrentUser,
    caller_role: str,
) -> UUID:
    target_id = requested_user_id or current_user.id
    if target_id != current_user.id and caller_role not in ("manager", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Manager or admin role required to inspect another user's diary",
        )
    return target_id


@router.get("", response_model=list[DiarySegmentOut])
def get_work_diary(
    day: date = Query(default_factory=lambda: datetime.now(timezone.utc).date()),
    user_id: UUID | None = Query(default=None),
    project_id: UUID | None = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    db: psycopg.Connection = Depends(get_db),
    storage: ObjectStorage = Depends(get_storage),
) -> list[DiarySegmentOut]:
    caller_role = _get_live_role(db, current_user.id)
    target_user_id = _resolve_target_user(user_id, current_user, caller_role)
    day_start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    day_end = day_start + timedelta(days=1)

    query = """
        SELECT
            t.id,
            t.project_id,
            p.name AS project_name,
            t.segment_start,
            t.memo,
            t.active_app,
            t.window_title,
            t.duration_minutes,
            LEAST(t.active_minutes, t.duration_minutes) AS active_minutes,
            t.minute_activity,
            t.status
        FROM time_segments t
        JOIN projects p ON p.id = t.project_id
        WHERE t.user_id = %s
          AND t.segment_start >= %s
          AND t.segment_start < %s
          AND t.status = 'valid'
    """
    params: list[object] = [str(target_user_id), day_start, day_end]

    if project_id is not None:
        query += " AND t.project_id = %s"
        params.append(str(project_id))

    query += " ORDER BY t.segment_start ASC"

    with db.cursor(row_factory=dict_row) as cur:
        cur.execute(query, params)
        seg_rows = cur.fetchall()

        if not seg_rows:
            return []

        seg_ids = [str(r["id"]) for r in seg_rows]
        cur.execute(
            """
            SELECT
                id,
                segment_id,
                monitor_index,
                storage_key,
                thumb_key,
                width,
                height,
                captured_at,
                upload_status
            FROM screenshots
            WHERE segment_id = ANY(%s::uuid[])
              AND upload_status != 'deleted'
            ORDER BY monitor_index ASC
            """,
            (seg_ids,),
        )
        shot_rows = cur.fetchall()

    shots_by_segment: dict[UUID, list[DiaryScreenshotOut]] = {}
    for s in shot_rows:
        thumb_url = None
        full_url = None
        if s["upload_status"] == "uploaded":
            thumb_url = storage.create_presigned_get(s["thumb_key"])
            full_url = storage.create_presigned_get(s["storage_key"])

        shots_by_segment.setdefault(s["segment_id"], []).append(
            DiaryScreenshotOut(
                id=s["id"],
                monitor_index=s["monitor_index"],
                width=s["width"],
                height=s["height"],
                captured_at=s["captured_at"],
                upload_status=s["upload_status"],
                thumb_url=thumb_url,
                full_url=full_url,
            )
        )

    results: list[DiarySegmentOut] = []
    for row in seg_rows:
        buckets = [MinuteBucket(**b) for b in row["minute_activity"]]
        results.append(
            DiarySegmentOut(
                id=row["id"],
                project_id=row["project_id"],
                project_name=row["project_name"],
                segment_start=row["segment_start"],
                memo=row["memo"] or "",
                active_app=row["active_app"],
                window_title=row["window_title"],
                duration_minutes=row["duration_minutes"],
                active_minutes=row["active_minutes"],
                minute_activity=buckets,
                status=row["status"],
                screenshots=shots_by_segment.get(row["id"], []),
            )
        )
    return results


@router.get("/summary", response_model=list[ReportSummaryRow])
def get_report_summary(
    start_date: date = Query(...),
    end_date: date = Query(...),
    user_id: UUID | None = Query(default=None),
    project_id: UUID | None = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    db: psycopg.Connection = Depends(get_db),
) -> list[ReportSummaryRow]:
    caller_role = _get_live_role(db, current_user.id)
    if user_id is not None and user_id != current_user.id and caller_role not in ("manager", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Manager or admin role required to view another user's report",
        )

    effective_user_id = (
        user_id
        if caller_role in ("manager", "admin")
        else current_user.id
    )

    range_start = datetime(start_date.year, start_date.month, start_date.day, tzinfo=timezone.utc)
    range_end = datetime(end_date.year, end_date.month, end_date.day, tzinfo=timezone.utc) + timedelta(days=1)

    query = """
        SELECT
            u.id AS user_id,
            u.full_name AS worker_name,
            u.email AS worker_email,
            p.id AS project_id,
            p.name AS project_name,
            COALESCE(u.hourly_rate, 0.00) AS hourly_rate,
            COUNT(t.id)::int AS blocks_count,
            COALESCE(SUM(t.duration_minutes), 0)::int AS logged_minutes,
            COALESCE(SUM(LEAST(t.active_minutes, t.duration_minutes)), 0)::int AS active_minutes
        FROM time_segments t
        JOIN users u ON u.id = t.user_id
        JOIN projects p ON p.id = t.project_id
        WHERE t.segment_start >= %s
          AND t.segment_start < %s
          AND t.status = 'valid'
    """
    params: list[object] = [range_start, range_end]

    if effective_user_id is not None:
        query += " AND t.user_id = %s"
        params.append(str(effective_user_id))

    if project_id is not None:
        query += " AND t.project_id = %s"
        params.append(str(project_id))

    query += """
        GROUP BY u.id, u.full_name, u.email, u.hourly_rate, p.id, p.name
        ORDER BY u.full_name ASC, p.name ASC
    """

    with db.cursor(row_factory=dict_row) as cur:
        cur.execute(query, params)
        rows = cur.fetchall()

    results: list[ReportSummaryRow] = []
    for r in rows:
        logged_mins = r["logged_minutes"]
        active_mins = min(r["active_minutes"], logged_mins)
        pct = min(100, round((active_mins / logged_mins) * 100)) if logged_mins > 0 else 0
        rate = Decimal(str(r["hourly_rate"] or "0.00"))
        billable = (Decimal(logged_mins) / Decimal(60) * rate).quantize(Decimal("0.01"))
        results.append(
            ReportSummaryRow(
                user_id=r["user_id"],
                worker_name=r["worker_name"],
                worker_email=r["worker_email"],
                project_id=r["project_id"],
                project_name=r["project_name"],
                hourly_rate=rate,
                blocks_count=r["blocks_count"],
                logged_minutes=logged_mins,
                active_minutes=active_mins,
                activity_percent=pct,
                billable_amount=billable,
            )
        )
    return results


@router.get("/export.csv")
def export_diary_csv(
    start_date: date = Query(...),
    end_date: date = Query(...),
    user_id: UUID | None = Query(default=None),
    project_id: UUID | None = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    db: psycopg.Connection = Depends(get_db),
) -> StreamingResponse:
    caller_role = _get_live_role(db, current_user.id)
    if user_id is not None and user_id != current_user.id and caller_role not in ("manager", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Manager or admin role required to export another user's diary",
        )

    effective_user_id = (
        user_id
        if caller_role in ("manager", "admin")
        else current_user.id
    )

    range_start = datetime(start_date.year, start_date.month, start_date.day, tzinfo=timezone.utc)
    range_end = datetime(end_date.year, end_date.month, end_date.day, tzinfo=timezone.utc) + timedelta(days=1)

    query = """
        SELECT
            t.segment_start,
            u.full_name AS worker_name,
            u.email AS worker_email,
            p.name AS project_name,
            COALESCE(u.hourly_rate, 0.00) AS hourly_rate,
            t.duration_minutes,
            LEAST(t.active_minutes, t.duration_minutes) AS active_minutes,
            t.active_app,
            t.window_title,
            t.memo
        FROM time_segments t
        JOIN users u ON u.id = t.user_id
        JOIN projects p ON p.id = t.project_id
        WHERE t.segment_start >= %s
          AND t.segment_start < %s
          AND t.status = 'valid'
    """
    params: list[object] = [range_start, range_end]

    if effective_user_id is not None:
        query += " AND t.user_id = %s"
        params.append(str(effective_user_id))

    if project_id is not None:
        query += " AND t.project_id = %s"
        params.append(str(project_id))

    query += " ORDER BY t.segment_start ASC"

    with db.cursor(row_factory=dict_row) as cur:
        cur.execute(query, params)
        rows = cur.fetchall()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Date (UTC)",
        "Block Start (UTC)",
        "Team Member",
        "Email",
        "Project",
        "Logged Minutes",
        "Active Minutes",
        "Employee Payrate",
        "Billable Amount",
        "Active App",
        "Window Title",
        "Memo",
    ])
    for r in rows:
        seg_dt: datetime = r["segment_start"]
        logged_mins = int(r["duration_minutes"] or 10)
        rate = Decimal(str(r["hourly_rate"] or "0.00"))
        billable = (Decimal(logged_mins) / Decimal(60) * rate).quantize(Decimal("0.01"))
        writer.writerow([
            seg_dt.date().isoformat(),
            seg_dt.strftime("%H:%M"),
            r["worker_name"],
            r["worker_email"],
            r["project_name"],
            logged_mins,
            r["active_minutes"],
            f"{rate:.2f}",
            f"{billable:.2f}",
            r["active_app"] or "",
            r["window_title"] or "",
            r["memo"] or "",
        ])

    buf.seek(0)
    filename = f"timesheet_{start_date.isoformat()}_to_{end_date.isoformat()}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
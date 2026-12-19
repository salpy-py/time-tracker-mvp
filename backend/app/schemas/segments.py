from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field


class MinuteBucket(BaseModel):
    m: int = Field(ge=0, le=9)
    keys: int = Field(ge=0)
    mouse: int = Field(ge=0)


class ScreenshotMetaIn(BaseModel):
    id: UUID
    monitor_index: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    file_size_bytes: int = Field(gt=0)
    captured_at: datetime


class SegmentSyncRequest(BaseModel):
    id: UUID
    session_id: UUID
    project_id: UUID
    segment_start: datetime
    memo: str = ""
    active_app: str | None = None
    window_title: str | None = None
    duration_minutes: int = Field(default=10, ge=1, le=10)
    active_minutes: int = Field(ge=0, le=10)
    minute_activity: list[MinuteBucket] = Field(min_length=10, max_length=10)
    client_created_at: datetime
    screenshots: list[ScreenshotMetaIn]


class ScreenshotUploadSlot(BaseModel):
    screenshot_id: UUID
    full_upload_url: str
    thumb_upload_url: str


class SegmentSyncResponse(BaseModel):
    segment_id: UUID
    clock_skew_seconds: int
    upload_slots: list[ScreenshotUploadSlot]


class SessionStartRequest(BaseModel):
    project_id: UUID
    device_name: str = "Desktop"
    os_platform: Literal["windows", "macos", "linux"] = "windows"
    app_version: str = "0.1.0"


class SessionOut(BaseModel):
    id: UUID
    project_id: UUID
    device_id: UUID
    started_at: datetime
    ended_at: datetime | None = None
    status: str


class DiaryScreenshotOut(BaseModel):
    id: UUID
    monitor_index: int
    width: int
    height: int
    captured_at: datetime
    upload_status: str
    thumb_url: str | None = None
    full_url: str | None = None


class DiarySegmentOut(BaseModel):
    id: UUID
    project_id: UUID
    project_name: str
    segment_start: datetime
    memo: str
    active_app: str | None
    window_title: str | None
    duration_minutes: int
    active_minutes: int
    minute_activity: list[MinuteBucket]
    status: str
    screenshots: list[DiaryScreenshotOut]
import json
import socket
from pathlib import Path
from typing import Any

import httpx

from src.config import detect_os_platform


class TrackerApiClient:
    def __init__(self, api_base_url: str, token_file: Path | None = None) -> None:
        self.api_base_url = api_base_url.rstrip("/")
        self.token_file = token_file
        self.access_token: str | None = None
        self.user: dict[str, Any] | None = None
        self._load_saved_token()

    def _load_saved_token(self) -> None:
        if self.token_file and self.token_file.exists():
            try:
                data = json.loads(self.token_file.read_text(encoding="utf-8"))
                self.access_token = data.get("access_token")
                self.user = data.get("user")
            except (OSError, json.JSONDecodeError):
                pass

    def _save_token(self) -> None:
        if not self.token_file:
            return
        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        self.token_file.write_text(
            json.dumps({"access_token": self.access_token, "user": self.user}),
            encoding="utf-8",
        )

    def _headers(self) -> dict[str, str]:
        if not self.access_token:
            raise RuntimeError("Not authenticated")
        return {"Authorization": f"Bearer {self.access_token}"}

    def login(self, email: str, password: str) -> dict[str, Any]:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                f"{self.api_base_url}/api/v1/auth/login",
                json={"email": email, "password": password},
            )
            resp.raise_for_status()
            data = resp.json()
            self.access_token = data["access_token"]
            self.user = data["user"]
            self._save_token()
            return data

    def list_projects(self) -> list[dict[str, Any]]:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(
                f"{self.api_base_url}/api/v1/projects",
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    def start_session(self, project_id: str, app_version: str = "0.1.0") -> dict[str, Any]:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                f"{self.api_base_url}/api/v1/sessions/start",
                json={
                    "project_id": project_id,
                    "device_name": socket.gethostname(),
                    "os_platform": detect_os_platform(),
                    "app_version": app_version,
                },
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    def stop_session(self, session_id: str) -> None:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                f"{self.api_base_url}/api/v1/sessions/{session_id}/stop",
                headers=self._headers(),
            )
            resp.raise_for_status()

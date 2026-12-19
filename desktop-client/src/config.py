import os
import platform
from dataclasses import dataclass
from pathlib import Path


def detect_os_platform() -> str:
    sys_name = platform.system().lower()
    if "windows" in sys_name:
        return "windows"
    if "darwin" in sys_name:
        return "macos"
    return "linux"


@dataclass(frozen=True)
class DesktopConfig:
    api_base_url: str = os.getenv("TRACKER_API_URL", "http://localhost:8000")
    block_minutes: int = int(os.getenv("TRACKER_BLOCK_MINUTES", "10"))
    idle_timeout_sec: int = int(os.getenv("TRACKER_IDLE_SECONDS", "300"))
    app_dir: Path = Path.home() / ".time_tracker"
    app_version: str = "0.1.0"

    @property
    def db_path(self) -> Path:
        return self.app_dir / "queue.db"

    @property
    def capture_dir(self) -> Path:
        return self.app_dir / "captures"

    @property
    def token_file(self) -> Path:
        return self.app_dir / "session_token.json"
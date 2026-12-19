import argparse
import logging
import time

from src.auth.api_auth import TrackerApiClient
from src.config import DesktopConfig
from src.storage.local_queue import CapturedImage, LocalQueue
from src.sync.uploader import SyncWorker
from src.tracker.input_monitor import ActivityMonitor
from src.tracker.scheduler import TrackingScheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def run_cli(
    config: DesktopConfig,
    email: str,
    password: str,
    memo: str,
    block_minutes: int,
    idle_timeout_sec: int,
) -> None:
    api = TrackerApiClient(config.api_base_url, config.token_file)
    api.login(email, password)
    projects = api.list_projects()
    if not projects:
        raise RuntimeError("No active projects found in backend.")

    project = projects[0]
    session = api.start_session(project["id"], config.app_version)
    queue = LocalQueue(config.db_path)
    monitor = ActivityMonitor()

    def on_shot(shots: list[CapturedImage]) -> None:
        print(f"[capture] Saved {len(shots)} monitor screenshot(s) at {shots[0].captured_at}")

    scheduler = TrackingScheduler(
        queue=queue,
        monitor=monitor,
        capture_dir=config.capture_dir,
        session_id=session["id"],
        project_id=project["id"],
        memo=memo,
        block_minutes=block_minutes,
        idle_timeout_sec=idle_timeout_sec,
        on_screenshot=on_shot,
        on_segment_queued=lambda sid, mins, dur: print(
            f"[queue] Segment {sid[:8]} queued ({mins}/{dur}m active)"
        ),
    )
    worker = SyncWorker(
        queue=queue,
        api_base_url=config.api_base_url,
        access_token=api.access_token or "",
        on_sync_event=lambda msg: print(f"[sync] {msg}"),
    )

    print(
        f"Tracking project '{project['name']}' "
        f"(block={block_minutes}m, idle={idle_timeout_sec}s). Press Ctrl+C to stop."
    )
    scheduler.start()
    worker.start()
    try:
        while True:
            time.sleep(5)
    except KeyboardInterrupt:
        print("\nStopping tracker...")
    finally:
        scheduler.stop()
        worker.stop()
        try:
            api.stop_session(session["id"])
        except Exception:
            pass


def main() -> None:
    config = DesktopConfig()
    parser = argparse.ArgumentParser(description="Time Tracker Desktop Client")
    parser.add_argument("--gui", action="store_true", help="Launch PySide6 system tray GUI")
    parser.add_argument("--cli", action="store_true", help="Launch headless CLI mode")
    parser.add_argument("--email", default="demo@tracker.local")
    parser.add_argument("--password", default="password123")
    parser.add_argument("--memo", default="Working on MVP")
    parser.add_argument("--block-minutes", type=int, default=config.block_minutes)
    parser.add_argument("--idle-seconds", type=int, default=config.idle_timeout_sec)
    args = parser.parse_args()

    if args.cli:
        run_cli(
            config,
            args.email,
            args.password,
            args.memo,
            args.block_minutes,
            args.idle_seconds,
        )
    else:
        from src.ui.tray_app import run_gui

        run_gui(config, args.block_minutes, args.idle_seconds)


if __name__ == "__main__":
    main()
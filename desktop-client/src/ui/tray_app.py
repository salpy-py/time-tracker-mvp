import sys
from datetime import datetime, timezone

from PySide6.QtCore import QTimer, Signal, QObject
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from src.auth.api_auth import TrackerApiClient
from src.config import DesktopConfig
from src.storage.local_queue import CapturedImage, LocalQueue
from src.sync.uploader import SyncWorker
from src.tracker.input_monitor import ActivityMonitor
from src.tracker.scheduler import TrackingScheduler


def make_dot_icon(color_hex: str) -> QIcon:
    pixmap = QPixmap(32, 32)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(color_hex))
    painter.setPen(QColor("#ffffff"))
    painter.drawEllipse(4, 4, 24, 24)
    painter.end()
    return QIcon(pixmap)


class UiSignals(QObject):
    screenshot_taken = Signal(str)
    status_updated = Signal(str)
    idle_detected = Signal(object, int)


class TrackerMainWindow(QMainWindow):
    def __init__(
        self,
        config: DesktopConfig,
        block_minutes: int,
        idle_timeout_sec: int,
    ) -> None:
        super().__init__()
        self.config = config
        self.block_minutes = block_minutes
        self.idle_timeout_sec = idle_timeout_sec
        self.api = TrackerApiClient(config.api_base_url, config.token_file)
        self.queue = LocalQueue(config.db_path)
        self.monitor = ActivityMonitor()
        self.scheduler: TrackingScheduler | None = None
        self.sync_worker: SyncWorker | None = None
        self.current_session_id: str | None = None
        self.started_at: datetime | None = None
        self.paused_at: datetime | None = None
        self.paused_total_sec: int = 0
        self.projects: list[dict] = []

        self.signals = UiSignals()
        self.signals.screenshot_taken.connect(self._show_capture_toast)
        self.signals.status_updated.connect(self._set_status)
        self.signals.idle_detected.connect(self._handle_idle_prompt)

        self.setWindowTitle("Time Tracker MVP")
        self.setMinimumWidth(380)
        self._build_ui()
        self._build_tray()

        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self._update_elapsed_label)
        self.clock_timer.start(1000)

    def _build_ui(self) -> None:
        container = QWidget()
        layout = QVBoxLayout(container)

        login_form = QFormLayout()
        self.email_input = QLineEdit("demo@tracker.local")
        self.password_input = QLineEdit("password123")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.login_btn = QPushButton("Sign In")
        self.login_btn.clicked.connect(self._handle_login)

        login_form.addRow("Email:", self.email_input)
        login_form.addRow("Password:", self.password_input)
        layout.addLayout(login_form)
        layout.addWidget(self.login_btn)

        track_form = QFormLayout()
        self.project_combo = QComboBox()
        self.memo_input = QLineEdit()
        self.memo_input.setPlaceholderText("What are you working on?")
        track_form.addRow("Project:", self.project_combo)
        track_form.addRow("Memo:", self.memo_input)
        layout.addLayout(track_form)

        self.timer_label = QLabel("00:00:00")
        self.timer_label.setStyleSheet("font-size: 28px; font-weight: bold; padding: 8px 0;")
        layout.addWidget(self.timer_label)

        btn_row = QHBoxLayout()
        self.toggle_btn = QPushButton("Start Tracking")
        self.toggle_btn.setEnabled(False)
        self.toggle_btn.clicked.connect(self._toggle_tracking)
        btn_row.addWidget(self.toggle_btn)
        layout.addLayout(btn_row)

        self.status_label = QLabel("Sign in to start tracking.")
        self.status_label.setStyleSheet("color: #555;")
        layout.addWidget(self.status_label)

        self.setCentralWidget(container)

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(make_dot_icon("#6b7280"), self)
        menu = QMenu()

        show_action = QAction("Open Tracker", self)
        show_action.triggered.connect(self.showNormal)
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self._quit_app)

        menu.addAction(show_action)
        menu.addSeparator()
        menu.addAction(quit_action)

        self.tray.setContextMenu(menu)
        self.tray.setToolTip("Time Tracker MVP (Idle)")
        self.tray.show()

    def _handle_login(self) -> None:
        try:
            self.api.login(self.email_input.text().strip(), self.password_input.text())
            self.projects = self.api.list_projects()
            self.project_combo.clear()
            for proj in self.projects:
                self.project_combo.addItem(proj["name"], proj["id"])
            self.toggle_btn.setEnabled(bool(self.projects))
            self._set_status(
                f"Signed in as {self.api.user['email']} | "
                f"Block: {self.block_minutes}m | Idle: {self.idle_timeout_sec}s"
            )

            if self.sync_worker:
                self.sync_worker.stop()
            self.sync_worker = SyncWorker(
                queue=self.queue,
                api_base_url=self.config.api_base_url,
                access_token=self.api.access_token or "",
                on_sync_event=lambda msg: self.signals.status_updated.emit(msg),
            )
            self.sync_worker.start()
        except Exception as exc:
            QMessageBox.critical(self, "Login Failed", str(exc))

    def _toggle_tracking(self) -> None:
        if self.scheduler is None:
            project_id = self.project_combo.currentData()
            if not project_id:
                return
            try:
                session = self.api.start_session(project_id, self.config.app_version)
                self.current_session_id = session["id"]
            except Exception as exc:
                QMessageBox.critical(self, "Session Error", str(exc))
                return

            self.scheduler = TrackingScheduler(
                queue=self.queue,
                monitor=self.monitor,
                capture_dir=self.config.capture_dir,
                session_id=self.current_session_id,
                project_id=project_id,
                memo=self.memo_input.text().strip(),
                block_minutes=self.block_minutes,
                idle_timeout_sec=self.idle_timeout_sec,
                on_screenshot=self._on_screenshot,
                on_segment_queued=lambda _sid, mins, dur: self.signals.status_updated.emit(
                    f"Queued segment ({mins}/{dur}m active). Pending sync: {self.queue.count_queued()}"
                ),
                on_idle_detected=lambda started, mins: self.signals.idle_detected.emit(
                    started, mins
                ),
            )
            self.scheduler.start()
            self.started_at = datetime.now(timezone.utc)
            self.paused_at = None
            self.paused_total_sec = 0
            self.toggle_btn.setText("Stop Tracking")
            self.tray.setIcon(make_dot_icon("#16a34a"))
            self.tray.setToolTip("Time Tracker MVP (Recording)")
            self._set_status("Tracking active...")
        else:
            self._stop_tracking()

    def _stop_tracking(self) -> None:
        if self.scheduler:
            self.scheduler.stop()
            self.scheduler = None
        if self.current_session_id:
            try:
                self.api.stop_session(self.current_session_id)
            except Exception:
                pass
            self.current_session_id = None
        self.started_at = None
        self.paused_at = None
        self.paused_total_sec = 0
        self.toggle_btn.setText("Start Tracking")
        self.timer_label.setText("00:00:00")
        self.tray.setIcon(make_dot_icon("#6b7280"))
        self.tray.setToolTip("Time Tracker MVP (Idle)")
        self._set_status("Tracking stopped.")

    def _handle_idle_prompt(self, idle_started_at: datetime, _idle_minutes: int) -> None:
        if not self.scheduler:
            return

        self.paused_at = idle_started_at
        local_time_str = idle_started_at.astimezone().strftime("%I:%M %p")
        self.tray.setIcon(make_dot_icon("#f59e0b"))
        self.tray.setToolTip("Time Tracker MVP (Paused - Idle)")
        self._set_status(f"Auto-paused due to inactivity since {local_time_str}.")

        self.showNormal()
        self.raise_()
        self.activateWindow()

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Inactivity Detected")
        box.setText(f"No keyboard or mouse activity was detected since {local_time_str}.")
        box.setInformativeText(
            "Do you want to discard the idle period and resume fresh, or keep it "
            "(for example, an offline call or reading)?"
        )
        discard_btn = box.addButton("Discard Idle Time", QMessageBox.ButtonRole.AcceptRole)
        keep_btn = box.addButton("Keep Idle Time", QMessageBox.ButtonRole.ActionRole)
        box.setDefaultButton(discard_btn)
        box.exec()

        if not self.scheduler:
            return

        now = datetime.now(timezone.utc)
        if box.clickedButton() == keep_btn:
            self.paused_at = None
            self.scheduler.resolve_idle(
                keep_time=True,
                updated_memo=self.memo_input.text().strip(),
            )
            self._set_status("Kept idle time — tracking resumed.")
        else:
            if self.paused_at:
                self.paused_total_sec += max(
                    0, int((now - self.paused_at).total_seconds())
                )
            self.paused_at = None
            self.scheduler.resolve_idle(keep_time=False)
            self._set_status("Discarded idle time — tracking resumed.")

        self.tray.setIcon(make_dot_icon("#16a34a"))
        self.tray.setToolTip("Time Tracker MVP (Recording)")

    def _on_screenshot(self, shots: list[CapturedImage]) -> None:
        self.signals.screenshot_taken.emit(f"Captured {len(shots)} monitor screenshot(s).")

    def _show_capture_toast(self, message: str) -> None:
        self.tray.showMessage(
            "Screenshot Captured",
            message,
            QSystemTrayIcon.MessageIcon.Information,
            3000,
        )

    def _set_status(self, text: str) -> None:
        self.status_label.setText(text)

    def _update_elapsed_label(self) -> None:
        if not self.started_at:
            return
        ref_now = self.paused_at or datetime.now(timezone.utc)
        delta = max(
            0,
            int((ref_now - self.started_at).total_seconds()) - self.paused_total_sec,
        )
        hrs, rem = divmod(delta, 3600)
        mins, secs = divmod(rem, 60)
        self.timer_label.setText(f"{hrs:02d}:{mins:02d}:{secs:02d}")

    def _quit_app(self) -> None:
        self._stop_tracking()
        if self.sync_worker:
            self.sync_worker.stop()
        QApplication.quit()


def run_gui(config: DesktopConfig, block_minutes: int, idle_timeout_sec: int) -> None:
    app = QApplication(sys.argv)
    window = TrackerMainWindow(config, block_minutes, idle_timeout_sec)
    window.show()
    sys.exit(app.exec())
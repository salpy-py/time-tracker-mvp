import os
import sys
import threading
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from PySide6.QtCore import QObject, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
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

DASHBOARD_URL = os.getenv("TRACKER_DASHBOARD_URL", "http://localhost:3000").rstrip("/")
WINDOW_WIDTH = 440

BASE_STYLESHEET = """
QMainWindow {
    background-color: #F4F6F9;
}
QWidget#loginPage, QWidget#trackerPage, QWidget#trackerBody {
    background-color: #F4F6F9;
    color: #0F172A;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}
QWidget#topBar, QWidget#footerBar {
    background-color: #FFFFFF;
}
QScrollArea#trackerScroll {
    background-color: #F4F6F9;
    border: none;
}
QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 4px 1px 4px 0px;
}
QScrollBar::handle:vertical {
    background: #CBD5E1;
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #94A3B8;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QLabel {
    background: transparent;
    border: none;
    color: #0F172A;
    font-family: "Segoe UI", "Inter", sans-serif;
}
QFrame#card {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
}
QLineEdit {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 7px;
    padding: 0px 12px;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
    selection-background-color: #E0E7FF;
    selection-color: #1E1B4B;
}
QLineEdit:hover {
    border: 1px solid #94A3B8;
}
QLineEdit:focus {
    border: 1px solid #4338CA;
}
QLineEdit:disabled {
    background-color: #F8FAFC;
    color: #64748B;
}
QComboBox {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 7px;
    padding: 0px 34px 0px 12px;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}
QComboBox:hover {
    border: 1px solid #94A3B8;
}
QComboBox:focus, QComboBox:on {
    border: 1px solid #4338CA;
}
QComboBox:disabled {
    background-color: #F8FAFC;
    color: #64748B;
}
QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 4px;
    outline: 0px;
    selection-background-color: #EEF2FF;
    selection-color: #312E81;
}
QPushButton#primaryBtn {
    background-color: #4338CA;
    color: #FFFFFF;
    border: none;
    border-radius: 7px;
    padding: 0px 18px;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#primaryBtn:hover {
    background-color: #3730A3;
}
QPushButton#primaryBtn:pressed {
    background-color: #312E81;
}
QPushButton#primaryBtn:disabled {
    background-color: #CBD5E1;
    color: #64748B;
}
QPushButton#stopBtn {
    background-color: #BE123C;
    color: #FFFFFF;
    border: none;
    border-radius: 7px;
    padding: 0px 18px;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#stopBtn:hover {
    background-color: #9F1239;
}
QPushButton#stopBtn:pressed {
    background-color: #881337;
}
QPushButton#ghostBtn {
    background-color: #FFFFFF;
    color: #334155;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 0px 12px;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 12px;
    font-weight: 500;
}
QPushButton#ghostBtn:hover {
    background-color: #F8FAFC;
    border: 1px solid #94A3B8;
    color: #0F172A;
}
QPushButton#ghostBtn:pressed {
    background-color: #F1F5F9;
}
QPushButton#linkBtn {
    background-color: transparent;
    color: #4338CA;
    border: none;
    padding: 0px 4px;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#linkBtn:hover {
    color: #312E81;
    text-decoration: underline;
}
QProgressBar#activityBar {
    background-color: #E2E8F0;
    border: none;
    border-radius: 2px;
}
QProgressBar#activityBar::chunk {
    background-color: #4338CA;
    border-radius: 2px;
}
QMenu {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    padding: 4px;
}
QMenu::item {
    padding: 6px 20px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #EEF2FF;
    color: #312E81;
}
QMenu::separator {
    height: 1px;
    background: #E2E8F0;
    margin: 4px 6px;
}
"""

COMBO_ARROW_QSS = """
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 30px;
    border: none;
    background: transparent;
}
QComboBox::down-arrow {
    image: url("__CHEVRON_URL__");
    width: 14px;
    height: 14px;
}
"""


def make_font(
    pixel_size: int,
    weight: QFont.Weight = QFont.Weight.Normal,
    tabular_nums: bool = False,
    family: str = "Segoe UI",
) -> QFont:
    font = QFont(family)
    font.setPixelSize(pixel_size)
    font.setWeight(weight)
    if tabular_nums and hasattr(font, "setFeature") and hasattr(QFont, "Tag"):
        try:
            tag = QFont.Tag.fromString("tnum")
            if tag is not None:
                font.setFeature(tag, 1)
        except Exception:
            pass
    return font


def make_label(
    text: str,
    pixel_size: int = 12,
    weight: QFont.Weight = QFont.Weight.Normal,
    color_hex: str = "#0F172A",
    extra_height: int = 4,
    tabular_nums: bool = False,
    letter_spacing: float = 0.0,
) -> QLabel:
    lbl = QLabel(text)
    font = make_font(pixel_size, weight, tabular_nums=tabular_nums)
    if letter_spacing:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, letter_spacing)
    lbl.setFont(font)
    lbl.setFixedHeight(QFontMetrics(font).height() + extra_height)
    lbl.setStyleSheet(f"color: {color_hex}; background: transparent; border: none;")
    return lbl


class ElidingLabel(QLabel):
    """Single-line label that truncates gracefully with ellipsis when space is tight."""

    def __init__(
        self,
        text: str = "",
        pixel_size: int = 12,
        weight: QFont.Weight = QFont.Weight.Normal,
        color_hex: str = "#0F172A",
        extra_height: int = 4,
    ) -> None:
        super().__init__()
        self._full_text = text
        font = make_font(pixel_size, weight)
        self.setFont(font)
        self.setFixedHeight(QFontMetrics(font).height() + extra_height)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(f"color: {color_hex}; background: transparent; border: none;")
        self.setText(text)

    def setText(self, text: str) -> None:  # type: ignore[override]
        self._full_text = text
        self.setToolTip(text)
        self._update_elided()

    def text(self) -> str:
        return self._full_text

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._update_elided()

    def _update_elided(self) -> None:
        width = self.contentsRect().width()
        if width <= 4:
            super().setText(self._full_text)
            return
        fm = QFontMetrics(self.font())
        super().setText(fm.elidedText(self._full_text, Qt.TextElideMode.ElideRight, width))


def apply_light_palette(app: QApplication) -> None:
    """Force a readable light palette so Windows Dark Mode does not darken popups."""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#F4F6F9"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#0F172A"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#F8FAFC"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#0F172A"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#0F172A"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#0F172A"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#EEF2FF"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#312E81"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#94A3B8"))
    app.setPalette(palette)


def build_stylesheet(app_dir: Path) -> str:
    """Generate a crisp chevron PNG for QComboBox and return the complete QSS."""
    chevron_path = app_dir / "ui_assets" / "chevron_down.png"
    try:
        chevron_path.parent.mkdir(parents=True, exist_ok=True)
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor("#475569"), 2.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPolyline(
            QPolygonF([QPointF(8, 12.5), QPointF(16, 20.5), QPointF(24, 12.5)])
        )
        painter.end()
        if pixmap.save(str(chevron_path), "PNG"):
            return BASE_STYLESHEET + COMBO_ARROW_QSS.replace(
                "__CHEVRON_URL__", chevron_path.as_posix()
            )
    except Exception:
        pass
    return BASE_STYLESHEET


def make_app_pixmap(size: int = 64) -> QPixmap:
    """Minimal geometric clock mark on a deep slate rounded square."""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    painter.setBrush(QColor("#0F172A"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(2, 2, 60, 60, 14, 14)

    ring_pen = QPen(QColor("#818CF8"), 4.2)
    ring_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(ring_pen)
    painter.drawArc(15, 15, 34, 34, 60 * 16, 290 * 16)

    hand_pen = QPen(QColor("#FFFFFF"), 3.6)
    hand_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(hand_pen)
    painter.drawLine(32, 32, 32, 22)
    painter.drawLine(32, 32, 41, 36)

    painter.setBrush(QColor("#FFFFFF"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(29, 29, 6, 6)
    painter.end()

    if size != 64:
        return pixmap.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    return pixmap


def make_dot_icon(color_hex: str) -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(color_hex))
    painter.setPen(QPen(QColor("#FFFFFF"), 5))
    painter.drawEllipse(10, 10, 44, 44)
    painter.end()
    return QIcon(pixmap)


def make_divider(orientation: str = "horizontal", color_hex: str = "#E2E8F0") -> QWidget:
    line = QWidget()
    if orientation == "vertical":
        line.setFixedWidth(1)
        line.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
    else:
        line.setFixedHeight(1)
        line.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    line.setStyleSheet(f"background-color: {color_hex}; border: none;")
    return line


def format_duration(total_minutes: int) -> str:
    hrs, mins = divmod(max(0, int(total_minutes)), 60)
    return f"{hrs}h {mins:02d}m"


def make_initials(full_name: str, email: str) -> str:
    source = (full_name or email or "U").strip()
    parts = [p for p in source.split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[-1][0]).upper()
    return source[:2].upper()


def set_pill(label: QLabel, text: str, bg_hex: str, fg_hex: str) -> None:
    font = make_font(11, QFont.Weight.DemiBold)
    label.setFont(font)
    label.setText(text)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setFixedHeight(22)
    label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    label.setStyleSheet(
        f"background-color: {bg_hex}; color: {fg_hex}; "
        "border-radius: 11px; padding: 0px 10px;"
    )


def configure_combo_popup(combo: QComboBox) -> None:
    """Attach an explicitly styled QListView so dropdown items stay readable."""
    popup_view = QListView(combo)
    popup_view.setUniformItemSizes(True)
    popup_view.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
    popup_palette = popup_view.palette()
    popup_palette.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
    popup_palette.setColor(QPalette.ColorRole.Text, QColor("#0F172A"))
    popup_palette.setColor(QPalette.ColorRole.Highlight, QColor("#EEF2FF"))
    popup_palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#312E81"))
    popup_view.setPalette(popup_palette)
    popup_view.setStyleSheet(
        """
        QListView {
            background-color: #FFFFFF;
            color: #0F172A;
            border: 1px solid #CBD5E1;
            outline: 0px;
            padding: 4px;
            font-family: "Segoe UI", "Inter", sans-serif;
            font-size: 13px;
        }
        QListView::item {
            min-height: 32px;
            padding: 4px 10px;
            color: #0F172A;
            background-color: #FFFFFF;
            border-radius: 4px;
        }
        QListView::item:hover {
            background-color: #F1F5F9;
            color: #0F172A;
        }
        QListView::item:selected {
            background-color: #EEF2FF;
            color: #312E81;
        }
        """
    )
    combo.setView(popup_view)
    combo.setMaxVisibleItems(8)
    combo.setSizeAdjustPolicy(
        QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
    )
    combo.setMinimumContentsLength(10)


class UiSignals(QObject):
    screenshot_taken = Signal(str)
    status_updated = Signal(str)
    sync_finished = Signal(str)
    idle_detected = Signal(object, int)
    login_succeeded = Signal(list)
    login_failed = Signal(str)
    stats_updated = Signal(dict)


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
        self._did_initial_fit = False

        self.signals = UiSignals()
        self.signals.screenshot_taken.connect(self._show_capture_toast)
        self.signals.status_updated.connect(self._set_status)
        self.signals.sync_finished.connect(self._on_sync_finished)
        self.signals.idle_detected.connect(self._handle_idle_prompt)
        self.signals.login_succeeded.connect(self._on_login_succeeded)
        self.signals.login_failed.connect(self._on_login_failed)
        self.signals.stats_updated.connect(self._apply_stats)

        # Compact utility window: disable Maximize button and drag-resize (Upwork-style)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.CustomizeWindowHint
            | Qt.WindowType.WindowTitleHint
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setWindowTitle("Time Tracker")
        self.setWindowIcon(QIcon(make_app_pixmap(64)))
        self.setStyleSheet(build_stylesheet(config.app_dir))

        self._build_ui()
        self._build_tray()
        self._fit_window_to_page()

        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self._update_elapsed_label)
        self.clock_timer.start(1000)

        self.stats_timer = QTimer(self)
        self.stats_timer.timeout.connect(self._refresh_stats_async)
        self.stats_timer.start(60_000)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._did_initial_fit:
            self._did_initial_fit = True
            self._fit_window_to_page()

    def _fit_window_to_page(self) -> None:
        """Lock window width & fit exact natural height, capped to screen height."""
        screen = self.screen() or QApplication.primaryScreen()
        avail_h = (screen.availableGeometry().height() - 48) if screen else 720

        idx = self.stack.currentIndex()
        if idx == 0:
            self.login_page.setFixedWidth(WINDOW_WIDTH)
            self.login_page.layout().activate()
            desired_h = max(440, self.login_page.sizeHint().height())
            self.setFixedSize(WINDOW_WIDTH, min(desired_h, avail_h))
        else:
            self.tracker_body.setFixedWidth(WINDOW_WIDTH)
            self.tracker_body.layout().activate()
            body_h = self.tracker_body.sizeHint().height()
            desired_h = 56 + 1 + body_h + 1 + 42
            if desired_h > avail_h:
                self.tracker_scroll.setVerticalScrollBarPolicy(
                    Qt.ScrollBarPolicy.ScrollBarAsNeeded
                )
                self.tracker_body.setFixedWidth(WINDOW_WIDTH - 8)
                self.setFixedSize(WINDOW_WIDTH, avail_h)
            else:
                self.tracker_scroll.setVerticalScrollBarPolicy(
                    Qt.ScrollBarPolicy.ScrollBarAlwaysOff
                )
                self.setFixedSize(WINDOW_WIDTH, desired_h)

    def _build_ui(self) -> None:
        self.stack = QStackedWidget()
        self.login_page = self._build_login_page()
        self.tracker_page = self._build_tracker_page()
        self.stack.addWidget(self.login_page)
        self.stack.addWidget(self.tracker_page)
        self.setCentralWidget(self.stack)

    # ------------------------------------------------------------------
    # Page 0: Sign-In Screen
    # ------------------------------------------------------------------
    def _build_login_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("loginPage")
        page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        outer = QVBoxLayout(page)
        outer.setContentsMargins(24, 34, 24, 28)
        outer.setSpacing(18)

        # Brand mark + heading
        brand_row = QHBoxLayout()
        brand_row.setSpacing(12)
        brand_row.addStretch(1)

        mark = QLabel()
        mark.setPixmap(make_app_pixmap(40))
        mark.setFixedSize(40, 40)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = make_label("Time Tracker", 20, QFont.Weight.Bold, "#0F172A", extra_height=2)
        subtitle = make_label("Desktop activity agent", 12, QFont.Weight.Normal, "#64748B", extra_height=2)
        title_col.addWidget(title)
        title_col.addWidget(subtitle)

        brand_row.addWidget(mark)
        brand_row.addLayout(title_col)
        brand_row.addStretch(1)
        outer.addLayout(brand_row)

        # Sign-in card
        card = QFrame()
        card.setObjectName("card")
        form = QVBoxLayout(card)
        form.setContentsMargins(22, 22, 22, 22)
        form.setSpacing(14)

        head_col = QVBoxLayout()
        head_col.setSpacing(3)
        head_col.addWidget(make_label("Sign in to your workspace", 15, QFont.Weight.DemiBold, "#0F172A"))
        head_col.addWidget(make_label("Use your organization email and password.", 12, QFont.Weight.Normal, "#64748B"))
        form.addLayout(head_col)

        email_block = QVBoxLayout()
        email_block.setSpacing(6)
        email_block.addWidget(make_label("Email address", 12, QFont.Weight.DemiBold, "#334155"))
        self.email_input = QLineEdit("demo@tracker.local")
        self.email_input.setFont(make_font(13))
        self.email_input.setPlaceholderText("name@company.com")
        self.email_input.setFixedHeight(38)
        self.email_input.returnPressed.connect(self._handle_login)
        email_block.addWidget(self.email_input)
        form.addLayout(email_block)

        pw_block = QVBoxLayout()
        pw_block.setSpacing(6)
        pw_header = QHBoxLayout()
        pw_header.setContentsMargins(0, 0, 0, 0)
        pw_header.addWidget(make_label("Password", 12, QFont.Weight.DemiBold, "#334155"))
        pw_header.addStretch(1)
        self.show_pw_btn = QPushButton("Show")
        self.show_pw_btn.setObjectName("linkBtn")
        self.show_pw_btn.setFixedHeight(20)
        self.show_pw_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.show_pw_btn.clicked.connect(self._toggle_password_visibility)
        pw_header.addWidget(self.show_pw_btn)
        pw_block.addLayout(pw_header)

        self.password_input = QLineEdit("password123")
        self.password_input.setFont(make_font(13))
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.setPlaceholderText("Enter your password")
        self.password_input.setFixedHeight(38)
        self.password_input.returnPressed.connect(self._handle_login)
        pw_block.addWidget(self.password_input)
        form.addLayout(pw_block)

        self.login_error_label = QLabel("")
        self.login_error_label.setFont(make_font(12))
        self.login_error_label.setWordWrap(True)
        self.login_error_label.setStyleSheet(
            "background-color: #FEF2F2; color: #991B1B; border: 1px solid #FECACA; "
            "border-radius: 6px; padding: 8px 10px;"
        )
        self.login_error_label.hide()
        form.addWidget(self.login_error_label)

        self.login_btn = QPushButton("Sign In")
        self.login_btn.setObjectName("primaryBtn")
        self.login_btn.setFixedHeight(42)
        self.login_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.login_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.login_btn.clicked.connect(self._handle_login)
        form.addWidget(self.login_btn)

        outer.addWidget(card)

        server_lbl = ElidingLabel(
            f"Connected endpoint  ·  {self.config.api_base_url}",
            pixel_size=11,
            color_hex="#94A3B8",
        )
        server_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(server_lbl)
        return page

    # ------------------------------------------------------------------
    # Page 1: Signed-In Desktop Workspace
    # ------------------------------------------------------------------
    def _build_tracker_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("trackerPage")
        page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 1. Fixed Top Account Bar (56px)
        top_bar = QWidget()
        top_bar.setObjectName("topBar")
        top_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        top_bar.setFixedHeight(56)
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setContentsMargins(16, 8, 16, 8)
        tb_layout.setSpacing(10)

        app_mark = QLabel()
        app_mark.setPixmap(make_app_pixmap(28))
        app_mark.setFixedSize(28, 28)

        self.avatar_label = QLabel("U")
        self.avatar_label.setFont(make_font(11, QFont.Weight.Bold))
        self.avatar_label.setFixedSize(32, 32)
        self.avatar_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar_label.setStyleSheet(
            "background-color: #EEF2FF; color: #3730A3; border: 1px solid #C7D2FE; "
            "border-radius: 16px;"
        )

        user_col = QVBoxLayout()
        user_col.setSpacing(1)
        name_row = QHBoxLayout()
        name_row.setContentsMargins(0, 0, 0, 0)
        name_row.setSpacing(6)
        self.user_name_label = ElidingLabel("User", 13, QFont.Weight.DemiBold, "#0F172A", extra_height=2)
        self.signed_in_pill = QLabel()
        set_pill(self.signed_in_pill, "● Signed in", "#ECFDF5", "#047857")
        name_row.addWidget(self.user_name_label, 1)
        name_row.addWidget(self.signed_in_pill)

        self.user_meta_label = ElidingLabel("", 11, QFont.Weight.Normal, "#64748B", extra_height=2)
        user_col.addLayout(name_row)
        user_col.addWidget(self.user_meta_label)

        self.sign_out_btn = QPushButton("Sign Out")
        self.sign_out_btn.setObjectName("ghostBtn")
        self.sign_out_btn.setFixedHeight(30)
        self.sign_out_btn.setMinimumWidth(72)
        self.sign_out_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sign_out_btn.clicked.connect(self._handle_sign_out)

        tb_layout.addWidget(app_mark)
        tb_layout.addWidget(self.avatar_label)
        tb_layout.addLayout(user_col, 1)
        tb_layout.addWidget(self.sign_out_btn)

        root.addWidget(top_bar)
        root.addWidget(make_divider("horizontal"))

        # 2. Scroll-safe Body Container (never scrolls on standard displays)
        self.tracker_scroll = QScrollArea()
        self.tracker_scroll.setObjectName("trackerScroll")
        self.tracker_scroll.setWidgetResizable(True)
        self.tracker_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.tracker_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tracker_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.tracker_body = QWidget()
        self.tracker_body.setObjectName("trackerBody")
        self.tracker_body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        body = QVBoxLayout(self.tracker_body)
        body.setContentsMargins(16, 14, 16, 12)
        body.setSpacing(12)

        # Primary Session Card
        session_card = QFrame()
        session_card.setObjectName("card")
        sess_layout = QVBoxLayout(session_card)
        sess_layout.setContentsMargins(18, 14, 18, 16)
        sess_layout.setSpacing(11)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        self.tracking_pill = QLabel()
        set_pill(self.tracking_pill, "● Ready", "#F1F5F9", "#475569")

        idle_text = (
            f"{self.idle_timeout_sec // 60}m"
            if self.idle_timeout_sec % 60 == 0
            else f"{self.idle_timeout_sec}s"
        )
        interval_meta = make_label(
            f"{self.block_minutes}m intervals  ·  Idle {idle_text}",
            11,
            QFont.Weight.Normal,
            "#64748B",
        )
        top_row.addWidget(self.tracking_pill)
        top_row.addStretch(1)
        top_row.addWidget(interval_meta)
        sess_layout.addLayout(top_row)

        # Timer + subtitle grouped with explicit positive spacing
        timer_block = QVBoxLayout()
        timer_block.setContentsMargins(0, 2, 0, 0)
        timer_block.setSpacing(4)
        self.timer_label = make_label(
            "00:00:00",
            pixel_size=34,
            weight=QFont.Weight.DemiBold,
            color_hex="#0F172A",
            extra_height=4,
            tabular_nums=True,
        )
        self.timer_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.session_sub_label = ElidingLabel(
            "No active session running",
            pixel_size=12,
            color_hex="#64748B",
            extra_height=4,
        )
        timer_block.addWidget(self.timer_label)
        timer_block.addWidget(self.session_sub_label)
        sess_layout.addLayout(timer_block)

        sess_layout.addWidget(make_divider("horizontal", "#EEF2F6"))

        # Project field block
        project_block = QVBoxLayout()
        project_block.setContentsMargins(0, 0, 0, 0)
        project_block.setSpacing(5)
        project_block.addWidget(make_label("Project", 12, QFont.Weight.DemiBold, "#334155", extra_height=2))
        self.project_combo = QComboBox()
        self.project_combo.setFont(make_font(13))
        self.project_combo.setFixedHeight(38)
        self.project_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        configure_combo_popup(self.project_combo)
        project_block.addWidget(self.project_combo)
        sess_layout.addLayout(project_block)

        # Task note field block
        memo_block = QVBoxLayout()
        memo_block.setContentsMargins(0, 0, 0, 0)
        memo_block.setSpacing(5)
        memo_block.addWidget(make_label("Task note", 12, QFont.Weight.DemiBold, "#334155", extra_height=2))
        self.memo_input = QLineEdit()
        self.memo_input.setFont(make_font(13))
        self.memo_input.setFixedHeight(38)
        self.memo_input.setPlaceholderText("Briefly describe what you are working on")
        self.memo_input.textChanged.connect(self._on_memo_changed)
        memo_block.addWidget(self.memo_input)
        sess_layout.addLayout(memo_block)

        # Primary action button
        btn_wrap = QVBoxLayout()
        btn_wrap.setContentsMargins(0, 4, 0, 0)
        self.toggle_btn = QPushButton("Start Tracking")
        self.toggle_btn.setObjectName("primaryBtn")
        self.toggle_btn.setFixedHeight(42)
        self.toggle_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.clicked.connect(self._toggle_tracking)
        btn_wrap.addWidget(self.toggle_btn)
        sess_layout.addLayout(btn_wrap)

        body.addWidget(session_card)

        # Activity Overview Card (Today | This Week)
        overview_card = QFrame()
        overview_card.setObjectName("card")
        ov_layout = QVBoxLayout(overview_card)
        ov_layout.setContentsMargins(18, 12, 18, 14)
        ov_layout.setSpacing(10)

        ov_header = QHBoxLayout()
        ov_header.setContentsMargins(0, 0, 0, 0)
        ov_title = make_label(
            "ACTIVITY OVERVIEW",
            11,
            QFont.Weight.Bold,
            "#475569",
            extra_height=2,
            letter_spacing=0.6,
        )
        utc_tag = make_label("UTC", 11, QFont.Weight.Normal, "#94A3B8", extra_height=2)

        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setObjectName("ghostBtn")
        self.refresh_btn.setFixedHeight(26)
        self.refresh_btn.setMinimumWidth(64)
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.clicked.connect(self._refresh_stats_async)

        ov_header.addWidget(ov_title)
        ov_header.addSpacing(6)
        ov_header.addWidget(utc_tag)
        ov_header.addStretch(1)
        ov_header.addWidget(self.refresh_btn)
        ov_layout.addLayout(ov_header)
        ov_layout.addWidget(make_divider("horizontal", "#EEF2F6"))

        metrics_row = QHBoxLayout()
        metrics_row.setContentsMargins(0, 0, 0, 0)
        metrics_row.setSpacing(16)

        today_col, self.today_widgets = self._make_metric_column("Today", "UTC date")
        week_col, self.week_widgets = self._make_metric_column("This Week", "Mon–Sun")

        metrics_row.addLayout(today_col, 1)
        metrics_row.addWidget(make_divider("vertical", "#EEF2F6"))
        metrics_row.addLayout(week_col, 1)
        ov_layout.addLayout(metrics_row)

        body.addWidget(overview_card)

        self.tracker_scroll.setWidget(self.tracker_body)
        root.addWidget(self.tracker_scroll, 1)

        # 3. Fixed Bottom Status & Dashboard Bar (42px)
        root.addWidget(make_divider("horizontal"))
        footer_bar = QWidget()
        footer_bar.setObjectName("footerBar")
        footer_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        footer_bar.setFixedHeight(42)
        ft_layout = QHBoxLayout(footer_bar)
        ft_layout.setContentsMargins(16, 4, 14, 4)
        ft_layout.setSpacing(8)

        self.sync_dot = QLabel("●")
        self.sync_dot.setFont(make_font(9))
        self.sync_dot.setFixedWidth(12)
        self.sync_dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sync_dot.setStyleSheet("color: #94A3B8; background: transparent; border: none;")

        self.status_label = ElidingLabel("Ready to track.", 12, QFont.Weight.Normal, "#475569", extra_height=2)

        self.diary_btn = QPushButton("Open Dashboard ↗")
        self.diary_btn.setObjectName("linkBtn")
        self.diary_btn.setFixedHeight(26)
        self.diary_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.diary_btn.clicked.connect(self._open_work_diary)

        ft_layout.addWidget(self.sync_dot)
        ft_layout.addWidget(self.status_label, 1)
        ft_layout.addWidget(self.diary_btn)
        root.addWidget(footer_bar)

        return page

    def _make_metric_column(
        self, title_text: str, sub_default: str
    ) -> tuple[QVBoxLayout, dict]:
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)

        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        title = make_label(title_text, 12, QFont.Weight.DemiBold, "#475569", extra_height=2)
        pct_lbl = make_label("0%", 12, QFont.Weight.DemiBold, "#4338CA", extra_height=2, tabular_nums=True)
        header_row.addWidget(title)
        header_row.addStretch(1)
        header_row.addWidget(pct_lbl)

        time_val = make_label("0h 00m", 21, QFont.Weight.Bold, "#0F172A", extra_height=3, tabular_nums=True)

        bar = QProgressBar()
        bar.setObjectName("activityBar")
        bar.setRange(0, 100)
        bar.setValue(0)
        bar.setTextVisible(False)
        bar.setFixedHeight(5)

        detail_lbl = ElidingLabel("0m active · 0 blocks", 11, QFont.Weight.Normal, "#64748B", extra_height=2)
        sub_lbl = ElidingLabel(f"{sub_default} · $0.00", 11, QFont.Weight.Normal, "#94A3B8", extra_height=2)

        col.addLayout(header_row)
        col.addWidget(time_val)
        col.addSpacing(2)
        col.addWidget(bar)
        col.addSpacing(2)
        col.addWidget(detail_lbl)
        col.addWidget(sub_lbl)

        return col, {
            "pct": pct_lbl,
            "time": time_val,
            "bar": bar,
            "detail": detail_lbl,
            "sub": sub_lbl,
        }

    # ------------------------------------------------------------------
    # System Tray
    # ------------------------------------------------------------------
    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(make_dot_icon("#64748B"), self)
        menu = QMenu()

        show_action = QAction("Open Time Tracker", self)
        show_action.triggered.connect(self._bring_to_front)
        diary_action = QAction("Open Dashboard", self)
        diary_action.triggered.connect(self._open_work_diary)
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self._quit_app)

        menu.addAction(show_action)
        menu.addAction(diary_action)
        menu.addSeparator()
        menu.addAction(quit_action)

        self.tray.setContextMenu(menu)
        self.tray.setToolTip("Time Tracker (Signed out)")
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._bring_to_front()

    def _bring_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _open_work_diary(self) -> None:
        webbrowser.open(f"{DASHBOARD_URL}/diary")

    # ------------------------------------------------------------------
    # Authentication Flow
    # ------------------------------------------------------------------
    def _toggle_password_visibility(self) -> None:
        if self.password_input.echoMode() == QLineEdit.EchoMode.Password:
            self.password_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.show_pw_btn.setText("Hide")
        else:
            self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.show_pw_btn.setText("Show")

    def _handle_login(self) -> None:
        email = self.email_input.text().strip()
        password = self.password_input.text()
        if not email or not password:
            self._on_login_failed("Please enter both email address and password.")
            return

        self.login_error_label.hide()
        self._fit_window_to_page()
        self.login_btn.setEnabled(False)
        self.login_btn.setText("Signing in...")

        def worker() -> None:
            try:
                self.api.login(email, password)
                projects = self.api.list_projects()
                self.signals.login_succeeded.emit(projects)
            except Exception as exc:
                self.signals.login_failed.emit(str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_login_succeeded(self, projects: list) -> None:
        self.login_btn.setEnabled(True)
        self.login_btn.setText("Sign In")
        self.projects = projects

        user = self.api.user or {}
        full_name = str(user.get("full_name") or user.get("email") or "User")
        email = str(user.get("email") or "")
        role = str(user.get("role") or "worker").capitalize()

        self.avatar_label.setText(make_initials(full_name, email))
        self.user_name_label.setText(full_name)
        self.user_meta_label.setText(f"{email}  ·  {role}")
        set_pill(self.signed_in_pill, "● Signed in", "#ECFDF5", "#047857")

        self.project_combo.clear()
        for proj in self.projects:
            rate = float(proj.get("hourly_rate") or 0)
            label = f"{proj['name']}  ·  ${rate:.2f}/hr" if rate > 0 else proj["name"]
            self.project_combo.addItem(label, proj["id"])
        self.toggle_btn.setEnabled(bool(self.projects))

        if self.sync_worker:
            self.sync_worker.stop()
        self.sync_worker = SyncWorker(
            queue=self.queue,
            api_base_url=self.config.api_base_url,
            access_token=self.api.access_token or "",
            on_sync_event=lambda msg: self.signals.sync_finished.emit(msg),
        )
        self.sync_worker.start()

        self.stack.setCurrentIndex(1)
        self._fit_window_to_page()
        self.tray.setIcon(make_dot_icon("#64748B"))
        self.tray.setToolTip(f"Time Tracker ({email})")

        pending = self.queue.count_queued()
        if not self.projects:
            self._set_status("No active projects found. Create one in Settings.", "#D97706")
        elif pending:
            self._set_status(f"{pending} queued block(s) waiting to sync.", "#D97706")
        else:
            self._set_status("Connected. Ready to track.", "#059669")

        self._refresh_stats_async()

    def _on_login_failed(self, message: str) -> None:
        self.login_btn.setEnabled(True)
        self.login_btn.setText("Sign In")
        self.login_error_label.setText(message)
        self.login_error_label.show()
        self._fit_window_to_page()

    def _handle_sign_out(self) -> None:
        self._stop_tracking()
        if self.sync_worker:
            self.sync_worker.stop()
            self.sync_worker = None

        self.api.access_token = None
        self.api.user = None
        self.config.token_file.unlink(missing_ok=True)
        self.projects = []
        self.project_combo.clear()
        self._reset_stat_columns()

        self.tray.setIcon(make_dot_icon("#64748B"))
        self.tray.setToolTip("Time Tracker (Signed out)")
        self.stack.setCurrentIndex(0)
        self._fit_window_to_page()

    # ------------------------------------------------------------------
    # Daily & Weekly Metrics (UTC via /api/v1/diary/summary)
    # ------------------------------------------------------------------
    @staticmethod
    def _aggregate_summary(rows: list[dict]) -> dict:
        logged = sum(int(r.get("logged_minutes", 0)) for r in rows)
        active = sum(int(r.get("active_minutes", 0)) for r in rows)
        blocks = sum(int(r.get("blocks_count", 0)) for r in rows)
        billable = sum(float(r.get("billable_amount", 0) or 0) for r in rows)
        pct = min(100, round((active / logged) * 100)) if logged > 0 else 0
        return {
            "logged": logged,
            "active": min(logged, active),
            "blocks": blocks,
            "billable": billable,
            "pct": pct,
        }

    def _refresh_stats_async(self) -> None:
        token = self.api.access_token
        user_id = (self.api.user or {}).get("id")
        if not token or not user_id:
            return

        def worker() -> None:
            today = datetime.now(timezone.utc).date()
            week_start = today - timedelta(days=today.weekday())  # Monday UTC
            base = self.config.api_base_url.rstrip("/")
            headers = {"Authorization": f"Bearer {token}"}
            try:
                with httpx.Client(timeout=10.0) as client:
                    daily_resp = client.get(
                        f"{base}/api/v1/diary/summary",
                        params={
                            "start_date": today.isoformat(),
                            "end_date": today.isoformat(),
                            "user_id": user_id,
                        },
                        headers=headers,
                    )
                    daily_resp.raise_for_status()
                    weekly_resp = client.get(
                        f"{base}/api/v1/diary/summary",
                        params={
                            "start_date": week_start.isoformat(),
                            "end_date": today.isoformat(),
                            "user_id": user_id,
                        },
                        headers=headers,
                    )
                    weekly_resp.raise_for_status()

                payload = {
                    "token": token,
                    "daily": self._aggregate_summary(daily_resp.json()),
                    "weekly": self._aggregate_summary(weekly_resp.json()),
                    "today_label": today.strftime("%b %d"),
                    "week_label": f"{week_start.strftime('%b %d')}–{today.strftime('%b %d')}",
                    "error": None,
                }
            except Exception:
                payload = {"token": token, "error": "unavailable"}
            self.signals.stats_updated.emit(payload)

        threading.Thread(target=worker, daemon=True).start()

    def _apply_stats(self, payload: dict) -> None:
        if payload.get("token") != self.api.access_token:
            return
        if payload.get("error"):
            self.today_widgets["sub"].setText("Stats unavailable")
            self.week_widgets["sub"].setText("Stats unavailable")
            return

        d = payload["daily"]
        self.today_widgets["pct"].setText(f"{d['pct']}%")
        self.today_widgets["time"].setText(format_duration(d["logged"]))
        self.today_widgets["bar"].setValue(d["pct"])
        self.today_widgets["detail"].setText(
            f"{format_duration(d['active'])} active · {d['blocks']} blocks"
        )
        self.today_widgets["sub"].setText(
            f"{payload['today_label']} · ${d['billable']:.2f} est."
        )

        w = payload["weekly"]
        self.week_widgets["pct"].setText(f"{w['pct']}%")
        self.week_widgets["time"].setText(format_duration(w["logged"]))
        self.week_widgets["bar"].setValue(w["pct"])
        self.week_widgets["detail"].setText(
            f"{format_duration(w['active'])} active · {w['blocks']} blocks"
        )
        self.week_widgets["sub"].setText(
            f"{payload['week_label']} · ${w['billable']:.2f} est."
        )

    def _reset_stat_columns(self) -> None:
        for widgets, default_sub in (
            (self.today_widgets, "UTC date · $0.00"),
            (self.week_widgets, "Mon–Sun · $0.00"),
        ):
            widgets["pct"].setText("0%")
            widgets["time"].setText("0h 00m")
            widgets["bar"].setValue(0)
            widgets["detail"].setText("0m active · 0 blocks")
            widgets["sub"].setText(default_sub)

    # ------------------------------------------------------------------
    # Tracking Lifecycle
    # ------------------------------------------------------------------
    def _on_memo_changed(self, text: str) -> None:
        if self.scheduler:
            self.scheduler.memo = text.strip()

    def _set_toggle_state(self, recording: bool) -> None:
        self.toggle_btn.setObjectName("stopBtn" if recording else "primaryBtn")
        self.toggle_btn.setText("Stop Tracking" if recording else "Start Tracking")
        self.toggle_btn.style().unpolish(self.toggle_btn)
        self.toggle_btn.style().polish(self.toggle_btn)
        self.toggle_btn.update()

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
                    f"Queued {mins}/{dur}m active · {self.queue.count_queued()} pending"
                ),
                on_idle_detected=lambda started, mins: self.signals.idle_detected.emit(
                    started, mins
                ),
            )
            self.scheduler.start()
            self.started_at = datetime.now(timezone.utc)
            self.paused_at = None
            self.paused_total_sec = 0

            proj_name = self.project_combo.currentText().split("  ·  ")[0]
            self.project_combo.setEnabled(False)
            self._set_toggle_state(True)
            set_pill(self.tracking_pill, "● Recording", "#ECFDF5", "#047857")
            self.session_sub_label.setText(f"Tracking: {proj_name}")
            self.tray.setIcon(make_dot_icon("#059669"))
            self.tray.setToolTip(f"Time Tracker (Recording · {proj_name})")
            self._set_status("Tracking active - syncing automatically.", "#059669")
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

        self.project_combo.setEnabled(True)
        self._set_toggle_state(False)
        self.timer_label.setText("00:00:00")
        self.session_sub_label.setText("No active session running")
        set_pill(self.tracking_pill, "● Ready", "#F1F5F9", "#475569")

        if self.api.access_token:
            self.tray.setIcon(make_dot_icon("#64748B"))
            self.tray.setToolTip("Time Tracker (Signed in · Idle)")
            self._set_status("Session stopped.", "#64748B")
            self._refresh_stats_async()

    def _handle_idle_prompt(self, idle_started_at: datetime, _idle_minutes: int) -> None:
        if not self.scheduler:
            return

        self.paused_at = idle_started_at
        local_time_str = idle_started_at.astimezone().strftime("%I:%M %p")
        set_pill(self.tracking_pill, "● Paused — idle", "#FFFBEB", "#B45309")
        self.session_sub_label.setText(f"Auto-paused since {local_time_str}")
        self.tray.setIcon(make_dot_icon("#D97706"))
        self.tray.setToolTip("Time Tracker (Paused — idle)")
        self._set_status(f"Idle detected since {local_time_str}.", "#D97706")

        self._bring_to_front()

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Inactivity Detected")
        box.setText(f"No keyboard or mouse activity was detected since {local_time_str}.")
        box.setInformativeText(
            "Would you like to discard this idle period and resume fresh, or keep it?"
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
            self._set_status("Kept idle time — resumed.", "#059669")
        else:
            if self.paused_at:
                self.paused_total_sec += max(
                    0, int((now - self.paused_at).total_seconds())
                )
            self.paused_at = None
            self.scheduler.resolve_idle(keep_time=False)
            self._set_status("Discarded idle time — resumed.", "#059669")

        proj_name = self.project_combo.currentText().split("  ·  ")[0]
        self.session_sub_label.setText(f"Tracking: {proj_name}")
        set_pill(self.tracking_pill, "● Recording", "#ECFDF5", "#047857")
        self.tray.setIcon(make_dot_icon("#059669"))
        self.tray.setToolTip(f"Time Tracker (Recording · {proj_name})")

    def _on_screenshot(self, shots: list[CapturedImage]) -> None:
        self.signals.screenshot_taken.emit(f"Captured {len(shots)} monitor screenshot(s).")

    def _on_sync_finished(self, message: str) -> None:
        if "offline" in message.lower() or "retry" in message.lower():
            self._set_status(message, "#D97706")
        elif message.startswith("Synced block"):
            self._set_status(message, "#059669")
            self._refresh_stats_async()
        else:
            self._set_status(message, "#64748B")

    def _show_capture_toast(self, message: str) -> None:
        self.tray.showMessage(
            "Screenshot Captured",
            message,
            QSystemTrayIcon.MessageIcon.Information,
            3000,
        )

    def _set_status(self, text: str, dot_color: str = "#64748B") -> None:
        self.status_label.setText(text)
        self.sync_dot.setStyleSheet(
            f"color: {dot_color}; background: transparent; border: none;"
        )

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

    def closeEvent(self, event) -> None:
        self._stop_tracking()
        if self.sync_worker:
            self.sync_worker.stop()
        event.accept()

    def _quit_app(self) -> None:
        self._stop_tracking()
        if self.sync_worker:
            self.sync_worker.stop()
        QApplication.quit()


def run_gui(config: DesktopConfig, block_minutes: int, idle_timeout_sec: int) -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    apply_light_palette(app)
    window = TrackerMainWindow(config, block_minutes, idle_timeout_sec)
    window.show()
    sys.exit(app.exec())
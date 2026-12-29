from __future__ import annotations

import html
import sys
from pathlib import Path

from PyQt6.QtCore import QRectF, QTimer
from PyQt6.QtGui import QCloseEvent, QColor, QPixmap
from PyQt6.QtSerialPort import QSerialPort
from PyQt6.QtWidgets import QApplication, QGraphicsEllipseItem, QMainWindow, QMessageBox

from .. import __version__
from ..events import AppEvents
from ..grbl import GCodeStreamer, GrblLineBuffer, GrblStatus, StreamState
from .features.artwork import ArtworkMixin
from .features.connection import ConnectionMixin
from .features.depth_preview import DepthPreviewMixin
from .features.gcode_actions import GcodeMixin
from .features.job import JobMixin
from .features.machine import MachineMixin
from .features.preview import PreviewMixin
from .features.projects import ProjectsMixin
from .ui.dialogs import DialogsMixin
from .ui.layout import LayoutMixin
from .ui.theme import ThemeMixin


class LaserControllerWindow(
    LayoutMixin,
    ThemeMixin,
    DialogsMixin,
    MachineMixin,
    ConnectionMixin,
    ArtworkMixin,
    GcodeMixin,
    DepthPreviewMixin,
    PreviewMixin,
    JobMixin,
    ProjectsMixin,
    QMainWindow,
):
    def __init__(self, demo_mode: bool = False) -> None:
        super().__init__()
        self.events = AppEvents(self)
        self.demo_mode = demo_mode
        self.connected = False
        self.connecting = False
        self.sleeping = False
        self.image_path: Path | None = None
        self.artwork_pixmap: QPixmap | None = None
        self.aspect_ratio: float | None = None  # image width / height
        self._frame_queue: list[str] = []  # frame moves waiting for GRBL 'ok'
        self.crop_fraction: tuple[float, float, float, float] | None = None  # x0, y0, x1, y1 of the original image
        self._selection_mode: str | None = None  # "crop" or "resize"
        self._selection_rect: QRectF | None = None
        self._selection_item = None
        self.bottom_collapsed = False
        self._bottom_height = 200
        self.status_report = GrblStatus(raw="", state="Disconnected")
        self.alarm_message: str | None = None
        self.current_position = (0.0, 0.0, 0.0)
        self.position_marker: QGraphicsEllipseItem | None = None
        self._guide_items: list = []
        self.line_buffer = GrblLineBuffer()
        self.streamer = GCodeStreamer()

        self.serial_port = QSerialPort(self)
        self.serial_port.readyRead.connect(self._read_serial_data)
        self.serial_port.errorOccurred.connect(self._serial_error)

        self.status_timer = QTimer(self)
        self.status_timer.setInterval(400)
        self.status_timer.timeout.connect(self.request_status)

        self.detection_timer = QTimer(self)
        self.detection_timer.setSingleShot(True)
        self.detection_timer.timeout.connect(self._detection_failed)

        self.job_timer = QTimer(self)
        self.job_timer.setInterval(500)
        self.job_timer.timeout.connect(self._update_job_progress)

        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(350)
        self.preview_timer.timeout.connect(self.render_preview)

        self._build_interface()
        self._connect_app_events()
        self._style_widgets()
        self.populate_ports()
        self._set_connected(False)

        if self.demo_mode:
            self._load_demo_job()
            self.show_playground()
        else:
            self.show_projects()

    def _connect_app_events(self) -> None:
        """Single wiring table: every app event is handled by exactly one feature method."""
        e = self.events
        # Files and projects
        e.select_image_requested.connect(self.select_image)
        e.open_gcode_requested.connect(self.open_gcode)
        e.save_gcode_requested.connect(self.save_gcode)
        e.generate_gcode_requested.connect(self.generate_gcode)
        e.show_editor_requested.connect(self.show_editor)
        e.show_projects_requested.connect(self.show_projects)
        e.show_playground_requested.connect(self.show_playground)
        e.show_settings_requested.connect(self.show_settings)
        e.save_project_requested.connect(self.save_project)
        e.save_project_as_requested.connect(self.save_project_as)
        e.export_project_requested.connect(self.export_project)
        e.import_project_requested.connect(self.import_project)
        e.open_project_requested.connect(self._open_project_folder)
        e.project_deleted.connect(self._forget_deleted_project)
        e.new_playground_requested.connect(self._new_playground)
        e.send_to_playground_requested.connect(self._send_to_playground)
        # Preview
        e.fit_preview_requested.connect(self.fit_preview)
        e.toggle_selection_requested.connect(self.toggle_selection)
        e.depth_view_toggled.connect(self._toggle_depth_view)
        e.refresh_depth_view_requested.connect(self._refresh_depth_view)
        # Machine and connection
        e.populate_ports_requested.connect(self.populate_ports)
        e.toggle_connection_requested.connect(self.toggle_connection)
        e.disconnect_requested.connect(self.disconnect_serial)
        e.toggle_sleep_requested.connect(self.toggle_sleep)
        e.show_alarms_requested.connect(self.show_alarms)
        e.return_to_zero_requested.connect(self.return_to_zero)
        e.set_work_zero_requested.connect(self.set_work_zero)
        e.send_command_requested.connect(self.send_command)
        e.joystick_jog_requested.connect(self._on_joystick_jog)
        e.jog_requested.connect(self.jog)
        e.start_laser_test_requested.connect(self.start_laser_test)
        e.stop_laser_test_requested.connect(self.stop_laser_test)
        e.air_assist_toggled.connect(self._on_air_assist_toggled)
        e.air_output_changed.connect(self._on_air_output_changed)
        # Artwork and laser settings
        e.aspect_lock_toggled.connect(self._on_aspect_lock_toggled)
        e.width_changed.connect(self._on_width_changed)
        e.height_changed.connect(self._on_height_changed)
        e.passes_changed.connect(self._on_passes_changed)
        # Job
        e.frame_job_requested.connect(self.frame_job)
        e.start_job_requested.connect(self.start_job)
        e.toggle_pause_requested.connect(self.toggle_pause)
        e.abort_job_requested.connect(self.abort_job)
        # Machine status
        e.status_changed.connect(self._on_status_changed)
        e.machine_state_changed.connect(self._render_status_chip)
        # Console
        e.log_requested.connect(self._append_log)

    def _sync_source_buttons(self) -> None:
        in_editor = self.pages.currentWidget() is self.editor
        in_playground = self.pages.currentWidget() is self.playground
        source = getattr(self, "artwork_source", None)
        active = (
            (self.image_button, in_playground and source == "image"),
            (self.gcode_open_button, in_playground and source == "gcode"),
            (self.editor_open_button, in_editor),
        )
        for button, is_active in active:
            button.setDefault(is_active)

    def _update_controls(self) -> None:
        busy = self.streamer.is_active
        jogging_allowed = self.connected and not busy and self.status_report.state in {"Idle", "Jog"}
        for control in getattr(self, "motion_controls", []):
            control.setEnabled(jogging_allowed)

        has_port = self.port_combo.currentData() is not None
        self.connect_button.setEnabled((has_port and not busy) or self.connected or self.connecting)
        self.port_combo.setEnabled(not self.connected and not self.connecting)
        self.refresh_button.setEnabled(not self.connected and not self.connecting)
        self.port_segment.setVisible(not self.connected)
        self.alarm_segment.setVisible(self.connected and self.alarm_message is not None)
        self._sync_sleep_button()
        self.sleep_button.setEnabled(self.connected and not busy)
        self.start_button.setEnabled(
            self.connected and not busy and not self._frame_queue and bool(self.gcode_editor.toPlainText().strip())
        )
        self.frame_button.setEnabled(
            self.connected and not busy and not self._frame_queue and bool(self.gcode_editor.toPlainText().strip())
        )
        self.pause_button.setEnabled(busy)
        self.abort_button.setEnabled(busy)
        self.emergency_button.setEnabled(self.connected)
        self.emergency_button.setVisible(self.connected)
        self.stop_segment.setVisible(self.connected)
        alarm_action = getattr(self, "alarm_action", None)
        if alarm_action is not None:
            alarm_action.setEnabled(self.alarm_message is not None)
        has_content = self.artwork_pixmap is not None or bool(self.gcode_editor.toPlainText().strip())
        self.fit_button.setVisible(has_content)
        self.fit_segment.setVisible(has_content)
        self.crop_button.setVisible(self.artwork_pixmap is not None)
        self.crop_button.setEnabled(not busy)
        self.resize_button.setVisible(self.artwork_pixmap is not None)
        self.resize_button.setEnabled(not busy)
        self.gcode_editor.setReadOnly(busy)
        self.image_button.setEnabled(not busy)
        self.gcode_open_button.setEnabled(not busy)
        self.generate_button.setEnabled(self.image_path is not None and not busy)
        self._sync_source_buttons()
        in_playground = self.pages.currentWidget() is self.playground
        has_gcode = bool(self.gcode_editor.toPlainText().strip())
        self.save_project_action.setEnabled(in_playground and has_gcode and not busy)
        self.save_gcode_action.setEnabled(in_playground and has_gcode and not busy)
        self.export_project_action.setEnabled(in_playground and has_gcode and not busy)
        in_list = self.project_folder is not None and self.project_folder.is_dir()
        self.save_project_as_action.setEnabled(in_playground and in_list and not busy)
        self.test_button.setEnabled(self.connected and not busy and self.test_enable.isChecked())
        self.test_enable.setEnabled(self.connected and not busy)
        self.air_toggle.setEnabled(not busy)
        self.air_output.setEnabled(not busy)
        self.pause_button.setText("Resume" if self.streamer.state == StreamState.PAUSED else "Pause")

    def _show_status(self, message: str, fade_after_ms: int = 4000) -> None:
        self.workspace_tabs.set_status(message, fade_after_ms)

    def _log(self, prefix: str, message: str, color: str) -> None:
        self.events.log_requested.emit(prefix, message, color)

    def _append_log(self, prefix: str, message: str, color: str) -> None:
        if not self._dark_appearance():
            color = QColor(color).darker(190).name()
        self.console.append(f'<span style="color:{color}"><b>{html.escape(prefix)}</b>  {html.escape(message)}</span>')
        scrollbar = self.console.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _load_demo_job(self) -> None:
        sample = """; Demo: 30 mm calibration frame
G21
G90
M4 S0
F1000
G0 X0 Y0
G1 X30 Y0 S120
G1 X30 Y20 S120
G1 X0 Y20 S120
G1 X0 Y0 S120
M5
G0 X0 Y0
"""
        self.gcode_editor.setPlainText(sample)
        self.render_preview()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self.streamer.is_active:
            answer = QMessageBox.question(self, "Active job", "Abort the active job and quit?")
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.abort_job(confirm=False)
        if self.connected or self.connecting:
            self.disconnect_serial()
        event.accept()


def run(demo_mode: bool = False, open_editor: bool = False) -> int:
    application = QApplication.instance() or QApplication(sys.argv)
    application.setApplicationName("EtchMac")
    application.setApplicationVersion(__version__)
    application.setOrganizationName("EtchMac MacOS Controller")
    window = LaserControllerWindow(demo_mode=demo_mode)
    window.show()
    if open_editor:
        window.show_editor()
    return application.exec()

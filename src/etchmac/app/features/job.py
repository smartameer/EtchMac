from __future__ import annotations

from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QColor, QPen
from PyQt6.QtWidgets import QGraphicsRectItem, QMessageBox

from ...gcode import parse_motion_segments
from ...grbl import StreamState


class JobMixin:
    def frame_job(self) -> None:
        bounds = self._job_bounds()
        if bounds is None:
            QMessageBox.warning(self, "Frame", "The G-code has no motion to frame.")
            return
        left, bottom, right, top = bounds
        corners = [(left, bottom), (right, bottom), (right, top), (left, top), (left, bottom)]
        self._frame_queue = ["M5", "G90"] + [f"G0 X{x:.3f} Y{y:.3f}" for x, y in corners]
        self._log("FRAME", "Tracing job outline with laser off", "#72c7ff")
        self._show_frame_outline(bounds)
        self._send_next_frame_line()
        self._update_controls()

    def _show_frame_outline(self, bounds: tuple[float, float, float, float]) -> None:
        self._clear_frame_outline()
        self._frame_bounds = bounds
        left, bottom, right, top = bounds
        item = QGraphicsRectItem(QRectF(left, -top, right - left, top - bottom))
        item.setPen(QPen(QColor("#0a84ff"), 0))
        item.setZValue(8)
        self.preview_scene.addItem(item)
        self._frame_outline = item

    def _clear_frame_outline(self) -> None:
        item = getattr(self, "_frame_outline", None)
        if item is not None and item.scene() is self.preview_scene:
            self.preview_scene.removeItem(item)
        self._frame_outline = None
        self._frame_bounds = None

    def _send_next_frame_line(self) -> None:
        if not self._frame_queue:
            self._clear_frame_outline()
            self._update_controls()
            return
        if not self.send_command(self._frame_queue.pop(0)):
            self._frame_queue.clear()
            self._clear_frame_outline()
            self._update_controls()

    def _job_bounds(self) -> tuple[float, float, float, float] | None:
        segments = parse_motion_segments(self.gcode_editor.toPlainText())
        if not segments:
            return None
        xs = [coordinate for segment in segments for coordinate in (segment.start[0], segment.end[0])]
        ys = [coordinate for segment in segments for coordinate in (segment.start[1], segment.end[1])]
        return min(xs), min(ys), max(xs), max(ys)

    def start_job(self) -> None:
        try:
            total = self.streamer.load(self.gcode_editor.toPlainText())
        except RuntimeError as error:
            QMessageBox.warning(self, "Job", str(error))
            return
        if total == 0:
            QMessageBox.warning(self, "Job", "No executable G-code was found.")
            return
        answer = QMessageBox.question(
            self,
            "Start laser job",
            f"Stream {total:,} commands to the connected controller?\n\n"
            "Confirm ventilation, eye protection, focus, and a clear machine area before continuing.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.streamer.start()
        self.progress_bar.setValue(0)
        self.job_timer.start()
        self._update_controls()
        self._show_bottom_tab(self.console)
        self._log("JOB", f"Started {total:,}-line job", "#f0a46c")
        self._show_status(f"Job started: {total:,} lines")
        self._send_next_job_line()

    def _send_next_job_line(self) -> None:
        command = self.streamer.next_command()
        if command is None:
            return
        if not self.send_command(command.text, from_stream=True):
            self.streamer.fail("Serial write failed.")
            self.job_timer.stop()
            self._update_controls()

    def toggle_pause(self) -> None:
        if self.streamer.state == StreamState.RUNNING:
            self.send_realtime(b"!")
            self.streamer.pause()
            self._log("JOB", "Feed hold requested", "#f0ce7a")
            self._show_status("Job paused")
        elif self.streamer.state == StreamState.PAUSED:
            self.send_realtime(b"~")
            self.streamer.resume()
            self._log("JOB", "Cycle resume requested", "#74dfaa")
            self._show_status("Job resumed")
            if self.streamer.in_flight is None:
                self._send_next_job_line()
        self._update_controls()

    def abort_job(self, checked: bool = False, confirm: bool = True) -> None:
        del checked
        if not self.connected:
            return
        if confirm:
            answer = QMessageBox.question(
                self,
                "Abort job",
                "Immediately issue feed hold and a GRBL soft reset?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.send_realtime(b"!")
        self.send_realtime(b"\x18")
        self._air_assist_forced_off()
        self.streamer.cancel()
        self.job_timer.stop()
        self.progress_bar.setValue(0)
        self.job_detail_label.setText("Job aborted")
        self._log("JOB", "Job aborted with feed hold and soft reset", "#ff8993")
        self._show_status("Job aborted")
        self._update_controls()

    def _update_job_progress(self) -> None:
        progress = round(self.streamer.progress * 100)
        self.progress_bar.setValue(progress)
        if self.streamer.state == StreamState.RUNNING:
            x, y = self.current_position[:2]
            self._show_status(f"Job {progress}% · X {x:.2f} Y {y:.2f}", fade_after_ms=0)
        remaining = self.streamer.estimated_remaining
        remaining_text = "calculating" if remaining is None else self._format_duration(remaining)
        self.job_detail_label.setText(
            f"{self.streamer.acknowledged:,} / {self.streamer.total:,} commands · {remaining_text} remaining"
        )

    def _complete_job(self) -> None:
        self.job_timer.stop()
        self.progress_bar.setValue(100)
        duration = self._format_duration(self.streamer.elapsed)
        self.job_detail_label.setText(f"Completed in {duration}")
        self._log("JOB", f"Completed in {duration}", "#74dfaa")
        self._show_status(f"Job completed in {duration}")
        if self._auto_sleep and self.connected:
            self.send_command("$SLP")
        self._update_controls()
        QMessageBox.information(self, "Job complete", f"All G-code commands were acknowledged in {duration}.")

    @staticmethod
    def _format_duration(seconds: float) -> str:
        total_seconds = max(0, round(seconds))
        hours, remainder = divmod(total_seconds, 3_600)
        minutes, seconds_value = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{seconds_value:02d}"

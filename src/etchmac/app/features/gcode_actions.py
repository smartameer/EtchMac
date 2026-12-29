from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox

from ...gcode import RasterSettings, image_to_gcode, outline_to_gcode


class GcodeMixin:
    def _raster_settings(self) -> RasterSettings:
        return RasterSettings(
            width_mm=self.width_input.value(),
            height_mm=self.height_input.value(),
            pixels_per_mm=self.resolution_input.value(),
            threshold=self.threshold_input.value(),
            maximum_power=self.power_slider.value(),
            feed_rate=self.feed_rate.value(),
            air_assist=self._air_command() if self.air_toggle.isChecked() else None,
            passes=self.passes_input.value(),
            path_order=self.path_order.currentData(),
        )

    def generate_gcode(self) -> None:
        if self.image_path is None:
            return
        settings = self._raster_settings()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if self.operation_mode.currentData() == "cut":
                commands = outline_to_gcode(self._generation_source(), settings)
            else:
                commands = image_to_gcode(self._generation_source(), settings)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "G-code generation failed", str(error))
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.gcode_editor.setPlainText("\n".join(commands))
        self.render_preview()
        self._refresh_depth_view()
        self._log("INFO", f"Generated {len(commands):,} G-code lines", "#8fc7ff")
        self._show_status(f"G-code generated: {len(commands):,} lines")

    def _on_passes_changed(self, _value: int) -> None:
        if self.image_path is None or self.streamer.is_active:
            return
        self.generate_gcode()

    def open_gcode(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Open G-code", "", "G-code (*.gcode *.nc *.tap *.txt);;All files (*)"
        )
        if not filename:
            return
        try:
            content = Path(filename).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            QMessageBox.critical(self, "Open failed", str(error))
            return
        self.gcode_editor.setPlainText(content)
        self.artwork_source = "gcode"
        self._update_controls()
        self.render_preview()

    def save_gcode(self) -> None:
        gcode = self.gcode_editor.toPlainText()
        if not gcode.strip():
            return
        base = re.sub(r" - \d+$", "", self.project_name or (self.image_path.stem if self.image_path else "job"))
        filename, _ = QFileDialog.getSaveFileName(
            self, "Save G-code", f"{base}.nc", "G-code (*.nc *.gcode *.tap);;Text (*.txt)"
        )
        if not filename:
            return
        try:
            Path(filename).write_text(self._gcode_header(base) + gcode, encoding="utf-8")
        except OSError as error:
            QMessageBox.critical(self, "Save failed", str(error))

    def _gcode_header(self, name: str) -> str:
        width, height = self.width_input.value(), self.height_input.value()
        lines = [
            "; EtchMac job",
            f"; Name: {name}",
            f"; Generated: {datetime.now().isoformat(timespec='seconds')}",
            f"; Mode: {self.operation_mode.currentText()}",
            f"; Size: {width:g} x {height:g} mm",
            f"; Power: S{self.power_slider.value()}, Feed: {self.feed_rate.value()} mm/min, Passes: {self.passes_input.value()}",
            f"; Path order: {self.path_order.currentText()}",
        ]
        return "\n".join(lines) + "\n"

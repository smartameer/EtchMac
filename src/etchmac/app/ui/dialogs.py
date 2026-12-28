from __future__ import annotations

from PyQt6.QtWidgets import QDialog, QMessageBox
from ... import __version__
from ..features.projects import PROJECTS_LOCATION_KEY

from .settings_dialog import SettingsDialog


class DialogsMixin:
    def show_settings(self) -> None:
        dialog = SettingsDialog(
            self,
            self._auto_sleep,
            self._theme,
            self._solid_pixels,
            self._start_with_editor,
            self._settings.value(PROJECTS_LOCATION_KEY, "", type=str),
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._auto_sleep = dialog.auto_sleep.isChecked()
        self._theme = dialog.theme_combo.currentData()
        self._solid_pixels = dialog.solid_pixels.isChecked()
        self._start_with_editor = dialog.start_with_editor.isChecked()
        self._settings.setValue("autoSleep", self._auto_sleep)
        self._settings.setValue("theme", self._theme)
        self._settings.setValue("solidPixels", self._solid_pixels)
        self._settings.setValue("startWithEditor", self._start_with_editor)
        self._settings.setValue(PROJECTS_LOCATION_KEY, dialog.projects_location)
        self._apply_theme()
        self._refresh_depth_view()

    def show_safety(self) -> None:
        QMessageBox.warning(
            self,
            "Laser safety",
            "Never operate a laser unattended. Use wavelength-rated eye protection, effective ventilation, "
            "a fire-resistant enclosure, and a physical emergency stop. Test with minimum power first. "
            "Software controls are not a substitute for hardware safety systems.",
        )

    def show_about(self) -> None:
        QMessageBox.about(
            self,
            "About EtchMac",
            f"EtchMac {__version__}\n\n"
            "An open-source desktop controller for GRBL-compatible laser engravers and CNC machines.",
        )

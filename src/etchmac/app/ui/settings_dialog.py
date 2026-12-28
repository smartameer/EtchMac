from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..features.projects import DEFAULT_PROJECT_ROOT


class _ClickableRow(QWidget):
    def __init__(self, text: str, checkbox: QCheckBox) -> None:
        super().__init__()
        self._checkbox = checkbox
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel(text))
        row.addStretch(1)
        row.addWidget(checkbox)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._checkbox.toggle()


class SettingsDialog(QDialog):
    def __init__(
        self,
        parent: QWidget,
        auto_sleep: bool,
        theme: str,
        solid_pixels: bool,
        start_with_editor: bool,
        projects_location: str,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        layout = QVBoxLayout(self)

        tabs = QTabWidget()
        tabs.addTab(self._general_page(auto_sleep, theme, solid_pixels, start_with_editor), "General")
        tabs.addTab(self._projects_page(projects_location), "Projects")
        layout.addWidget(tabs)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.setMinimumSize(420, 300)
        self.resize(420, 300)

    def _general_page(self, auto_sleep: bool, theme: str, solid_pixels: bool, start_with_editor: bool) -> QWidget:
        page = QWidget()
        grid = QGridLayout(page)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(14)
        grid.setColumnStretch(0, 1)

        self.theme_combo = QComboBox()
        self.theme_combo.setFixedWidth(160)
        for label, value in (("System", "system"), ("Light", "light"), ("Dark", "dark")):
            self.theme_combo.addItem(label, value)
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(theme)))

        self.auto_sleep = QCheckBox()
        self.auto_sleep.setChecked(auto_sleep)
        self.auto_sleep.setToolTip("Send $SLP when a job completes")
        self.solid_pixels = QCheckBox()
        self.solid_pixels.setChecked(solid_pixels)
        self.solid_pixels.setToolTip("3D view: full depth for every engraved pixel")
        self.start_with_editor = QCheckBox()
        self.start_with_editor.setChecked(start_with_editor)
        self.start_with_editor.setToolTip("Open the Editor first for new projects")

        grid.addWidget(
            QLabel("Theme"), 0, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        grid.addWidget(
            self.theme_combo, 0, 1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        checkboxes = (
            ("Auto Sleep", self.auto_sleep),
            ("Solid Pixels", self.solid_pixels),
            ("Start with Editor", self.start_with_editor),
        )
        for row, (text, checkbox) in enumerate(checkboxes, start=1):
            grid.addWidget(_ClickableRow(text, checkbox), row, 0, 1, 2)
        grid.setRowStretch(len(checkboxes) + 1, 1)
        return page

    def _projects_page(self, location: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel("Location"))

        row = QHBoxLayout()
        self.projects_path = QLineEdit()
        self.projects_path.setReadOnly(True)
        choose = QPushButton("Choose…")
        choose.clicked.connect(self._choose_projects_location)
        default = QPushButton("Default")
        default.clicked.connect(lambda: self._set_projects_location(""))
        row.addWidget(self.projects_path, 1)
        row.addWidget(choose)
        row.addWidget(default)
        layout.addLayout(row)
        self._set_projects_location(location)

        hint = QLabel("Projects and their artwork are saved in this folder.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch(1)
        return page

    def _set_projects_location(self, location: str) -> None:
        self._projects_location = location
        self.projects_path.setText(location or str(DEFAULT_PROJECT_ROOT))

    def _choose_projects_location(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Projects Location", self.projects_path.text())
        if folder:
            self._set_projects_location(folder)

    @property
    def projects_location(self) -> str:
        return self._projects_location

    def accept(self) -> None:
        folder = Path(self.projects_path.text()).expanduser()
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            QMessageBox.critical(self, "Projects Location", str(error))
            return
        if not os.access(folder, os.W_OK):
            QMessageBox.critical(self, "Projects Location", "This folder is not writable.")
            return
        super().accept()

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)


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
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        layout = QVBoxLayout(self)
        grid = QGridLayout()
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
        layout.addLayout(grid)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.setMinimumSize(360, 240)
        self.resize(360, 240)

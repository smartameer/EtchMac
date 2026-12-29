from __future__ import annotations

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .card import Card
from .inputs import FloatStepperBox, JoystickPad


class MotionCard(Card):
    def __init__(self, owner) -> None:
        super().__init__("Motion")
        layout = self.body
        owner.position_label = QLabel("X 0.000\nY 0.000\nZ 0.000")
        owner.position_label.setToolTip("Work position")
        owner.jog_step = FloatStepperBox()
        owner.jog_step.setRange(0.01, 1_000)
        owner.jog_step.setDecimals(2)
        owner.jog_step.setValue(1.0)
        owner.jog_step.setSuffix(" mm")

        pad_row = QGridLayout()
        pad_row.setHorizontalSpacing(24)
        owner.joystick = JoystickPad(120)
        owner.joystick.jog.connect(owner.events.joystick_jog_requested)
        owner.joystick.homeRequested.connect(owner.events.return_to_zero_requested)
        z_column = QVBoxLayout()
        z_column.setSpacing(8)
        owner.z_plus_button = QPushButton("Z+")
        owner.z_minus_button = QPushButton("Z−")
        owner.z_plus_button.clicked.connect(lambda: owner.events.jog_requested.emit(0.0, 0.0, owner.jog_step.value()))
        owner.z_minus_button.clicked.connect(lambda: owner.events.jog_requested.emit(0.0, 0.0, -owner.jog_step.value()))
        owner.unlock_button = QPushButton()
        owner.unlock_button.setIcon(owner._lock_icon(True, owner._icon_colour()))
        owner.unlock_button.setIconSize(QSize(16, 16))
        owner.unlock_button.setToolTip("Unlock GRBL ($X) after an alarm")
        owner.unlock_button.setAccessibleName("Unlock")
        z_column.addWidget(owner.z_plus_button)
        z_column.addWidget(owner.z_minus_button)
        z_column.addWidget(owner.unlock_button)
        z_column.addStretch()
        pad_row.setColumnStretch(0, 1)
        pad_row.setColumnStretch(2, 1)
        pad_row.addWidget(owner.position_label, 0, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        pad_row.addWidget(owner.joystick, 0, 1, Qt.AlignmentFlag.AlignCenter)
        pad_row.addLayout(z_column, 0, 2, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        layout.addLayout(pad_row)

        action_row = QHBoxLayout()
        action_row.addWidget(QLabel("Step"))
        action_row.addWidget(owner.jog_step, 1)
        owner.zero_button = QPushButton("Set Home")
        owner.unlock_button.clicked.connect(lambda: owner.events.send_command_requested.emit("$X"))
        owner.zero_button.clicked.connect(owner.events.set_work_zero_requested)

        column_buttons = (owner.z_plus_button, owner.z_minus_button, owner.unlock_button)
        column_width = max(button.sizeHint().width() for button in column_buttons)
        for button in column_buttons:
            button.setFixedWidth(column_width)

        action_row.addWidget(owner.zero_button)
        layout.addLayout(action_row)

        owner.motion_controls = [
            owner.joystick,
            owner.z_plus_button,
            owner.z_minus_button,
            owner.unlock_button,
            owner.zero_button,
            owner.jog_step,
        ]

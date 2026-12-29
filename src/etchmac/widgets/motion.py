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
        step_row = QHBoxLayout()
        step_row.addWidget(QLabel("Step"))
        owner.jog_step = FloatStepperBox()
        owner.jog_step.setRange(0.01, 1_000)
        owner.jog_step.setDecimals(2)
        owner.jog_step.setValue(1.0)
        owner.jog_step.setSuffix(" mm")
        step_row.addWidget(owner.jog_step, 1)
        layout.addLayout(step_row)

        pad_row = QGridLayout()
        pad_row.setHorizontalSpacing(24)
        owner.joystick = JoystickPad(150)
        owner.joystick.jog.connect(owner._on_joystick_jog)
        owner.joystick.homeRequested.connect(owner.return_to_zero)
        z_column = QVBoxLayout()
        z_column.setSpacing(8)
        owner.z_plus_button = QPushButton("Z+")
        owner.z_minus_button = QPushButton("Z−")
        owner.z_plus_button.clicked.connect(lambda: owner.jog(z=owner.jog_step.value()))
        owner.z_minus_button.clicked.connect(lambda: owner.jog(z=-owner.jog_step.value()))
        z_column.addWidget(owner.z_plus_button)
        z_column.addWidget(owner.z_minus_button)
        z_column.addStretch()
        pad_row.setColumnStretch(0, 1)
        pad_row.setColumnStretch(2, 1)
        pad_row.addWidget(owner.position_label, 0, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        pad_row.addWidget(owner.joystick, 0, 1, Qt.AlignmentFlag.AlignCenter)
        pad_row.addLayout(z_column, 0, 2, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        layout.addLayout(pad_row)

        action_row = QHBoxLayout()
        owner.unlock_button = QPushButton()
        owner.unlock_button.setIcon(owner._lock_icon(True, owner._icon_colour()))
        owner.unlock_button.setIconSize(QSize(16, 16))
        owner.unlock_button.setToolTip("Unlock GRBL ($X) after an alarm")
        owner.unlock_button.setAccessibleName("Unlock")
        owner.zero_button = QPushButton("Set Home")
        owner.unlock_button.clicked.connect(lambda: owner.send_command("$X"))
        owner.zero_button.clicked.connect(owner.set_work_zero)
        action_row.addWidget(owner.unlock_button)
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

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton

from .card import Card
from .inputs import FloatStepperBox, IntStepperBox, PopupField


class ArtworkCard(Card):
    def __init__(self, owner) -> None:
        super().__init__("Artwork")
        layout = self.body
        file_row = QHBoxLayout()
        owner.image_button = QPushButton("Image…")
        owner.gcode_open_button = QPushButton("G-code…")
        owner.editor_open_button = QPushButton("Editor")
        owner.image_button.clicked.connect(owner.select_image)
        owner.gcode_open_button.clicked.connect(owner.open_gcode)
        owner.editor_open_button.clicked.connect(owner.show_editor)
        file_row.addWidget(owner.image_button)
        file_row.addWidget(owner.gcode_open_button)
        file_row.addWidget(owner.editor_open_button)
        layout.addLayout(file_row)

        owner.selected_file_label = QLabel("No artwork selected")
        layout.addWidget(owner.selected_file_label)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Mode"))
        owner.operation_mode = PopupField()
        owner.operation_mode.addItem("Etch", "etch")
        owner.operation_mode.addItem("Cut", "cut")
        owner.operation_mode.setToolTip("Etch engraves the artwork. Cut mode is not designed yet.")
        mode_row.addWidget(owner.operation_mode, 1)
        owner.operation_mode.currentIndexChanged.connect(owner._refresh_depth_view)
        layout.addLayout(mode_row)

        settings = QGridLayout()
        owner.width_input = FloatStepperBox()
        owner.height_input = FloatStepperBox()
        for field in (owner.width_input, owner.height_input):
            field.setRange(0.1, 1_000)
            field.setDecimals(1)
            field.setValue(50)
            field.setSuffix(" mm")
        owner.resolution_input = IntStepperBox()
        owner.resolution_input.setRange(1, 20)
        owner.resolution_input.setValue(3)
        owner.resolution_input.setSuffix(" px/mm")
        owner.threshold_input = IntStepperBox()
        owner.threshold_input.setRange(0, 255)
        owner.threshold_input.setValue(220)
        owner.aspect_lock = QPushButton()
        owner.aspect_lock.setIcon(owner._lock_icon(True, owner._icon_colour(accent=True)))
        owner.aspect_lock.setIconSize(QSize(16, 16))
        owner.aspect_lock.setCheckable(True)
        owner.aspect_lock.setChecked(True)
        owner.aspect_lock.setToolTip(
            "Aspect ratio locked: changing width or height keeps the image proportions.\nClick to unlock."
        )
        owner.aspect_lock.toggled.connect(owner._on_aspect_lock_toggled)
        settings.addWidget(owner.aspect_lock, 0, 0, 2, 1, Qt.AlignmentFlag.AlignVCenter)
        settings.addWidget(QLabel("W"), 0, 1)
        settings.addWidget(owner.width_input, 0, 2)
        settings.addWidget(QLabel("H"), 1, 1)
        settings.addWidget(owner.height_input, 1, 2)
        settings.addWidget(QLabel("Res"), 0, 3)
        settings.addWidget(owner.resolution_input, 0, 4)
        settings.addWidget(QLabel("Thresh"), 1, 3)
        settings.addWidget(owner.threshold_input, 1, 4)
        layout.addLayout(settings)
        owner.width_input.valueChanged.connect(owner._on_width_changed)
        owner.height_input.valueChanged.connect(owner._on_height_changed)

        path_row = QHBoxLayout()
        path_row.addWidget(QLabel("Path"))
        owner.path_order = PopupField()
        owner.path_order.addItem("Serpentine", "serpentine")
        owner.path_order.addItem("Unidirectional", "unidirectional")
        owner.path_order.addItem("Nearest run", "nearest")
        owner.path_order.setToolTip(
            "Order of raster lines. Serpentine: alternate direction each line.\n"
            "Unidirectional: every line left to right, with a rapid return (no backlash).\n"
            "Nearest run: greedy nearest-neighbour order, least rapid travel. Etch only."
        )
        path_row.addWidget(owner.path_order, 1)
        owner.operation_mode.currentIndexChanged.connect(
            lambda _index: owner.path_order.setEnabled(owner.operation_mode.currentData() == "etch")
        )
        owner.generate_button = QPushButton("Generate")
        owner.generate_button.setObjectName("primaryButton")
        owner.generate_button.clicked.connect(owner.generate_gcode)
        path_row.addWidget(owner.generate_button, 1)
        layout.addLayout(path_row)

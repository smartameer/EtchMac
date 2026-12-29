from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider

from .card import Card
from .inputs import FloatStepperBox, IntStepperBox, PopupField


class LaserAndFeedCard(Card):
    def __init__(self, owner) -> None:
        super().__init__("Laser and feed")
        layout = self.body

        power_row = QHBoxLayout()
        power_row.addWidget(QLabel("Power"))
        owner.power_slider = QSlider(Qt.Orientation.Horizontal)
        owner.power_slider.setRange(1, 1_000)
        owner.power_slider.setValue(500)
        owner.power_value = QLabel("S500")
        owner.power_slider.valueChanged.connect(lambda value: owner.power_value.setText(f"S{value}"))
        power_row.addWidget(owner.power_slider, 1)
        power_row.addWidget(owner.power_value)
        layout.addLayout(power_row)

        feed_row = QHBoxLayout()
        feed_row.addWidget(QLabel("Feed"))
        owner.feed_rate = IntStepperBox()
        owner.feed_rate.setRange(1, 100_000)
        owner.feed_rate.setValue(1_000)
        owner.feed_rate.setSuffix(" mm/min")
        feed_row.addWidget(owner.feed_rate, 1)
        feed_row.addWidget(QLabel("Passes"))
        owner.passes_input = IntStepperBox()
        owner.passes_input.setRange(1, 50)
        owner.passes_input.setValue(1)
        feed_row.addWidget(owner.passes_input)
        layout.addLayout(feed_row)

        depth_grid = QGridLayout()
        owner.laser_watts = FloatStepperBox()
        owner.laser_watts.setRange(0.1, 100)
        owner.laser_watts.setDecimals(1)
        owner.laser_watts.setValue(10.0)
        owner.laser_watts.setSuffix(" W")
        owner.spot_input = FloatStepperBox()
        owner.spot_input.setRange(0.01, 2.0)
        owner.spot_input.setDecimals(3)
        owner.spot_input.setValue(0.100)
        owner.spot_input.setSuffix(" mm")
        depth_grid.addWidget(QLabel("Laser"), 0, 0)
        depth_grid.addWidget(owner.laser_watts, 0, 1)
        depth_grid.addWidget(QLabel("Spot"), 0, 2)
        depth_grid.addWidget(owner.spot_input, 0, 3)
        layout.addLayout(depth_grid)

        for field in (
            owner.laser_watts,
            owner.spot_input,
            owner.power_slider,
            owner.feed_rate,
            owner.passes_input,
            owner.threshold_input,
            owner.width_input,
            owner.height_input,
            owner.resolution_input,
        ):
            field.valueChanged.connect(owner.events.refresh_depth_view_requested)
        for field in (owner.feed_rate, owner.passes_input):
            field.valueChanged.connect(owner.events.passes_changed)
        # Keyboard steps regenerate immediately; mouse drags wait for release.
        owner.power_slider.valueChanged.connect(
            lambda value: None if owner.power_slider.isSliderDown() else owner.events.passes_changed.emit(value)
        )
        owner.power_slider.sliderReleased.connect(lambda: owner.events.passes_changed.emit(owner.power_slider.value()))
        owner.path_order.currentIndexChanged.connect(owner.events.passes_changed)

        air_row = QHBoxLayout()
        owner.air_toggle = QCheckBox("Air assist")
        owner.air_toggle.setToolTip(
            "Air assist. Connected: switches the output on/off now (M8/M7 on, M9 off).\n"
            "Also adds the on/off commands to G-code you generate.\n"
            "Resets and disconnects turn the output off."
        )
        owner.air_output = PopupField()
        owner.air_output.addItem("M8 · flood", "M8")
        owner.air_output.addItem("M7 · mist", "M7")
        owner.air_output.setToolTip(
            "Which GRBL coolant output your air pump/valve is wired to. M8 is the common one.\n"
            "M7 needs a firmware built with ENABLE_M7. M9 switches off both outputs."
        )
        owner.air_toggle.toggled.connect(owner.events.air_assist_toggled)
        owner.air_output.currentIndexChanged.connect(owner.events.air_output_changed)
        air_row.addWidget(owner.air_toggle)
        air_row.addStretch()
        air_row.addWidget(owner.air_output)
        layout.addLayout(air_row)

        owner.test_enable = QCheckBox("Enable test fire")
        owner.test_enable.setToolTip("Enable the low-power (1%) hold-to-fire laser test")
        owner.test_enable.toggled.connect(owner._update_controls)
        owner.test_button = QPushButton("Hold: 1% test")
        owner.test_button.setObjectName("warningButton")
        owner.test_button.pressed.connect(owner.events.start_laser_test_requested)
        owner.test_button.released.connect(owner.events.stop_laser_test_requested)
        test_row = QHBoxLayout()
        test_row.addWidget(owner.test_enable)
        test_row.addWidget(owner.test_button, 1)
        layout.addLayout(test_row)

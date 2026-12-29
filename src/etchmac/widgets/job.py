from __future__ import annotations

from PyQt6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QPushButton

from .card import Card


class JobCard(Card):
    def __init__(self, owner) -> None:
        super().__init__("Job")
        layout = self.body
        owner.progress_bar = QProgressBar()
        owner.progress_bar.setRange(0, 100)
        owner.job_detail_label = QLabel("No active job")
        layout.addWidget(owner.progress_bar)
        layout.addWidget(owner.job_detail_label)

        row = QHBoxLayout()
        owner.start_button = QPushButton("Start job")
        owner.start_button.setObjectName("primaryButton")
        owner.pause_button = QPushButton("Pause")
        owner.abort_button = QPushButton("Abort")
        owner.abort_button.setObjectName("dangerButton")
        owner.start_button.clicked.connect(owner.start_job)
        owner.frame_button = QPushButton("Frame")
        owner.frame_button.setToolTip("Trace the job outline with the laser off to check placement")
        owner.frame_button.clicked.connect(owner.frame_job)
        owner.pause_button.clicked.connect(owner.toggle_pause)
        owner.abort_button.clicked.connect(owner.abort_job)
        row.addWidget(owner.frame_button)
        row.addWidget(owner.start_button, 1)
        row.addWidget(owner.pause_button)
        row.addWidget(owner.abort_button)
        layout.addLayout(row)

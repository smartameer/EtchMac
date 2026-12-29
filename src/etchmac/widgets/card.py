from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPalette, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..appearance import is_dark


def _card_colours(palette: QPalette) -> tuple[QColor, QColor, QColor]:
    """Body fill, header fill and divider colour for a card drawn from the system palette."""
    window = palette.color(QPalette.ColorRole.Window)
    dark = is_dark(palette)
    fill = window.lighter(128) if dark else window.darker(104)
    header_fill = window.lighter(140) if dark else window.darker(109)
    border = palette.color(QPalette.ColorRole.Mid)
    border.setAlpha(150)
    return fill, header_fill, border


class Card(QFrame):
    """Grouped content card: title header, divider, padded body. Colours come from the system palette."""

    RADIUS = 9.0

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.header_bar = QWidget()
        self._header_layout = QHBoxLayout(self.header_bar)
        self._header_layout.setContentsMargins(14, 9, 14, 9)
        self.header = QLabel(title)
        header_font = self.header.font()
        header_font.setBold(True)
        self.header.setFont(header_font)
        self._header_layout.addWidget(self.header)
        self._header_layout.addStretch(1)
        outer.addWidget(self.header_bar)

        body = QWidget()
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(14, 12, 14, 14)
        self.body.setSpacing(10)
        outer.addWidget(body)

    def add_header_widget(self, widget: QWidget) -> None:
        """Place a widget at the right end of the card header."""
        self._header_layout.addWidget(widget)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill, header_fill, border = _card_colours(self.palette())

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        outline = QPainterPath()
        outline.addRoundedRect(rect, self.RADIUS, self.RADIUS)
        painter.fillPath(outline, fill)

        header_height = self.header_bar.geometry().bottom() + 1
        painter.save()
        painter.setClipPath(outline)
        painter.fillRect(QRectF(0, 0, self.width(), header_height), header_fill)
        painter.restore()

        painter.setPen(QPen(border, 1))
        painter.drawLine(QPointF(0.5, header_height), QPointF(self.width() - 0.5, header_height))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(outline)

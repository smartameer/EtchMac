from __future__ import annotations

import math

from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFontDatabase, QPainter, QPalette, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from ..appearance import is_dark
from .preview_view import PreviewView

# (step in mm, number of minor subdivisions) candidates, smallest first.
_RULER_STEPS: list[tuple[float, int]] = [
    (mantissa * 10.0**exponent, subdivisions)
    for exponent in range(-3, 6)
    for mantissa, subdivisions in ((1, 5), (2, 4), (5, 5))
]


class RulerWidget(QWidget):
    """Millimetre ruler that follows a PreviewView. Y values grow upwards, like the machine."""

    THICKNESS = 26

    def __init__(
        self, view: PreviewView, orientation: Qt.Orientation, mirrored: bool = False, edge_origin: bool = False
    ) -> None:
        super().__init__()
        self.view = view
        self.orientation = orientation
        self.horizontal = orientation == Qt.Orientation.Horizontal
        self.mirrored = mirrored
        self.edge_origin = edge_origin
        self.marker_value: float | None = None
        self.span: tuple[float, float, str] | None = None
        if self.horizontal:
            self.setFixedHeight(self.THICKNESS)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        else:
            self.setFixedWidth(self.THICKNESS + 4)
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        view.viewChanged.connect(self.update)

    def set_marker_value(self, value: float | None) -> None:
        self.marker_value = value
        self.update()

    def set_span(self, start: float | None, end: float | None = None, text: str = "") -> None:
        self.span = None if start is None or end is None else (start, end, text)
        self.update()

    def _origin(self) -> float:
        """Scene value (or machine Y) that reads as 0; the view's bottom-left corner when edge_origin is set."""
        if not self.edge_origin:
            return 0.0
        if self.horizontal:
            return self.view.mapToScene(QPoint(0, 0)).x()
        return -self.view.mapToScene(QPoint(0, self.height())).y()

    @staticmethod
    def _pick_step(pixels_per_mm: float, minimum_pixels: float = 64.0) -> tuple[float, int]:
        for step, subdivisions in _RULER_STEPS:
            if step * pixels_per_mm >= minimum_pixels:
                return step, subdivisions
        return _RULER_STEPS[-1]

    @staticmethod
    def _label(value: float, step: float) -> str:
        decimals = max(0, -math.floor(math.log10(step) + 1e-9))
        text = f"{value:.{decimals}f}"
        return "0" if float(text) == 0 else text

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        palette = self.palette()
        background = palette.color(QPalette.ColorRole.Window)
        tick_color = QColor("#ffffff") if is_dark(palette) else QColor("#1d1d1f")
        text_color = palette.color(QPalette.ColorRole.PlaceholderText)
        origin_color = palette.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Highlight)
        painter.fillRect(self.rect(), background)
        pixels_per_mm = abs(self.view.transform().m11())
        if pixels_per_mm <= 0 or not math.isfinite(pixels_per_mm):
            return

        step, subdivisions = self._pick_step(pixels_per_mm)
        minor = step / subdivisions
        draw_minor = minor * pixels_per_mm >= 5

        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        font.setPointSizeF(max(8.0, self.font().pointSizeF() - 2))
        painter.setFont(font)
        length = self.width() if not self.horizontal else self.height()
        origin = self._origin()

        if self.horizontal:
            first = self.view.mapToScene(QPoint(0, 0)).x() - origin
            last = self.view.mapToScene(QPoint(self.width(), 0)).x() - origin
        else:
            # Machine Y is the negated scene Y, so the bottom of the view is the smallest value.
            first = -self.view.mapToScene(QPoint(0, self.height())).y() - origin
            last = -self.view.mapToScene(QPoint(0, 0)).y() - origin

        start = math.floor(first / minor) * minor
        count = int(round((last - start) / minor)) + 2
        # Guard against absurd loops if the view is degenerate.
        count = max(0, min(count, 4_000))

        for index in range(count):
            value = start + index * minor
            major = abs(value / step - round(value / step)) < 1e-6
            if not major and not draw_minor:
                continue
            if self.horizontal:
                position = self.view.mapFromScene(QPointF(origin + value, 0)).x()
            else:
                position = self.view.mapFromScene(QPointF(0, -(origin + value))).y()
            is_origin = major and abs(value) < step * 1e-6
            painter.setPen(QPen(origin_color if is_origin else tick_color, 1))
            tick = length - 1 if major else length * 0.35
            if self.horizontal:
                if self.mirrored:
                    painter.drawLine(position, 0, position, int(tick))
                else:
                    painter.drawLine(position, int(length - tick), position, length)
            else:
                painter.drawLine(int(length - tick), position, length, position)
            if major:
                painter.setPen(origin_color if is_origin else text_color)
                text = self._label(value, step)
                if self.horizontal:
                    painter.drawText(position + 3, 1, 60, self.height() - 4, Qt.AlignmentFlag.AlignTop, text)
                else:
                    painter.save()
                    painter.translate(1, position - 3)
                    painter.rotate(-90)
                    painter.drawText(0, 0, 60, self.width() - 4, Qt.AlignmentFlag.AlignTop, text)
                    painter.restore()

        if self.marker_value is not None:
            red = QColor("#ff3b30")
            text = f"{self.marker_value - self._origin():.3f}"
            painter.setBrush(red)
            painter.setPen(QPen(red, 1))
            if self.horizontal:
                position = self.view.mapFromScene(QPointF(self.marker_value, 0)).x()
                painter.drawEllipse(QPointF(position, length / 2), 4, 4)
                painter.drawText(position + 7, 0, 80, self.height(), Qt.AlignmentFlag.AlignVCenter, text)
            else:
                position = self.view.mapFromScene(QPointF(0, -self.marker_value)).y()
                painter.drawEllipse(QPointF(length / 2, position), 4, 4)
                painter.save()
                painter.translate(1, position + 7)
                painter.rotate(-90)
                painter.drawText(0, 0, 80, self.width() - 4, Qt.AlignmentFlag.AlignTop, text)
                painter.restore()
            painter.setBrush(Qt.BrushStyle.NoBrush)

        if self.span is not None:
            start, end, text = self.span
            if self.horizontal:
                first = self.view.mapFromScene(QPointF(start, 0)).x()
                last = self.view.mapFromScene(QPointF(end, 0)).x()
            else:
                first = self.view.mapFromScene(QPointF(0, -start)).y()
                last = self.view.mapFromScene(QPointF(0, -end)).y()
            middle = (first + last) / 2
            label_length = painter.fontMetrics().horizontalAdvance(text) + 8
            painter.setPen(QPen(QColor("#ff3b30"), 1))
            if self.horizontal:
                rect = QRectF(middle - label_length / 2, 0, label_length, self.height())
                painter.fillRect(rect, background)
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
            else:
                painter.save()
                painter.translate(0, middle)
                painter.rotate(-90)
                rect = QRectF(-label_length / 2, 0, label_length, self.width())
                painter.fillRect(rect, background)
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
                painter.restore()

        painter.setPen(QPen(palette.color(QPalette.ColorRole.Mid), 1))
        if self.horizontal:
            edge = 0 if self.mirrored else self.height() - 1
            painter.drawLine(0, edge, self.width(), edge)
        else:
            painter.drawLine(self.width() - 1, 0, self.width() - 1, self.height())

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QMouseEvent, QPainter, QPainterPath, QPalette, QPen
from PyQt6.QtWidgets import QAbstractSpinBox, QComboBox, QDoubleSpinBox, QSpinBox, QWidget

from ..appearance import field_colours, is_dark


class JoystickPad(QWidget):
    """Round jog pad: four chevron sectors around a Home button."""

    jog = pyqtSignal(str)  # "x+", "x-", "y+", "y-"
    homeRequested = pyqtSignal()  # noqa: N815

    # name -> (centre angle in degrees counter-clockwise from east, clockwise chevron rotation, tooltip)
    _SECTORS = {
        "y+": (90.0, 0.0, "Jog Y+"),
        "x+": (0.0, 90.0, "Jog X+"),
        "y-": (270.0, 180.0, "Jog Y−"),
        "x-": (180.0, 270.0, "Jog X−"),
    }

    def __init__(self, size: int = 150) -> None:
        super().__init__()
        self.setFixedSize(size, size)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover: str | None = None
        self._pressed: str | None = None

    # -- geometry -----------------------------------------------------------------
    def _radii(self) -> tuple[float, float]:
        outer = min(self.width(), self.height()) / 2 - 2
        return outer, outer * 0.36

    def _region_at(self, point: QPointF) -> str | None:
        outer, inner = self._radii()
        dx = point.x() - self.width() / 2
        dy = point.y() - self.height() / 2
        distance = math.hypot(dx, dy)
        if distance <= inner:
            return "home"
        if distance > outer:
            return None
        angle = math.degrees(math.atan2(-dy, dx)) % 360
        if 45 <= angle < 135:
            return "y+"
        if 135 <= angle < 225:
            return "x-"
        if 225 <= angle < 315:
            return "y-"
        return "x+"

    def _sector_path(self, centre_angle: float) -> QPainterPath:
        outer, inner = self._radii()
        centre = QPointF(self.width() / 2, self.height() / 2)
        gap = 3.0
        start = centre_angle - 45 + gap
        span = 90 - 2 * gap
        outer_rect = QRectF(centre.x() - outer, centre.y() - outer, outer * 2, outer * 2)
        ring = inner + 3
        inner_rect = QRectF(centre.x() - ring, centre.y() - ring, ring * 2, ring * 2)
        path = QPainterPath()
        path.arcMoveTo(outer_rect, start)
        path.arcTo(outer_rect, start, span)
        path.arcTo(inner_rect, start + span, -span)
        path.closeSubpath()
        return path

    # -- painting -----------------------------------------------------------------
    def _group(self) -> QPalette.ColorGroup:
        return QPalette.ColorGroup.Active if self.isEnabled() else QPalette.ColorGroup.Disabled

    def _fill_for(self, region: str) -> QColor:
        palette = self.palette()
        base = palette.color(self._group(), QPalette.ColorRole.Button)
        if not self.isEnabled():
            return base
        if self._pressed == region:
            return palette.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Highlight)
        if self._hover == region:
            return base.lighter(125) if base.lightness() < 128 else base.darker(108)
        return base

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer, inner = self._radii()
        centre = QPointF(self.width() / 2, self.height() / 2)
        palette = self.palette()
        border = palette.color(QPalette.ColorRole.Mid)
        icon = palette.color(self._group(), QPalette.ColorRole.ButtonText)

        for name, (angle, rotation, _tip) in self._SECTORS.items():
            painter.setPen(QPen(border, 1))
            painter.setBrush(self._fill_for(name))
            painter.drawPath(self._sector_path(angle))

            # Chevron in the middle of the sector.
            middle = (outer + inner + 3) / 2
            size = outer * 0.13
            painter.save()
            painter.translate(
                centre.x() + middle * math.cos(math.radians(angle)),
                centre.y() - middle * math.sin(math.radians(angle)),
            )
            painter.rotate(rotation)
            pen = QPen(icon, 2.4)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPolyline([QPointF(-size, size * 0.5), QPointF(0, -size * 0.5), QPointF(size, size * 0.5)])
            painter.restore()

        # Home button.
        painter.setPen(QPen(border, 1))
        painter.setBrush(self._fill_for("home"))
        painter.drawEllipse(centre, inner, inner)

        unit = inner * 0.5
        painter.save()
        painter.translate(centre)
        pen = QPen(icon, 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        house = QPainterPath()
        house.moveTo(-1.0 * unit, -0.05 * unit)
        house.lineTo(0, -0.95 * unit)
        house.lineTo(1.0 * unit, -0.05 * unit)
        house.moveTo(-0.7 * unit, -0.3 * unit)
        house.lineTo(-0.7 * unit, 0.8 * unit)
        house.lineTo(0.7 * unit, 0.8 * unit)
        house.lineTo(0.7 * unit, -0.3 * unit)
        house.moveTo(-0.2 * unit, 0.8 * unit)
        house.lineTo(-0.2 * unit, 0.3 * unit)
        house.lineTo(0.2 * unit, 0.3 * unit)
        house.lineTo(0.2 * unit, 0.8 * unit)
        painter.drawPath(house)
        painter.restore()

    # -- interaction --------------------------------------------------------------
    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        region = self._region_at(event.position())
        if region != self._hover:
            self._hover = region
            if region == "home":
                self.setToolTip("Return to X0 Y0")
            elif region:
                self.setToolTip(self._SECTORS[region][2])
            else:
                self.setToolTip("")
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = None
        self._pressed = None
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._pressed = self._region_at(event.position())
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        pressed, self._pressed = self._pressed, None
        self.update()
        if event.button() != Qt.MouseButton.LeftButton or not self.isEnabled() or pressed is None:
            return
        if self._region_at(event.position()) != pressed:
            return
        if pressed == "home":
            self.homeRequested.emit()
        else:
            self.jog.emit(pressed)


class _StepperMixin:
    """Spin box whose up/down steppers are drawn inside its rounded field."""

    STEPPER_WIDTH = 22

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        colour = QColor("#98989d" if is_dark(self.palette()) else "#6e6e73")
        if not self.isEnabled():
            colour.setAlphaF(0.4)
        painter.setPen(QPen(colour, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        cx = self.width() - self.STEPPER_WIDTH / 2 - 2
        top_y = self.height() / 2 - 4
        bottom_y = self.height() / 2 + 4
        for tip_y, base_y in ((top_y - 1.5, top_y + 1.5), (bottom_y + 1.5, bottom_y - 1.5)):
            chevron = QPainterPath()
            chevron.moveTo(cx - 3.5, base_y)
            chevron.lineTo(cx, tip_y)
            chevron.lineTo(cx + 3.5, base_y)
            painter.drawPath(chevron)
        painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.position().x() >= self.width() - self.STEPPER_WIDTH:
            if event.position().y() < self.height() / 2:
                self.stepUp()
            else:
                self.stepDown()
            event.accept()
            return
        super().mousePressEvent(event)


class IntStepperBox(_StepperMixin, QSpinBox):
    """Integer spin box with drawn steppers."""


class FloatStepperBox(_StepperMixin, QDoubleSpinBox):
    """Decimal spin box with drawn steppers."""


class PopupField(QComboBox):
    """Combo box drawn as a rounded field with a circular up/down chevron."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(30)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = self.palette()
        group = QPalette.ColorGroup.Active if self.isEnabled() else QPalette.ColorGroup.Disabled
        dark = is_dark(palette)
        background, border = field_colours(palette)

        frame = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(border), 1))
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(frame, 7, 7)

        text_rect = QRectF(frame.left() + 10, frame.top(), frame.width() - 10 - 36, frame.height())
        ink = palette.color(group, QPalette.ColorRole.ButtonText)
        painter.setPen(ink)
        painter.drawText(text_rect, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), self.currentText())

        circle = QRectF(0, 0, 20, 20)
        circle.moveCenter(QPointF(frame.right() - 15, frame.center().y()))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#3a3a3c" if dark else "#e5e5ea"))
        painter.drawEllipse(circle)

        cx, cy = circle.center().x(), circle.center().y()
        painter.setPen(QPen(ink, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        up = QPainterPath()
        up.moveTo(cx - 3.5, cy - 1)
        up.lineTo(cx, cy - 4)
        up.lineTo(cx + 3.5, cy - 1)
        down = QPainterPath()
        down.moveTo(cx - 3.5, cy + 1)
        down.lineTo(cx, cy + 4)
        down.lineTo(cx + 3.5, cy + 1)
        painter.drawPath(up)
        painter.drawPath(down)
        painter.end()

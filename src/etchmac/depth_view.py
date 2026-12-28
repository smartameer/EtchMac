from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QPainter, QPalette, QPen, QPolygonF
from PyQt6.QtWidgets import QWidget

from .depth import DepthMap

HEIGHT_FRACTION = 0.12  # tallest cut drawn as this fraction of the artwork size (display only)
BORDER_COLOUR = QColor(120, 120, 120)
AXIS_COLOUR = QColor(200, 200, 200)


def _wall_shades(base: QColor) -> dict[str, QColor]:
    return {
        "left": QColor(base).lighter(125),
        "right": QColor(base).lighter(150),
        "up": QColor(base).lighter(115),
        "down": QColor(base).lighter(175),
    }


def _nice_step(length: float) -> float:
    raw = length / 5
    if raw <= 0:
        return 1.0
    magnitude = 10 ** math.floor(math.log10(raw))
    for multiple in (1, 2, 5, 10):
        if multiple * magnitude >= raw:
            return multiple * magnitude
    return magnitude


class DepthView(QWidget):
    """Orthographic 3D view of an engraving depth map. Drag to rotate."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._map: DepthMap | None = None
        self._message = ""
        self._yaw = math.radians(-35)
        self._pitch = math.radians(50)
        self._drag_position: QPointF | None = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def show_depth(self, depth_map: DepthMap) -> None:
        self._map = depth_map
        self._message = ""
        self.update()

    def show_message(self, text: str) -> None:
        self._map = None
        self._message = text
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), self.palette().color(QPalette.ColorRole.Base))
        depth = self._map
        if depth is None or not depth.rows or not depth.rows[0]:
            painter.setPen(self.palette().color(QPalette.ColorRole.PlaceholderText))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._message)
            return

        exaggeration = 0.0
        if depth.max_depth_mm > 0:
            exaggeration = HEIGHT_FRACTION * max(depth.width_mm, depth.height_mm) / depth.max_depth_mm
        faces = self._faces(depth, exaggeration, self.palette().color(QPalette.ColorRole.WindowText))
        rulers, labels = self._rulers(depth, exaggeration)
        ruler_lines = [(self._project(*a)[:2], self._project(*b)[:2], colour) for a, b, colour in rulers]
        label_points = [(text, self._project(*point)[:2]) for text, point in labels]
        all_points = (
            [point for _, points, _ in faces for point in points]
            + [point for start, end, _ in ruler_lines for point in (start, end)]
            + [point for _, point in label_points]
        )

        min_u = min(point[0] for point in all_points)
        max_u = max(point[0] for point in all_points)
        min_v = min(point[1] for point in all_points)
        max_v = max(point[1] for point in all_points)
        span_u = max(max_u - min_u, 1e-6)
        span_v = max(max_v - min_v, 1e-6)
        margin = 40
        scale = min((self.width() - 2 * margin) / span_u, (self.height() - 2 * margin) / span_v)
        centre_u = (min_u + max_u) / 2
        centre_v = (min_v + max_v) / 2

        def to_screen(point: tuple[float, float]) -> QPointF:
            return QPointF(
                self.width() / 2 + (point[0] - centre_u) * scale,
                self.height() / 2 - (point[1] - centre_v) * scale,
            )

        painter.setPen(Qt.PenStyle.NoPen)
        for _, points, colour in faces:
            painter.setPen(QPen(colour, 0.6))
            painter.setBrush(colour)
            painter.drawPolygon(QPolygonF([to_screen(point) for point in points]))

        painter.setBrush(Qt.BrushStyle.NoBrush)
        for start, end, colour in ruler_lines:
            painter.setPen(QPen(colour, 1.2))
            painter.drawLine(to_screen(start), to_screen(end))
        painter.setPen(self.palette().color(QPalette.ColorRole.PlaceholderText))
        for text, point in label_points:
            painter.drawText(to_screen(point) + QPointF(4, -4), text)

        painter.setPen(self.palette().color(QPalette.ColorRole.PlaceholderText))
        painter.drawText(
            12,
            22,
            f"Max depth {depth.max_depth_mm:.3f} mm",
        )
        painter.drawText(12, 40, f"Height exaggerated {exaggeration:.0f}x (display only)")

    def _faces(
        self, depth: DepthMap, exaggeration: float, base: QColor
    ) -> list[tuple[float, list[tuple[float, float]], QColor]]:
        shades = _wall_shades(base)
        rows = depth.rows
        cell_width = depth.width_mm / len(rows[0])
        cell_height = depth.height_mm / len(rows)
        faces = []
        for row_index, row in enumerate(rows):
            for column_index, value in enumerate(row):
                if value <= 0:
                    continue
                left = column_index * cell_width - depth.width_mm / 2
                right = left + cell_width
                top = depth.height_mm / 2 - row_index * cell_height
                bottom = top - cell_height
                z = -value * exaggeration
                quads = [([(left, top, z), (right, top, z), (right, bottom, z), (left, bottom, z)], base)]
                if self._neighbour(rows, row_index, column_index - 1) < value:
                    quads.append(
                        ([(left, top, z), (left, bottom, z), (left, bottom, 0.0), (left, top, 0.0)], shades["left"])
                    )
                if self._neighbour(rows, row_index, column_index + 1) < value:
                    quads.append(
                        (
                            [(right, top, z), (right, bottom, z), (right, bottom, 0.0), (right, top, 0.0)],
                            shades["right"],
                        )
                    )
                if self._neighbour(rows, row_index - 1, column_index) < value:
                    quads.append(([(left, top, z), (right, top, z), (right, top, 0.0), (left, top, 0.0)], shades["up"]))
                if self._neighbour(rows, row_index + 1, column_index) < value:
                    quads.append(
                        (
                            [(left, bottom, z), (right, bottom, z), (right, bottom, 0.0), (left, bottom, 0.0)],
                            shades["down"],
                        )
                    )
                for quad, shade in quads:
                    projected = [self._project(*corner) for corner in quad]
                    away = sum(point[2] for point in projected) / 4
                    faces.append((away, [point[:2] for point in projected], shade))
        faces.sort(key=lambda face: face[0], reverse=True)  # farthest first
        return faces

    @staticmethod
    def _neighbour(rows: list[list[float]], row: int, column: int) -> float:
        if 0 <= row < len(rows) and 0 <= column < len(rows[0]):
            return rows[row][column]
        return 0.0

    @staticmethod
    def _rulers(
        depth: DepthMap, exaggeration: float
    ) -> tuple[list[tuple[tuple[float, float, float], tuple[float, float, float], QColor]], list]:
        left, right = -depth.width_mm / 2, depth.width_mm / 2
        bottom, top = -depth.height_mm / 2, depth.height_mm / 2
        z_end = -depth.max_depth_mm * exaggeration
        tick = 0.03 * max(depth.width_mm, depth.height_mm)
        lines = [
            ((left, top, 0.0), (right, top, 0.0), BORDER_COLOUR),
            ((right, top, 0.0), (right, bottom, 0.0), BORDER_COLOUR),
            ((left, bottom, 0.0), (right, bottom, 0.0), AXIS_COLOUR),
            ((left, bottom, 0.0), (left, top, 0.0), AXIS_COLOUR),
            ((left, bottom, 0.0), (left, bottom, z_end), AXIS_COLOUR),
        ]
        labels = [
            ("0", (left, bottom, 0.0)),
            (f"X {depth.width_mm:.1f} mm", (right, bottom, 0.0)),
            (f"Y {depth.height_mm:.1f} mm", (left, top, 0.0)),
            (f"Z {depth.max_depth_mm:.3f} mm", (left, bottom, z_end)),
        ]
        step_x = _nice_step(depth.width_mm)
        value = step_x
        while value < depth.width_mm - 1e-9:
            x = left + value
            lines.append(((x, bottom, 0.0), (x, bottom - tick, 0.0), AXIS_COLOUR))
            labels.append((f"{value:g}", (x, bottom - tick, 0.0)))
            value += step_x
        step_y = _nice_step(depth.height_mm)
        value = step_y
        while value < depth.height_mm - 1e-9:
            y = bottom + value
            lines.append(((left, y, 0.0), (left - tick, y, 0.0), AXIS_COLOUR))
            labels.append((f"{value:g}", (left - tick, y, 0.0)))
            value += step_y
        return lines, labels

    def _project(self, x: float, y: float, z: float) -> tuple[float, float, float]:
        cos_yaw, sin_yaw = math.cos(self._yaw), math.sin(self._yaw)
        cos_pitch, sin_pitch = math.cos(self._pitch), math.sin(self._pitch)
        rotated_x = x * cos_yaw - y * sin_yaw
        rotated_y = x * sin_yaw + y * cos_yaw
        screen_u = rotated_x
        screen_v = z * cos_pitch + rotated_y * sin_pitch
        away = rotated_y * cos_pitch - z * sin_pitch
        return screen_u, screen_v, away

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_position = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_position is None:
            return
        delta = event.position() - self._drag_position
        self._drag_position = event.position()
        self._yaw += delta.x() * 0.01
        self._pitch = min(1.5, max(0.1, self._pitch + delta.y() * 0.01))
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_position = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

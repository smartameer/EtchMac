from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtWidgets import QGraphicsView


class PreviewView(QGraphicsView):
    """Zoomable/pannable scene view that tells the rulers when the visible area changes."""

    viewChanged = pyqtSignal()  # noqa: N815
    selectionChanged = pyqtSignal(QRectF)  # noqa: N815
    selectionFinished = pyqtSignal()  # noqa: N815

    selecting = False
    resize_only = False  # corner/edge handles only, no new box or move
    keep_aspect = False  # corners only, drag keeps proportions
    _selection: QRectF | None = None
    _drag_mode = ""  # "new", "move", or edge letters such as "lt"
    _press_pos: QPointF | None = None
    _start_rect: QRectF | None = None
    _CURSORS = {
        "lt": Qt.CursorShape.SizeFDiagCursor,
        "rb": Qt.CursorShape.SizeFDiagCursor,
        "rt": Qt.CursorShape.SizeBDiagCursor,
        "lb": Qt.CursorShape.SizeBDiagCursor,
        "l": Qt.CursorShape.SizeHorCursor,
        "r": Qt.CursorShape.SizeHorCursor,
        "t": Qt.CursorShape.SizeVerCursor,
        "b": Qt.CursorShape.SizeVerCursor,
        "move": Qt.CursorShape.SizeAllCursor,
    }

    def set_selecting(self, enabled: bool, resize_only: bool = False) -> None:
        self.selecting = enabled
        self.resize_only = resize_only
        self._drag_mode = ""
        self._selection = None
        self.setDragMode(QGraphicsView.DragMode.NoDrag if enabled else QGraphicsView.DragMode.ScrollHandDrag)
        if enabled:
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.viewport().unsetCursor()

    def set_selection(self, rect: QRectF | None) -> None:
        self._selection = rect

    def set_keep_aspect(self, enabled: bool) -> None:
        self.keep_aspect = enabled

    def _handle_at(self, pos: QPointF) -> str:
        if self._selection is None:
            return ""
        rect = self._selection
        tolerance = 12 / max(self.transform().m11(), 1e-6)  # 12 screen pixels in scene units
        edges = ""
        if abs(pos.x() - rect.left()) <= tolerance:
            edges += "l"
        elif abs(pos.x() - rect.right()) <= tolerance:
            edges += "r"
        if abs(pos.y() - rect.top()) <= tolerance:
            edges += "t"
        elif abs(pos.y() - rect.bottom()) <= tolerance:
            edges += "b"
        if self.keep_aspect and len(edges) == 1:
            return ""
        if edges:
            return edges
        return "move" if rect.contains(pos) and not self.resize_only else ""

    def _proportional_rect(self, pos: QPointF) -> QRectF:
        start = self._start_rect
        anchor_x = start.right() if "l" in self._drag_mode else start.left()
        anchor_y = start.bottom() if "t" in self._drag_mode else start.top()
        scale = max(
            abs(pos.x() - anchor_x) / max(start.width(), 1e-6),
            abs(pos.y() - anchor_y) / max(start.height(), 1e-6),
        )
        width, height = start.width() * scale, start.height() * scale
        end_x = anchor_x + (width if pos.x() >= anchor_x else -width)
        end_y = anchor_y + (height if pos.y() >= anchor_y else -height)
        return QRectF(QPointF(anchor_x, anchor_y), QPointF(end_x, end_y)).normalized()

    def _drag_rect(self, pos: QPointF) -> QRectF:
        if self._drag_mode == "new":
            return QRectF(self._press_pos, pos).normalized()
        if self._drag_mode == "move":
            return self._start_rect.translated(pos - self._press_pos)
        if self.keep_aspect:
            return self._proportional_rect(pos)
        left, right = self._start_rect.left(), self._start_rect.right()
        top, bottom = self._start_rect.top(), self._start_rect.bottom()
        if "l" in self._drag_mode:
            left = pos.x()
        if "r" in self._drag_mode:
            right = pos.x()
        if "t" in self._drag_mode:
            top = pos.y()
        if "b" in self._drag_mode:
            bottom = pos.y()
        return QRectF(QPointF(left, top), QPointF(right, bottom)).normalized()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.selecting and event.button() == Qt.MouseButton.LeftButton:
            pos = self.mapToScene(event.position().toPoint())
            self._press_pos = pos
            handle = self._handle_at(pos)
            if handle:
                self._drag_mode = handle
                self._start_rect = QRectF(self._selection)
            elif not self.resize_only:
                self._drag_mode = "new"
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if not self.selecting:
            super().mouseMoveEvent(event)
            return
        pos = self.mapToScene(event.position().toPoint())
        if self._drag_mode:
            self._selection = self._drag_rect(pos)
            self.selectionChanged.emit(self._selection)
            return
        handle = self._handle_at(pos)
        self.viewport().setCursor(self._CURSORS.get(handle, Qt.CursorShape.CrossCursor))

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._drag_mode:
            self._drag_mode = ""
            self.selectionFinished.emit()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802
        if self.selecting:
            return
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)
        self.viewChanged.emit()

    def scrollContentsBy(self, dx: int, dy: int) -> None:  # noqa: N802
        super().scrollContentsBy(dx, dy)
        self.viewChanged.emit()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.viewChanged.emit()

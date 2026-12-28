from __future__ import annotations

import json
import math
import sys
from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QImage, QKeySequence, QPainter, QPalette, QPen, QPixmap, QTextCursor
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QGraphicsItem,
    QGraphicsItemGroup,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QGridLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QVBoxLayout,
    QWidget,
)

from ...widgets import RulerWidget
from .editor_items import (
    DEFAULT_IMAGE_WIDTH_MM,
    MAX_IMAGE_PX,
    ImageItem,
    LineItem,
    ShapeItem,
    TextItem,
    group_items,
    item_from_dict,
    item_to_dict,
    iter_items,
    recolour,
    rotate_items,
    scene_outline,
    top_level,
    ungroup_items,
)
from .editor_toolbar import LINE_WIDTHS_MM, EditorToolbar, menu_style
from .sf_symbols import refresh_symbol_buttons

MIN_SIZE_MM = 2.0
DEFAULT_SHAPE_MM = 20.0
DEFAULT_STORE_PATH = Path.home() / "Library" / "Application Support" / "EtchMac" / "editor.json"
SAVE_DELAY_MS = 400
HISTORY_DELAY_MS = 300
HISTORY_LIMIT = 100
PASTE_STEP_MM = 10.0
NUDGE_MM = 0.25
NUDGE_SHIFT_MM = 1.0
_MIN_PIXELS_PER_MM = 0.2
_MAX_PIXELS_PER_MM = 40.0
_ARROW_OFFSETS = {
    Qt.Key.Key_Left: (-1, 0),
    Qt.Key.Key_Right: (1, 0),
    Qt.Key.Key_Up: (0, -1),
    Qt.Key.Key_Down: (0, 1),
}
ROTATE_STEP_DEG = 90.0
EXPORT_NAME = "editor-export.png"
EXPORT_PX_PER_MM = 10.0
EXPORT_MAX_PX = 6000.0
EXPORT_MARGIN_MM = 5.0


def _constrain(origin: QPointF, point: QPointF, tool: str) -> QPointF:
    """Shift-lock: squares and circles for shapes, 45 degree steps for lines."""
    dx, dy = point.x() - origin.x(), point.y() - origin.y()
    if tool == "line":
        length = math.hypot(dx, dy)
        step = math.pi / 4
        angle = round(math.atan2(dy, dx) / step) * step
        return QPointF(origin.x() + length * math.cos(angle), origin.y() + length * math.sin(angle))
    side = max(abs(dx), abs(dy))
    return QPointF(origin.x() + math.copysign(side, dx), origin.y() + math.copysign(side, dy))


def _command_for(event) -> str | None:
    """Maps a key press to an editor command. Cmd on macOS is the Control modifier in Qt."""
    if event.matches(QKeySequence.StandardKey.Copy):
        return "copy"
    if event.matches(QKeySequence.StandardKey.Paste):
        return "paste"
    if event.matches(QKeySequence.StandardKey.SelectAll):
        return "select_all"
    if not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
        return None
    shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
    key = event.key()
    if key == Qt.Key.Key_G:
        return "ungroup" if shift else "group"
    if key == Qt.Key.Key_D:
        return "duplicate"
    if key == Qt.Key.Key_R:
        return "rotate_all" if shift else "rotate"
    return None


class EditorCanvas(QGraphicsView):
    tool_changed = pyqtSignal(str)
    viewChanged = pyqtSignal()  # noqa: N815
    command = pyqtSignal(str)
    context_requested = pyqtSignal(QPoint)

    def scrollContentsBy(self, dx: int, dy: int) -> None:  # noqa: N802
        super().scrollContentsBy(dx, dy)
        self.viewChanged.emit()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.viewChanged.emit()

    def event(self, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.NativeGesture and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
            self._zoom_by(1.0 + event.value())
            return True
        return super().event(event)

    def wheelEvent(self, event) -> None:  # noqa: N802
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier and event.angleDelta().y():
            self._zoom_by(math.exp(event.angleDelta().y() / 600))
            event.accept()
            return
        super().wheelEvent(event)

    def _zoom_by(self, factor: float) -> None:
        current = abs(self.transform().m11())
        if current <= 0 or not math.isfinite(factor) or factor <= 0:
            return
        target = min(max(current * factor, _MIN_PIXELS_PER_MM), _MAX_PIXELS_PER_MM)
        if target == current:
            return
        self.scale(target / current, target / current)
        self.viewChanged.emit()

    def __init__(self, scene: QGraphicsScene, parent: QWidget | None = None) -> None:
        super().__init__(scene, parent)
        self._tool = "select"
        self._origin = QPointF()
        self._draft: QGraphicsItem | None = None
        self._pointer: QPoint | None = None
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.set_tool("select")

    def set_tool(self, tool: str) -> None:
        self._tool = tool
        self.tool_changed.emit(tool)
        selecting = tool == "select"
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag if selecting else QGraphicsView.DragMode.NoDrag)
        self.setCursor(Qt.CursorShape.ArrowCursor if selecting else Qt.CursorShape.CrossCursor)

    def delete_selected(self) -> None:
        scene = self.scene()
        for item in {top_level(item) for item in scene.selectedItems()}:
            scene.removeItem(item)

    def _nudge_selected(self, key: int, step: float) -> None:
        dx, dy = _ARROW_OFFSETS[key]
        for item in self.scene().selectedItems():
            if item.parentItem() is None:
                item.moveBy(dx * step, dy * step)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: N802
        super().drawBackground(painter, rect)
        pixels_per_mm = abs(self.transform().m11())
        if pixels_per_mm <= 0 or not math.isfinite(pixels_per_mm):
            return
        # 100 mm, 50 mm and 10 mm grids. Each line sits on a multiple of its step (0, 100, 200, ...),
        # matching the ruler ticks. A finer grid is drawn only when its spacing is readable on screen.
        base = self.palette().color(QPalette.ColorRole.WindowText)
        painter.save()
        for step, alpha in ((100.0, 0.18), (50.0, 0.12), (10.0, 0.07)):
            if step * pixels_per_mm < 12:
                continue
            colour = QColor(base)
            colour.setAlphaF(alpha)
            painter.setPen(QPen(colour, 0))
            x = math.floor(rect.left() / step) * step
            while x <= rect.right():
                painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
                x += step
            y = math.floor(rect.top() / step) * step
            while y <= rect.bottom():
                painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
                y += step
        painter.restore()

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: N802
        super().drawForeground(painter, rect)
        selected = self.scene().selectedItems()
        if not selected:
            return
        accent = self.palette().color(QPalette.ColorRole.Highlight)
        painter.save()
        painter.resetTransform()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for item in selected:
            if isinstance(item, (ShapeItem, LineItem)):
                continue
            box = QRectF(self.mapFromScene(scene_outline(item)).boundingRect())
            if not isinstance(item, QGraphicsItemGroup):
                box = box.adjusted(-3, -3, 3, 3)
            painter.setPen(QPen(accent, 2))
            painter.drawRect(box)
            painter.setPen(QPen(QColor("white"), 1))
            painter.setBrush(accent)
            for corner in (box.topLeft(), box.topRight(), box.bottomLeft(), box.bottomRight()):
                painter.drawEllipse(corner, 4, 4)
            painter.setBrush(Qt.BrushStyle.NoBrush)
        self._draw_size_label(painter)
        painter.restore()

    def _size_target(self) -> QGraphicsItem | None:
        if isinstance(self._draft, (ShapeItem, LineItem)):
            return self._draft
        return next(
            (i for i in self.scene().selectedItems() if isinstance(i, (ShapeItem, LineItem)) and i.is_resizing()), None
        )

    def _draw_size_label(self, painter: QPainter) -> None:
        target = self._size_target()
        if target is None or self._pointer is None:
            return
        outline = scene_outline(target)
        text = f"{outline.width():.2f} × {outline.height():.2f} mm"
        palette = self.palette()
        box = QRectF(0, 0, painter.fontMetrics().horizontalAdvance(text) + 12, painter.fontMetrics().height() + 6)
        box.moveBottomLeft(QPointF(self._pointer.x() + 12, self._pointer.y() - 12))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(palette.color(QPalette.ColorRole.ToolTipBase))
        painter.drawRoundedRect(box, 4, 4)
        painter.setPen(palette.color(QPalette.ColorRole.ToolTipText))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._pointer = event.position().toPoint()
        if self._tool == "select" or event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        point = self.mapToScene(event.position().toPoint())
        if self._tool == "text":
            self._add_text(point)
            self.set_tool("select")
            return
        self._origin = point
        self._draft = self._make_shape(point)
        self.scene().addItem(self._draft)
        event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._pointer = event.position().toPoint()
        if self._draft is None:
            super().mouseMoveEvent(event)
            return
        point = self.mapToScene(event.position().toPoint())
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            point = _constrain(self._origin, point, self._tool)
        if isinstance(self._draft, LineItem):
            self._draft.set_points([self._origin, point])
        elif isinstance(self._draft, ShapeItem):
            self._draft.set_rect(QRectF(self._origin, point).normalized())
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._draft is None:
            super().mouseReleaseEvent(event)
            return
        draft, self._draft = self._draft, None
        if isinstance(draft, LineItem):
            start, end = draft.points()[0], draft.points()[-1]
            too_small = math.hypot(end.x() - start.x(), end.y() - start.y()) < MIN_SIZE_MM
        else:
            rect = draft.rect()
            too_small = rect.width() < MIN_SIZE_MM and rect.height() < MIN_SIZE_MM
        if too_small:
            self.scene().removeItem(draft)
        else:
            self.scene().clearSelection()
            draft.setSelected(True)
        event.accept()

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        item = self.itemAt(event.pos())
        if item is not None:
            top = top_level(item)
            if not top.isSelected():
                self.scene().clearSelection()
                top.setSelected(True)
        self.context_requested.emit(event.globalPos())

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if isinstance(self.scene().focusItem(), QGraphicsTextItem):
            super().keyPressEvent(event)
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_selected()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.set_tool("select")
            return
        if event.key() in _ARROW_OFFSETS:
            self._nudge_selected(
                event.key(), NUDGE_SHIFT_MM if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else NUDGE_MM
            )
            return
        command = _command_for(event)
        if command is not None:
            self.command.emit(command)
            return
        super().keyPressEvent(event)

    def _make_shape(self, point: QPointF) -> QGraphicsItem:
        if self._tool == "rectangle":
            return ShapeItem(QRectF(point, point), None)
        if self._tool == "circle":
            return ShapeItem(QRectF(point, point), None, oval=True)
        return LineItem([point, point], None)

    def new_text(self, content: str, point: QPointF) -> TextItem:
        text = TextItem(content, self.palette().windowText().color())
        text.setPos(point)
        return text

    def add_text_at_centre(self) -> None:
        self._add_text(self.mapToScene(self.viewport().rect().center()))

    def _add_text(self, point: QPointF) -> None:
        text = self.new_text("Text", point)
        self.scene().addItem(text)
        self.scene().clearSelection()
        text.setSelected(True)
        text.start_editing()
        self.setFocus()
        cursor = text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        text.setTextCursor(cursor)


class EditorPage(QWidget):
    send_to_playground = pyqtSignal(str)
    history_changed = pyqtSignal()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:
            refresh_symbol_buttons(self)

    def _add_shape(self, tool: str) -> None:
        centre = self.canvas.mapToScene(self.canvas.viewport().rect().center())
        half = DEFAULT_SHAPE_MM / 2
        if tool == "line":
            item = LineItem([QPointF(centre.x() - half, centre.y()), QPointF(centre.x() + half, centre.y())], None)
        else:
            rect = QRectF(centre.x() - half, centre.y() - half, DEFAULT_SHAPE_MM, DEFAULT_SHAPE_MM)
            item = ShapeItem(rect, None, oval=tool == "circle")
        self.scene.addItem(item)
        self.scene.clearSelection()
        item.setSelected(True)

    def _selected_tops(self) -> list[QGraphicsItem]:
        return [item for item in self.scene.selectedItems() if item.parentItem() is None]

    def _styled(self) -> list[QGraphicsItem]:
        return [item for item in iter_items(self._selected_tops()) if isinstance(item, (ShapeItem, LineItem))]

    def _shapes(self) -> list[ShapeItem]:
        return [item for item in iter_items(self._selected_tops()) if isinstance(item, ShapeItem)]

    def _texts(self) -> list[TextItem]:
        return [item for item in iter_items(self._selected_tops()) if isinstance(item, TextItem)]

    def _sync_text_format(self, text: TextItem) -> None:
        font = text.font()
        self.toolbar.set_text_format(
            font.family(), max(1, round(font.pointSizeF())), font.bold(), font.italic(), font.underline()
        )

    def _update_texts(self, change: Callable[[QFont], None]) -> None:
        for text in self._texts():
            font = text.font()
            change(font)
            text.setFont(font)

    def _set_font_family(self, family: str) -> None:
        self._update_texts(lambda font: font.setFamily(family))

    def _set_font_size(self, size: int) -> None:
        self._update_texts(lambda font: font.setPointSize(size))

    def _on_selection_changed(self) -> None:
        styled = self._styled()
        shapes = self._shapes()
        self.toolbar.set_fill_enabled(bool(shapes))
        self.toolbar.set_width_enabled(bool(styled))
        if shapes:
            self.toolbar.set_fill_checked(shapes[0].filled)
        if styled:
            nearest = min(range(len(LINE_WIDTHS_MM)), key=lambda i: abs(LINE_WIDTHS_MM[i] - styled[0].line_width))
            self.toolbar.set_width_index(nearest)
        texts = self._texts()
        self.toolbar.set_context(shapes=bool(styled), text=bool(texts))
        if texts:
            self._sync_text_format(texts[0])
        self._update_actions()
        self._update_rulers()
        self.history_changed.emit()

    def _update_rulers(self) -> None:
        selected = self._selected_tops()
        if not selected:
            self.horizontal_ruler.set_marker_value(None)
            self.vertical_ruler.set_marker_value(None)
            return
        rects = [scene_outline(item) for item in selected]
        bounds = rects[0]
        for rect in rects[1:]:
            bounds = bounds.united(rect)
        self.horizontal_ruler.set_marker_value(bounds.right())
        self.vertical_ruler.set_marker_value(-bounds.top())

    def _update_actions(self) -> None:
        tops = self._selected_tops()
        self.toolbar.set_rotate_enabled(bool(tops))
        self.toolbar.set_send_enabled(bool(self.scene.items()))

    def _toggle_fill(self, filled: bool) -> None:
        for shape in self._shapes():
            shape.set_filled(filled)

    def _set_line_width(self, index: int) -> None:
        if index < 0:
            return
        width = LINE_WIDTHS_MM[index]
        for item in self._styled():
            item.set_line_width(width)

    def _on_tool_changed(self, tool: str) -> None:
        self.toolbar.set_active_tool(tool)

    def _load(self) -> None:
        if not self._store_path.exists():
            return
        try:
            data = json.loads(self._store_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            print(f"Editor state not loaded: {error}", file=sys.stderr)
            return
        colour = self.canvas.palette().windowText().color()
        for entry in data.get("items", []):
            try:
                item = item_from_dict(entry, colour)
            except (KeyError, TypeError, ValueError, IndexError):
                continue
            self.scene.addItem(item)

    def _entries(self, items: list[QGraphicsItem]) -> list[dict]:
        entries = [item_to_dict(item) for item in items]
        return [entry for entry in entries if entry is not None]

    def _save(self) -> None:
        entries = self._entries([item for item in self.scene.items() if item.parentItem() is None])
        try:
            self._store_path.parent.mkdir(parents=True, exist_ok=True)
            temp = self._store_path.with_suffix(".tmp")
            temp.write_text(json.dumps({"version": 1, "items": entries}, indent=2), encoding="utf-8")
            temp.replace(self._store_path)
        except OSError as error:
            print(f"Editor autosave failed: {error}", file=sys.stderr)

    def __init__(self, parent: QWidget | None = None, store_path: Path | None = None) -> None:
        super().__init__(parent)
        self._store_path = store_path or DEFAULT_STORE_PATH
        self._clipboard: list[dict] = []
        self._paste_count = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.toolbar = EditorToolbar(self)
        layout.addWidget(self.toolbar)
        rule = QFrame(self)
        rule.setFixedHeight(1)
        rule.setStyleSheet("background: rgba(0, 0, 0, 0.35);")
        shadow = QFrame(self)
        shadow.setFixedHeight(4)
        shadow.setStyleSheet(
            "background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(0, 0, 0, 0.22), stop:1 rgba(0, 0, 0, 0));"
        )
        layout.addWidget(rule)
        layout.addWidget(shadow)

        self.scene = QGraphicsScene(self)
        self.scene.setSceneRect(QRectF(-500, -500, 1000, 1000))
        self.canvas = EditorCanvas(self.scene, self)
        self.canvas.tool_changed.connect(self._on_tool_changed)
        self.canvas.command.connect(self._run_command)
        self.canvas.context_requested.connect(self._show_context_menu)
        self.toolbar.tool_selected.connect(self.canvas.set_tool)
        self.toolbar.shape_requested.connect(self._add_shape)
        self.toolbar.image_requested.connect(self._insert_image)
        self.toolbar.text_requested.connect(self.canvas.add_text_at_centre)
        self.toolbar.fill_toggled.connect(self._toggle_fill)
        self.toolbar.line_width_selected.connect(self._set_line_width)
        self.toolbar.font_selected.connect(self._set_font_family)
        self.toolbar.font_size_selected.connect(self._set_font_size)
        self.toolbar.bold_toggled.connect(lambda on: self._update_texts(lambda font: font.setBold(on)))
        self.toolbar.italic_toggled.connect(lambda on: self._update_texts(lambda font: font.setItalic(on)))
        self.toolbar.underline_toggled.connect(lambda on: self._update_texts(lambda font: font.setUnderline(on)))
        self.toolbar.rotate_requested.connect(lambda: self._run_command("rotate"))
        self.toolbar.send_requested.connect(self._send_to_playground)
        self.scene.selectionChanged.connect(self._on_selection_changed)
        self.scene.focusItemChanged.connect(lambda *_: self._on_selection_changed())
        self.horizontal_ruler = RulerWidget(self.canvas, Qt.Orientation.Horizontal, mirrored=True, edge_origin=True)
        self.vertical_ruler = RulerWidget(self.canvas, Qt.Orientation.Vertical, edge_origin=True)
        corner = QLabel("mm")
        corner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        corner.setFixedSize(self.vertical_ruler.width(), self.horizontal_ruler.height())
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        grid.addWidget(self.vertical_ruler, 0, 0)
        grid.addWidget(self.canvas, 0, 1)
        grid.addWidget(corner, 1, 0)
        grid.addWidget(self.horizontal_ruler, 1, 1)
        layout.addLayout(grid, 1)
        self._load()
        self._undo_stack: list[list[dict]] = []
        self._redo_stack: list[list[dict]] = []
        self._committed = self._snapshot()
        self._history_timer = QTimer(self)
        self._history_timer.setSingleShot(True)
        self._history_timer.setInterval(HISTORY_DELAY_MS)
        self._history_timer.timeout.connect(self._commit_history)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(SAVE_DELAY_MS)
        self._save_timer.timeout.connect(self._save)
        self.scene.changed.connect(self._on_scene_changed)
        QApplication.instance().aboutToQuit.connect(self._save)
        self._update_actions()

    def _on_scene_changed(self, _regions) -> None:
        self._history_timer.start()
        self._save_timer.start()
        self._update_actions()
        self._update_rulers()
        self.history_changed.emit()

    def _run_command(self, name: str) -> None:
        commands = {
            "copy": self._copy,
            "paste": self._paste,
            "duplicate": self._duplicate,
            "select_all": self._select_all,
            "group": self._group,
            "ungroup": self._ungroup,
            "rotate": self._rotate_selection,
            "rotate_all": self._rotate_all,
        }
        commands[name]()

    def _copy(self) -> None:
        entries = self._entries(self._selected_tops())
        if entries:
            self._clipboard = entries
            self._paste_count = 0

    def _paste(self) -> None:
        if not self._clipboard:
            return
        self._paste_count += 1
        self._place(self._clipboard, PASTE_STEP_MM * self._paste_count)

    def _duplicate(self) -> None:
        self._place(self._entries(self._selected_tops()), PASTE_STEP_MM)

    def _place(self, entries: list[dict], offset: float) -> None:
        if not entries:
            return
        colour = self.canvas.palette().windowText().color()
        placed: list[QGraphicsItem] = []
        for entry in entries:
            try:
                item = item_from_dict(entry, colour)
            except (KeyError, TypeError, ValueError, IndexError):
                continue
            item.moveBy(offset, offset)
            self.scene.addItem(item)
            placed.append(item)
        self.scene.clearSelection()
        for item in placed:
            item.setSelected(True)

    def _select_all(self) -> None:
        for item in self.scene.items():
            if item.parentItem() is None:
                item.setSelected(True)

    def _snapshot(self) -> list[dict]:
        return self._entries([item for item in self.scene.items() if item.parentItem() is None])

    def _commit_history(self) -> None:
        if self._committed is None:
            return
        current = self._snapshot()
        if current == self._committed:
            return
        self._undo_stack.append(self._committed)
        del self._undo_stack[:-HISTORY_LIMIT]
        self._redo_stack.clear()
        self._committed = current
        self.history_changed.emit()

    def _restore(self, entries: list[dict]) -> None:
        self.scene.clear()
        colour = self.canvas.palette().windowText().color()
        for entry in entries:
            try:
                self.scene.addItem(item_from_dict(entry, colour))
            except (KeyError, TypeError, ValueError, IndexError):
                continue
        self._committed = self._snapshot()

    @staticmethod
    def _focused_line_edit() -> QLineEdit | None:
        widget = QApplication.focusWidget()
        return widget if isinstance(widget, QLineEdit) else None

    def _editing_text(self) -> QGraphicsTextItem | None:
        item = self.scene.focusItem()
        return item if isinstance(item, QGraphicsTextItem) else None

    def can_undo(self) -> bool:
        line, text = self._focused_line_edit(), self._editing_text()
        if line is not None:
            return line.isUndoAvailable()
        if text is not None:
            return text.document().isUndoAvailable()
        return bool(self._undo_stack)

    def can_redo(self) -> bool:
        line, text = self._focused_line_edit(), self._editing_text()
        if line is not None:
            return line.isRedoAvailable()
        if text is not None:
            return text.document().isRedoAvailable()
        return bool(self._redo_stack)

    @staticmethod
    def _text_edit(text: QGraphicsTextItem, action: str) -> None:
        cursor = text.textCursor()
        if action == "select_all":
            cursor.select(QTextCursor.SelectionType.Document)
        elif action == "paste":
            cursor.insertText(QApplication.clipboard().text())
        else:
            if action in ("copy", "cut"):
                QApplication.clipboard().setText(cursor.selectedText())
            if action in ("cut", "delete"):
                cursor.removeSelectedText()
        text.setTextCursor(cursor)

    def edit_undo(self) -> None:
        line, text = self._focused_line_edit(), self._editing_text()
        if line is not None:
            line.undo()
        elif text is not None:
            text.document().undo()
        else:
            self._commit_history()
            if self._undo_stack:
                self._redo_stack.append(self._committed)
                self._restore(self._undo_stack.pop())

    def edit_redo(self) -> None:
        line, text = self._focused_line_edit(), self._editing_text()
        if line is not None:
            line.redo()
        elif text is not None:
            text.document().redo()
        else:
            self._commit_history()
            if self._redo_stack:
                self._undo_stack.append(self._committed)
                self._restore(self._redo_stack.pop())

    def edit_cut(self) -> None:
        line, text = self._focused_line_edit(), self._editing_text()
        if line is not None:
            line.cut()
        elif text is not None:
            self._text_edit(text, "cut")
        else:
            self._copy()
            self.canvas.delete_selected()

    def edit_copy(self) -> None:
        line, text = self._focused_line_edit(), self._editing_text()
        if line is not None:
            line.copy()
        elif text is not None:
            self._text_edit(text, "copy")
        else:
            self._copy()

    def edit_paste(self) -> None:
        line, text = self._focused_line_edit(), self._editing_text()
        if line is not None:
            line.paste()
        elif text is not None:
            self._text_edit(text, "paste")
        else:
            self._paste()

    def edit_delete(self) -> None:
        line, text = self._focused_line_edit(), self._editing_text()
        if line is not None:
            line.del_()
        elif text is not None:
            self._text_edit(text, "delete")
        else:
            self.canvas.delete_selected()

    def edit_select_all(self) -> None:
        line, text = self._focused_line_edit(), self._editing_text()
        if line is not None:
            line.selectAll()
        elif text is not None:
            self._text_edit(text, "select_all")
        else:
            self._select_all()

    def _group(self) -> None:
        tops = self._selected_tops()
        if len(tops) < 2:
            return
        group = group_items(self.scene, tops)
        self.scene.clearSelection()
        group.setSelected(True)

    def _ungroup(self) -> None:
        groups = [item for item in self._selected_tops() if isinstance(item, QGraphicsItemGroup)]
        if not groups:
            return
        children = [child for group in groups for child in ungroup_items(self.scene, group)]
        self.scene.clearSelection()
        for child in children:
            child.setSelected(True)

    def _rotate_selection(self) -> None:
        tops = self._selected_tops()
        if tops:
            rotate_items(tops, ROTATE_STEP_DEG, self._pivot(tops))

    def _rotate_all(self) -> None:
        tops = [item for item in self.scene.items() if item.parentItem() is None]
        if tops:
            rotate_items(tops, ROTATE_STEP_DEG, self._pivot(tops))

    @staticmethod
    def _pivot(items: list[QGraphicsItem]) -> QPointF:
        bounds = QRectF()
        for item in items:
            bounds = bounds.united(item.sceneBoundingRect())
        return bounds.center()

    def _insert_image(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Add image", "", "Images (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)"
        )
        if not filename:
            return
        pixmap = QPixmap(filename)
        if pixmap.isNull():
            return
        if max(pixmap.width(), pixmap.height()) > MAX_IMAGE_PX:
            pixmap = pixmap.scaled(
                MAX_IMAGE_PX,
                MAX_IMAGE_PX,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        scale = DEFAULT_IMAGE_WIDTH_MM / pixmap.width()
        item = ImageItem(pixmap, scale)
        height = pixmap.height() * scale
        centre = self.canvas.mapToScene(self.canvas.viewport().rect().center())
        left, top = centre.x() - DEFAULT_IMAGE_WIDTH_MM / 2, centre.y() - height / 2
        origin = item.transformOriginPoint()
        # The pivot sits at the image centre, so shift the position to put the top-left corner at (left, top).
        item.setPos(left - origin.x() * (1 - scale), top - origin.y() * (1 - scale))
        self.scene.addItem(item)
        self.scene.clearSelection()
        item.setSelected(True)

    def _show_context_menu(self, global_pos: QPoint) -> None:
        tops = self._selected_tops()
        menu = QMenu(self)
        menu.setStyleSheet(menu_style(self.palette()))
        menu.setCursor(Qt.CursorShape.PointingHandCursor)
        entries = [
            ("Copy", "copy", bool(tops)),
            ("Paste", "paste", bool(self._clipboard)),
            ("Duplicate", "duplicate", bool(tops)),
            None,
            ("Group", "group", len(tops) >= 2),
            ("Ungroup", "ungroup", any(isinstance(item, QGraphicsItemGroup) for item in tops)),
            None,
            ("Rotate 90°", "rotate", bool(tops)),
            ("Rotate Editor 90°", "rotate_all", bool(self.scene.items())),
            None,
        ]
        for entry in entries:
            if entry is None:
                menu.addSeparator()
                continue
            label, command, enabled = entry
            action = menu.addAction(label)
            action.setEnabled(enabled)
            action.triggered.connect(lambda _checked=False, c=command: self._run_command(c))
        delete = menu.addAction("Delete")
        delete.setEnabled(bool(tops))
        delete.triggered.connect(lambda _checked=False: self.canvas.delete_selected())
        menu.exec(global_pos)
        menu.deleteLater()

    def _send_to_playground(self) -> None:
        items = [item for item in self.scene.items() if item.parentItem() is None]
        if not items:
            return
        path = self._store_path.parent / EXPORT_NAME
        if self._export_png(items, path):
            self.send_to_playground.emit(str(path))

    def _export_png(self, items: list[QGraphicsItem], path: Path) -> bool:
        """Renders a transparent copy of the design at EXPORT_PX_PER_MM; the editor items are not touched."""
        clone = QGraphicsScene()
        copies: list[QGraphicsItem] = []
        for entry in self._entries(items):
            try:
                copies.append(item_from_dict(entry, QColor("black")))
            except (KeyError, TypeError, ValueError, IndexError):
                continue
        recolour(copies, QColor("black"))
        for copy in copies:
            clone.addItem(copy)
        bounds = clone.itemsBoundingRect()
        if bounds.isEmpty():
            return False
        bounds = bounds.adjusted(-EXPORT_MARGIN_MM, -EXPORT_MARGIN_MM, EXPORT_MARGIN_MM, EXPORT_MARGIN_MM)
        px_per_mm = min(EXPORT_PX_PER_MM, EXPORT_MAX_PX / max(bounds.width(), bounds.height()))
        image = QImage(
            max(1, round(bounds.width() * px_per_mm)),
            max(1, round(bounds.height() * px_per_mm)),
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        clone.render(painter, QRectF(image.rect()), bounds)
        painter.end()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            print(f"Editor export failed: {error}", file=sys.stderr)
            return False
        if not image.save(str(path), "PNG"):
            print(f"Editor export failed: {path}", file=sys.stderr)
            return False
        return True

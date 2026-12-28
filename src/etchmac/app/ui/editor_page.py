from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from PyQt6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QImage, QKeySequence, QPainter, QPalette, QPen, QPixmap, QTextCursor
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QGraphicsItem,
    QGraphicsItemGroup,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from ...appearance import is_dark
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
    rotate_items,
    scene_outline,
    top_level,
    ungroup_items,
)
from .sf_symbols import refresh_symbol_buttons, set_ghost_button, set_symbol_icon, sf_icon, symbol_colour, window_bar_colour

MIN_SIZE_MM = 2.0
TOOL_LABELS = {"select": "Select", "rectangle": "Rectangle", "circle": "Circle", "line": "Line", "text": "Text"}
TOOL_SYMBOLS = {"select": "cursorarrow", "rectangle": "rectangle", "circle": "circle", "line": "line.diagonal", "text": "textformat"}
SHAPE_TOOLS = ("rectangle", "circle", "line")
TOOL_ICON_SIZE = 18
DEFAULT_STORE_PATH = Path.home() / "Library" / "Application Support" / "EtchMac" / "editor.json"
SAVE_DELAY_MS = 400
LINE_WIDTHS_MM = (0.25, 0.5, 1.0, 2.0)
PASTE_STEP_MM = 10.0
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

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: N802
        super().drawBackground(painter, rect)
        pixels_per_mm = abs(self.transform().m11())
        if pixels_per_mm <= 0 or not math.isfinite(pixels_per_mm):
            return
        # 100 mm, 50 mm and 10 mm grids. Each line sits on a multiple of its step (0, 100, 200, ...),
        # matching the ruler ticks. A finer grid is drawn only when its spacing is readable on screen.
        base = self.palette().color(QPalette.ColorRole.Mid)
        painter.save()
        for step, alpha in ((100.0, 0.45), (50.0, 0.3), (10.0, 0.15)):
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
            box = QRectF(self.mapFromScene(scene_outline(item)).boundingRect()).adjusted(-3, -3, 3, 3)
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
        return next((i for i in self.scene().selectedItems() if isinstance(i, (ShapeItem, LineItem)) and i.is_resizing()), None)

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
        command = _command_for(event)
        if command is not None:
            self.command.emit(command)
            return
        super().keyPressEvent(event)

    def _make_shape(self, point: QPointF) -> QGraphicsItem:
        colour = self.palette().windowText().color()
        if self._tool == "rectangle":
            return ShapeItem(QRectF(point, point), colour)
        if self._tool == "circle":
            return ShapeItem(QRectF(point, point), colour, oval=True)
        return LineItem([point, point], colour)

    def new_text(self, content: str, point: QPointF) -> TextItem:
        text = TextItem(content, self.palette().windowText().color())
        text.setPos(point)
        return text

    def _add_text(self, point: QPointF) -> None:
        text = self.new_text("Text", point)
        self.scene().addItem(text)
        self.scene().clearSelection()
        text.setSelected(True)
        cursor = text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        text.setTextCursor(cursor)
        text.setFocus()


class EditorPage(QWidget):
    send_to_playground = pyqtSignal(str)

    def _make_divider(self) -> QFrame:
        divider = QFrame(self._toolbar)
        divider.setFrameShape(QFrame.Shape.VLine)
        divider.setFixedHeight(TOOL_ICON_SIZE + 8)
        return divider

    def _style_toolbar(self) -> None:
        colour = window_bar_colour(is_dark(self.palette()))
        if colour is None:
            colour = self.palette().color(QPalette.ColorRole.Window)
        palette = self._toolbar.palette()
        palette.setColor(QPalette.ColorRole.Window, colour)
        self._toolbar.setPalette(palette)

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:
            self._style_toolbar()
            refresh_symbol_buttons(self)

    def _make_tool_button(self, tool: str) -> QPushButton:
        button = QPushButton()
        set_ghost_button(button, TOOL_SYMBOLS[tool], TOOL_LABELS[tool], size=TOOL_ICON_SIZE)
        button.setCheckable(True)
        button.setChecked(tool == "select")
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(lambda _checked, t=tool: self.canvas.set_tool(t))
        self.tool_group.addButton(button)
        self._tool_buttons[tool] = button
        return button

    def _make_shape_button(self) -> QToolButton:
        button = QToolButton()
        menu = QMenu(button)
        for tool in SHAPE_TOOLS:
            action = menu.addAction(TOOL_LABELS[tool])
            action.setIcon(sf_icon(TOOL_SYMBOLS[tool], symbol_colour(self.palette())) or QIcon())
            action.triggered.connect(lambda _checked=False, t=tool: self.canvas.set_tool(t))
        button.setMenu(menu)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        button.setCheckable(True)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        set_ghost_button(button, TOOL_SYMBOLS[self._shape_tool], "Shapes", size=TOOL_ICON_SIZE)
        button.clicked.connect(lambda: self.canvas.set_tool(self._shape_tool))
        self.tool_group.addButton(button)
        for tool in SHAPE_TOOLS:
            self._tool_buttons[tool] = button
        self._shape_button = button
        return button

    def _make_fill_button(self) -> QPushButton:
        button = QPushButton()
        set_ghost_button(button, "square.fill", "Fill", size=TOOL_ICON_SIZE)
        button.setCheckable(True)
        button.setEnabled(False)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.toggled.connect(self._toggle_fill)
        self._fill_button = button
        return button

    def _make_width_combo(self) -> QComboBox:
        combo = QComboBox()
        for width in LINE_WIDTHS_MM:
            combo.addItem(f"{width:g} mm", width)
        combo.setEnabled(False)
        combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        combo.currentIndexChanged.connect(self._set_line_width)
        self._width_combo = combo
        return combo

    def _selected_tops(self) -> list[QGraphicsItem]:
        return [item for item in self.scene.selectedItems() if item.parentItem() is None]

    def _styled(self) -> list[QGraphicsItem]:
        return [item for item in iter_items(self._selected_tops()) if isinstance(item, (ShapeItem, LineItem))]

    def _shapes(self) -> list[ShapeItem]:
        return [item for item in iter_items(self._selected_tops()) if isinstance(item, ShapeItem)]

    def _on_selection_changed(self) -> None:
        styled = self._styled()
        shapes = self._shapes()
        self._fill_button.setEnabled(bool(shapes))
        self._width_combo.setEnabled(bool(styled))
        if shapes:
            self._fill_button.blockSignals(True)
            self._fill_button.setChecked(shapes[0].filled)
            self._fill_button.blockSignals(False)
        if styled:
            nearest = min(range(len(LINE_WIDTHS_MM)), key=lambda i: abs(LINE_WIDTHS_MM[i] - styled[0].line_width))
            self._width_combo.blockSignals(True)
            self._width_combo.setCurrentIndex(nearest)
            self._width_combo.blockSignals(False)
        self._update_actions()
        self._update_rulers()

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
        self._group_button.setEnabled(len(tops) >= 2)
        self._ungroup_button.setEnabled(any(isinstance(item, QGraphicsItemGroup) for item in tops))
        self._rotate_button.setEnabled(bool(tops))
        self._send_button.setEnabled(bool(self.scene.items()))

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
        if tool in SHAPE_TOOLS:
            self._shape_tool = tool
            set_symbol_icon(self._shape_button, TOOL_SYMBOLS[tool])
        self._tool_buttons[tool].setChecked(True)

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

        toolbar = QWidget(self)
        toolbar.setAutoFillBackground(True)
        self._toolbar = toolbar
        bar = QHBoxLayout(toolbar)
        bar.setContentsMargins(8, 10, 8, 0)
        bar.setSpacing(4)
        self.tool_group = QButtonGroup(self)
        self.tool_group.setExclusive(True)
        self._shape_tool = "rectangle"
        self._tool_buttons: dict[str, QAbstractButton] = {}
        bar.addWidget(self._make_tool_button("select"))
        bar.addWidget(self._make_shape_button())
        bar.addSpacing(4)
        bar.addWidget(self._make_divider())
        bar.addSpacing(4)
        bar.addWidget(self._make_tool_button("text"))
        bar.addWidget(self._make_action_button("photo", "Image", self._insert_image))
        bar.addSpacing(4)
        bar.addWidget(self._make_divider())
        bar.addSpacing(4)
        bar.addWidget(self._make_fill_button())
        bar.addWidget(self._make_width_combo())
        bar.addSpacing(4)
        bar.addWidget(self._make_divider())
        bar.addSpacing(4)
        self._group_button = self._make_action_button("rectangle.3.group", "Group", lambda: self._run_command("group"))
        self._ungroup_button = self._make_action_button("rectangle.dashed", "Ungroup", lambda: self._run_command("ungroup"))
        self._rotate_button = self._make_action_button("rotate.right", "Rotate 90°", lambda: self._run_command("rotate"))
        bar.addWidget(self._group_button)
        bar.addWidget(self._ungroup_button)
        bar.addWidget(self._rotate_button)
        bar.addStretch(1)
        self._send_button = self._make_action_button("paperplane", "Send to Playground", self._send_to_playground)
        bar.addWidget(self._send_button)
        layout.addWidget(toolbar)
        self._style_toolbar()

        self.scene = QGraphicsScene(self)
        self.scene.setSceneRect(QRectF(-500, -500, 1000, 1000))
        self.canvas = EditorCanvas(self.scene, self)
        self.canvas.tool_changed.connect(self._on_tool_changed)
        self.canvas.command.connect(self._run_command)
        self.canvas.context_requested.connect(self._show_context_menu)
        self.scene.selectionChanged.connect(self._on_selection_changed)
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
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(SAVE_DELAY_MS)
        self._save_timer.timeout.connect(self._save)
        self.scene.changed.connect(self._on_scene_changed)
        QApplication.instance().aboutToQuit.connect(self._save)
        self._update_actions()

    def _on_scene_changed(self, _regions) -> None:
        self._save_timer.start()
        self._update_actions()
        self._update_rulers()

    def _make_action_button(self, symbol: str, label: str, slot) -> QPushButton:
        button = QPushButton()
        set_ghost_button(button, symbol, label, size=TOOL_ICON_SIZE)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(lambda _checked=False: slot())
        return button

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
        """Renders a black-on-white copy of the design at EXPORT_PX_PER_MM; the editor items are not touched."""
        clone = QGraphicsScene()
        for entry in self._entries(items):
            try:
                clone.addItem(item_from_dict(entry, QColor("black")))
            except (KeyError, TypeError, ValueError, IndexError):
                continue
        bounds = clone.itemsBoundingRect()
        if bounds.isEmpty():
            return False
        bounds = bounds.adjusted(-EXPORT_MARGIN_MM, -EXPORT_MARGIN_MM, EXPORT_MARGIN_MM, EXPORT_MARGIN_MM)
        px_per_mm = min(EXPORT_PX_PER_MM, EXPORT_MAX_PX / max(bounds.width(), bounds.height()))
        image = QImage(
            max(1, round(bounds.width() * px_per_mm)),
            max(1, round(bounds.height() * px_per_mm)),
            QImage.Format.Format_RGB32,
        )
        image.fill(Qt.GlobalColor.white)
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

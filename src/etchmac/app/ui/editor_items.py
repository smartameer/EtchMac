from __future__ import annotations

import base64
import math
import uuid
from collections.abc import Iterator

from PyQt6 import sip
from PyQt6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPainterPathStroker, QPen, QPixmap
from PyQt6.QtWidgets import (
    QGraphicsItem,
    QGraphicsItemGroup,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QStyle,
    QStyleOptionGraphicsItem,
    QWidget,
)

DEFAULT_LINE_MM = 0.5
HANDLE_SIZE = 8.0
DOT_SIZE = 8.0
DOT_GAP = 12.0
MIN_SIDE_MM = 2.0
HIT_WIDTH_MM = 2.0
DEFAULT_IMAGE_WIDTH_MM = 60.0
MAX_IMAGE_PX = 1600
SELECTION_BLUE = QColor("#0a84ff")
RADIUS_GREEN = QColor("#30d158")


def _square(centre: QPointF, size: float) -> QRectF:
    return QRectF(centre.x() - size / 2, centre.y() - size / 2, size, size)


ITEM_ID_KEY = 1


def _item_id(item: QGraphicsItem) -> str:
    existing = item.data(ITEM_ID_KEY)
    if existing:
        return str(existing)
    new_id = str(uuid.uuid4())
    item.setData(ITEM_ID_KEY, new_id)
    return new_id


class ShapeItem(QGraphicsItem):
    """Rectangle, rounded square, circle or oval. Corner radius runs from 0 to 50% of the shorter side."""

    def __init__(self, rect: QRectF, colour: QColor, radius_ratio: float = 0.0, oval: bool = False) -> None:
        super().__init__()
        self._rect = rect.normalized()
        self._colour = colour
        self.radius_ratio = radius_ratio
        self.oval = oval
        self.filled = False
        self.line_width = DEFAULT_LINE_MM
        self._drag: str | None = None
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)

    def rect(self) -> QRectF:
        return QRectF(self._rect)

    def set_rect(self, rect: QRectF) -> None:
        self.prepareGeometryChange()
        self._rect = rect.normalized()
        self.update()

    def set_filled(self, filled: bool) -> None:
        self.filled = filled
        self.update()

    def set_colour(self, colour: QColor) -> None:
        self._colour = colour
        self.update()

    def set_line_width(self, width: float) -> None:
        self.prepareGeometryChange()
        self.line_width = width
        self.update()

    def boundingRect(self) -> QRectF:  # noqa: N802
        margin = DOT_GAP + max(HANDLE_SIZE, DOT_SIZE) + self.line_width
        return self._rect.adjusted(-margin, -margin, margin, margin)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.setPen(QPen(self._colour, self.line_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.MiterJoin))
        painter.setBrush(QBrush(self._colour) if self.filled else QBrush(Qt.BrushStyle.NoBrush))
        radius = self._radius()
        if self.oval:
            painter.drawEllipse(self._rect)
        else:
            painter.drawRoundedRect(self._rect, radius, radius)
        if self.isSelected():
            self._paint_handles(painter)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag = self._hit(event.pos())
        if self._drag is None:
            super().mousePressEvent(event)
        else:
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag is None:
            super().mouseMoveEvent(event)
        elif self._drag == "radius":
            side = min(self._rect.width(), self._rect.height())
            offset = event.pos().x() - self._rect.left() - DOT_GAP
            self.radius_ratio = min(max(offset / side, 0.0), 0.5)
            self.update()
        else:
            self._resize(event.pos())
        if self._drag is not None:
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._drag is None:
            super().mouseReleaseEvent(event)
        else:
            self._drag = None
            event.accept()

    def _radius(self) -> float:
        return self.radius_ratio * min(self._rect.width(), self._rect.height())

    def _corners(self) -> dict[str, QPointF]:
        r = self._rect
        return {"tl": r.topLeft(), "tr": r.topRight(), "bl": r.bottomLeft(), "br": r.bottomRight()}

    def _radius_dot(self) -> QPointF:
        return QPointF(self._rect.left() + self._radius() + DOT_GAP, self._rect.top())

    def _hit(self, pos: QPointF) -> str | None:
        if not self.isSelected():
            return None
        for name, point in self._corners().items():
            if _square(point, HANDLE_SIZE).contains(pos):
                return name
        if not self.oval and _square(self._radius_dot(), DOT_SIZE).contains(pos):
            return "radius"
        return None

    def is_resizing(self) -> bool:
        return self._drag not in (None, "radius")

    def _resize(self, pos: QPointF) -> None:
        left, top, right, bottom = self._rect.left(), self._rect.top(), self._rect.right(), self._rect.bottom()
        drag = self._drag or ""
        if drag[0] == "t":
            top = pos.y()
        else:
            bottom = pos.y()
        if drag[1] == "l":
            left = pos.x()
        else:
            right = pos.x()
        if right - left < MIN_SIDE_MM or bottom - top < MIN_SIDE_MM:
            return
        self.set_rect(QRectF(QPointF(left, top), QPointF(right, bottom)))

    def _paint_handles(self, painter: QPainter) -> None:
        painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        painter.setPen(QPen(SELECTION_BLUE, 0, Qt.PenStyle.DashLine))
        painter.drawRect(self._rect)
        painter.setPen(QPen(SELECTION_BLUE, 0))
        painter.setBrush(QBrush(QColor("white")))
        for point in self._corners().values():
            painter.drawRect(_square(point, HANDLE_SIZE))
        if not self.oval:
            painter.setPen(QPen(RADIUS_GREEN, 0))
            painter.setBrush(QBrush(RADIUS_GREEN))
            painter.drawEllipse(_square(self._radius_dot(), DOT_SIZE))


def _line_pen(colour: QColor, width: float) -> QPen:
    return QPen(colour, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.MiterJoin)


class _NoSelectionFrame:
    """Hides Qt's dashed selection frame; the canvas draws its own outline."""

    def paint(self, painter, option, widget=None) -> None:
        option.state = option.state & ~QStyle.StateFlag.State_Selected
        super().paint(painter, option, widget)


class LineItem(QGraphicsItem):
    """Straight line or one-bend polyline. End squares move the ends; the green dot bends the line."""

    def __init__(self, points: list[QPointF], colour: QColor, line_width: float = DEFAULT_LINE_MM) -> None:
        super().__init__()
        self._points = [QPointF(p) for p in points]
        self._colour = colour
        self.line_width = line_width
        self._drag: str | None = None
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)

    def points(self) -> list[QPointF]:
        return [QPointF(p) for p in self._points]

    def set_points(self, points: list[QPointF]) -> None:
        self.prepareGeometryChange()
        self._points = [QPointF(p) for p in points]
        self.update()

    def set_colour(self, colour: QColor) -> None:
        self._colour = colour
        self.update()

    def set_line_width(self, width: float) -> None:
        self.prepareGeometryChange()
        self.line_width = width
        self.update()

    def boundingRect(self) -> QRectF:  # noqa: N802
        xs = [p.x() for p in self._points]
        ys = [p.y() for p in self._points]
        margin = max(HANDLE_SIZE, DOT_SIZE) + self.line_width
        box = QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys)))
        return box.adjusted(-margin, -margin, margin, margin)

    def shape(self) -> QPainterPath:  # noqa: N802
        stroker = QPainterPathStroker()
        stroker.setWidth(max(self.line_width, HIT_WIDTH_MM))
        path = stroker.createStroke(self._path())
        if self.isSelected():
            for point in self._handle_points():
                path.addRect(_square(point, HANDLE_SIZE))
            path.addEllipse(_square(self._bend_point(), DOT_SIZE))
        return path

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        painter.setPen(_line_pen(self._colour, self.line_width))
        painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        painter.drawPath(self._path())
        if self.isSelected():
            self._paint_handles(painter)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag = self._hit(event.pos())
        if self._drag is None:
            super().mousePressEvent(event)
        else:
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag is None:
            super().mouseMoveEvent(event)
            return
        pos = QPointF(event.pos())
        points = self.points()
        if self._drag == "start":
            points[0] = pos
        elif self._drag == "end":
            points[-1] = pos
        elif len(points) == 2:
            points = [points[0], pos, points[1]]
        else:
            points[1] = pos
        self.set_points(points)
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._drag is None:
            super().mouseReleaseEvent(event)
        else:
            self._drag = None
            event.accept()

    def _path(self) -> QPainterPath:
        path = QPainterPath(self._points[0])
        for point in self._points[1:]:
            path.lineTo(point)
        return path

    def is_resizing(self) -> bool:
        return self._drag is not None

    def _handle_points(self) -> list[QPointF]:
        return [self._points[0], self._points[-1]]

    def _bend_point(self) -> QPointF:
        if len(self._points) == 3:
            return QPointF(self._points[1])
        start, end = self._points[0], self._points[-1]
        return QPointF((start.x() + end.x()) / 2, (start.y() + end.y()) / 2)

    def _hit(self, pos: QPointF) -> str | None:
        if not self.isSelected():
            return None
        for name, point in zip(("start", "end"), self._handle_points()):
            if _square(point, HANDLE_SIZE).contains(pos):
                return name
        if _square(self._bend_point(), DOT_SIZE).contains(pos):
            return "bend"
        return None

    def _paint_handles(self, painter: QPainter) -> None:
        painter.setPen(QPen(SELECTION_BLUE, 0))
        painter.setBrush(QBrush(QColor("white")))
        for point in self._handle_points():
            painter.drawRect(_square(point, HANDLE_SIZE))
        painter.setPen(QPen(RADIUS_GREEN, 0))
        painter.setBrush(QBrush(RADIUS_GREEN))
        painter.drawEllipse(_square(self._bend_point(), DOT_SIZE))


class TextItem(_NoSelectionFrame, QGraphicsTextItem):
    def __init__(self, content: str, colour: QColor) -> None:
        super().__init__(content)
        self.setDefaultTextColor(colour)
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextEditorInteraction)


class ImageItem(_NoSelectionFrame, QGraphicsPixmapItem):
    """Bitmap in the design. The scale converts image pixels to millimetres."""

    def __init__(self, pixmap: QPixmap, scale: float) -> None:
        super().__init__(pixmap)
        self.setTransformOriginPoint(QPointF(pixmap.width() / 2, pixmap.height() / 2))
        self.setScale(scale)
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self._png: str | None = None

    def png_base64(self) -> str:
        if self._png is None:
            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            self.pixmap().save(buffer, "PNG")
            self._png = base64.b64encode(bytes(buffer.data())).decode("ascii")
        return self._png


def scene_outline(item: QGraphicsItem) -> QRectF:
    """Bounds of the drawn geometry in scene millimetres, without selection handles."""
    if isinstance(item, ShapeItem):
        return item.mapRectToScene(item.rect())
    if isinstance(item, LineItem):
        xs = [item.mapToScene(p).x() for p in item.points()]
        ys = [item.mapToScene(p).y() for p in item.points()]
        return QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys)))
    children = item.childItems()
    if children:
        rects = [scene_outline(child) for child in children]
        combined = rects[0]
        for rect in rects[1:]:
            combined = combined.united(rect)
        return combined
    return item.sceneBoundingRect()


def iter_items(items: list[QGraphicsItem]) -> Iterator[QGraphicsItem]:
    """Yields the items and all of their descendants."""
    for item in items:
        yield item
        yield from iter_items(item.childItems())


def top_level(item: QGraphicsItem) -> QGraphicsItem:
    while item.parentItem() is not None:
        item = item.parentItem()
    return item


def recolour(items: list[QGraphicsItem], colour: QColor) -> None:
    for item in iter_items(items):
        if isinstance(item, (ShapeItem, LineItem)):
            item.set_colour(colour)
        elif isinstance(item, TextItem):
            item.setDefaultTextColor(colour)


def rotate_items(items: list[QGraphicsItem], degrees: float, centre: QPointF) -> None:
    """Rotates top-level items clockwise by degrees around a scene point, keeping each item's pivot consistent."""
    radians = math.radians(degrees)
    cos, sin = math.cos(radians), math.sin(radians)
    for item in items:
        if item.rotation() == 0 and item.scale() == 1:
            item.setTransformOriginPoint(item.boundingRect().center())
        origin = item.transformOriginPoint()
        pivot = item.mapToScene(origin)
        dx, dy = pivot.x() - centre.x(), pivot.y() - centre.y()
        target = QPointF(centre.x() + dx * cos - dy * sin, centre.y() + dx * sin + dy * cos)
        item.setRotation((item.rotation() + degrees) % 360)
        item.setPos(target - origin)


def group_items(scene: QGraphicsScene, items: list[QGraphicsItem]) -> QGraphicsItemGroup:
    group = scene.createItemGroup(items)
    group.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
    group.setTransformOriginPoint(group.boundingRect().center())
    for child in group.childItems():
        _lock(child)
    return group


def ungroup_items(scene: QGraphicsScene, group: QGraphicsItemGroup) -> list[QGraphicsItem]:
    children = group.childItems()
    scene.destroyItemGroup(group)
    for child in children:
        sip.transferto(child, scene)
        _unlock(child)
    return children


def _lock(item: QGraphicsItem) -> None:
    """Grouped children are not selectable on their own; the group moves as one."""
    item.setFlags(QGraphicsItem.GraphicsItemFlag(0))
    if isinstance(item, TextItem):
        item.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)


def _unlock(item: QGraphicsItem) -> None:
    item.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
    if isinstance(item, TextItem):
        item.setTextInteractionFlags(Qt.TextInteractionFlag.TextEditorInteraction)


def item_to_dict(item: QGraphicsItem) -> dict | None:
    if isinstance(item, QGraphicsItemGroup):
        children = [entry for entry in (item_to_dict(child) for child in item.childItems()) if entry is not None]
        entry: dict = {"kind": "group", "children": children, "member_ids": [child["id"] for child in children]}
    elif isinstance(item, LineItem):
        entry = {"kind": "line", "points": [[p.x(), p.y()] for p in item.points()], "line_width": item.line_width}
    elif isinstance(item, TextItem):
        entry = {"kind": "text", "text": item.toPlainText()}
    elif isinstance(item, ShapeItem):
        rect = item.rect()
        entry = {
            "kind": "shape",
            "rect": [rect.x(), rect.y(), rect.width(), rect.height()],
            "radius_ratio": item.radius_ratio,
            "filled": item.filled,
            "oval": item.oval,
            "line_width": item.line_width,
        }
    elif isinstance(item, ImageItem):
        entry = {"kind": "image", "png": item.png_base64()}
    else:
        return None
    origin = item.transformOriginPoint()
    outline = scene_outline(item)
    entry.update(
        id=_item_id(item),
        bounds={
            "x0": outline.left(),
            "y0": outline.top(),
            "x1": outline.right(),
            "y1": outline.bottom(),
            "width": outline.width(),
            "height": outline.height(),
        },
        pos=[item.pos().x(), item.pos().y()],
        origin=[origin.x(), origin.y()],
        rotation=item.rotation(),
        scale=item.scale(),
    )
    return entry


def item_from_dict(entry: dict, colour: QColor) -> QGraphicsItem:
    kind = entry["kind"]
    item: QGraphicsItem
    if kind == "text":
        item = TextItem(entry["text"], colour)
    elif kind == "line":
        raw = entry.get("points") or [[entry["line"][0], entry["line"][1]], [entry["line"][2], entry["line"][3]]]
        item = LineItem([QPointF(x, y) for x, y in raw], colour, entry.get("line_width", DEFAULT_LINE_MM))
    elif kind in ("shape", "rectangle", "circle"):
        x, y, width, height = entry["rect"]
        shape = ShapeItem(
            QRectF(x, y, width, height),
            colour,
            entry.get("radius_ratio", 0.0),
            oval=entry.get("oval", kind == "circle"),
        )
        shape.set_filled(entry.get("filled", False))
        shape.set_line_width(entry.get("line_width", DEFAULT_LINE_MM))
        item = shape
    elif kind == "image":
        pixmap = QPixmap()
        if not pixmap.loadFromData(base64.b64decode(entry["png"]), "PNG"):
            raise ValueError("image data is not a PNG")
        item = ImageItem(pixmap, entry.get("scale", 1.0))
    elif kind == "group":
        group = QGraphicsItemGroup()
        group.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        for child_entry in entry["children"]:
            child = item_from_dict(child_entry, colour)
            child.setParentItem(group)
            _lock(child)
        item = group
    else:
        raise ValueError(f"unknown item kind: {kind}")
    _apply_transform(item, entry)
    item.setData(ITEM_ID_KEY, entry.get("id") or str(uuid.uuid4()))
    return item


def _apply_transform(item: QGraphicsItem, entry: dict) -> None:
    origin = entry.get("origin")
    if origin is not None:
        item.setTransformOriginPoint(QPointF(origin[0], origin[1]))
    item.setScale(entry.get("scale", 1.0))
    item.setRotation(entry.get("rotation", 0.0))
    pos = entry.get("pos", [0.0, 0.0])
    item.setPos(pos[0], pos[1])

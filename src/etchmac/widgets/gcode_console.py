from __future__ import annotations

from PyQt6.QtCore import QEvent, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PyQt6.QtWidgets import (
    QAbstractScrollArea,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QTabBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .card import _card_colours


def _bottom_panel_icon(shown: bool, colour: QColor) -> QIcon:
    """Window outline with a bottom band filled when the panel is shown, like Xcode's panel toggle."""
    pixmap = QPixmap(32, 32)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(colour, 1.2))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(QRectF(1.5, 2.5, 13, 11), 2, 2)
    painter.drawLine(QPointF(1.5, 9.5), QPointF(14.5, 9.5))
    if shown:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(colour)
        painter.drawRect(QRectF(2.5, 10.5, 11, 2.5))
    painter.end()
    return QIcon(pixmap)


class _IconButton(QToolButton):
    """Icon-only button drawn without any frame or bezel."""

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        target = QRect(QPoint(0, 0), self.iconSize())
        target.moveCenter(self.rect().center())
        self.icon().paint(painter, target)


class GcodeConsole(QWidget):
    """Console card in the same style as the sidebar cards: tabs and minimise icon in the header."""

    RADIUS = 9.0

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._shown = True
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 10)
        layout.setSpacing(0)

        self.header_bar = QWidget()
        header = QHBoxLayout(self.header_bar)
        header.setContentsMargins(14, 7, 8, 7)
        header.setSpacing(8)
        self.tab_bar = QTabBar()
        self.tab_bar.setExpanding(False)
        self.tab_bar.setDrawBase(False)
        self.tab_bar.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.status_label = QLabel()
        self.status_label.setMaximumWidth(360)
        self.status_label.setVisible(False)
        self._status_effect = QGraphicsOpacityEffect(self.status_label)
        self.status_label.setGraphicsEffect(self._status_effect)
        self._status_fade = QPropertyAnimation(self._status_effect, b"opacity", self)
        self._status_fade.setDuration(600)
        self._status_fade.setStartValue(1.0)
        self._status_fade.setEndValue(0.0)
        self._status_fade.finished.connect(lambda: self.status_label.setText(""))
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(self._status_fade.start)
        self.toggle = _IconButton()
        self.toggle.setFixedSize(24, 24)
        self.toggle.setIconSize(QSize(16, 16))
        self.toggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.toggle.setToolTip("Minimise panel")
        header.addWidget(self.tab_bar)
        header.addStretch(1)
        header.addWidget(self.status_label)
        header.addWidget(self.toggle)
        layout.addWidget(self.header_bar)

        self.body_widget = QWidget()
        body = QVBoxLayout(self.body_widget)
        body.setContentsMargins(12, 10, 12, 12)
        body.setSpacing(0)
        self.stack = QStackedWidget()
        body.addWidget(self.stack)
        layout.addWidget(self.body_widget, 1)
        self.tab_bar.currentChanged.connect(self.stack.setCurrentIndex)
        self._apply_card_palette()
        self._refresh_toggle_icon()

    def _refresh_toggle_icon(self) -> None:
        colour = self.toggle.palette().color(QPalette.ColorRole.ButtonText)
        self.toggle.setIcon(_bottom_panel_icon(self._shown, colour))

    def _apply_card_palette(self) -> None:
        fill, _, _ = _card_colours(self.palette())
        for index in range(self.stack.count()):
            page = self.stack.widget(index)
            page_palette = page.palette()
            page_palette.setColor(QPalette.ColorRole.Base, fill)
            page.setPalette(page_palette)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill, header_fill, border = _card_colours(self.palette())
        margins = self.layout().contentsMargins()
        rect = QRectF(self.rect()).adjusted(
            margins.left() + 0.5, margins.top() + 0.5, -margins.right() - 0.5, -margins.bottom() - 0.5
        )
        outline = QPainterPath()
        outline.addRoundedRect(rect, self.RADIUS, self.RADIUS)
        painter.fillPath(outline, fill)

        header_bottom = self.header_bar.geometry().bottom() + 1
        painter.save()
        painter.setClipPath(outline)
        painter.fillRect(QRectF(rect.left(), rect.top(), rect.width(), header_bottom - rect.top()), header_fill)
        painter.restore()

        if self._shown:
            painter.setPen(QPen(border, 1))
            painter.drawLine(QPointF(rect.left(), header_bottom), QPointF(rect.right(), header_bottom))
        painter.setPen(QPen(border, 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(outline)

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.ApplicationPaletteChange) and hasattr(
            self, "header_bar"
        ):
            self._apply_card_palette()
            self._refresh_toggle_icon()
            self.update()

    def add_page(self, widget: QWidget, title: str) -> None:
        if isinstance(widget, QAbstractScrollArea):
            widget.setFrameShape(QFrame.Shape.NoFrame)
        self.tab_bar.addTab(title)
        self.stack.addWidget(widget)
        self._apply_card_palette()

    def set_current_widget(self, widget: QWidget) -> None:
        index = self.stack.indexOf(widget)
        if index >= 0:
            self.tab_bar.setCurrentIndex(index)

    def set_status(self, message: str, fade_after_ms: int = 0) -> None:
        self._status_timer.stop()
        self._status_fade.stop()
        self._status_effect.setOpacity(1.0)
        self.status_label.setText(message)
        if fade_after_ms:
            self._status_timer.start(fade_after_ms)

    def header_height(self) -> int:
        margins = self.layout().contentsMargins()
        return self.header_bar.sizeHint().height() + margins.top() + margins.bottom()

    def set_collapsed(self, collapsed: bool) -> None:
        self.body_widget.setVisible(not collapsed)
        self.status_label.setVisible(collapsed)
        self._shown = not collapsed
        self._refresh_toggle_icon()
        self.toggle.setToolTip("Expand panel" if collapsed else "Minimise panel")

from __future__ import annotations

from PyQt6.QtCore import QEvent, QPoint, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QFontDatabase, QFontMetrics, QIcon, QPalette
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QComboBox,
    QFontComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from ...appearance import field_colours, is_dark
from ...widgets import IntStepperBox, PopupField
from .sf_symbols import set_ghost_button, sf_icon, symbol_colour, system_accent_colour, window_bar_colour

TOOL_LABELS = {"select": "Select", "rectangle": "Rectangle", "circle": "Circle", "line": "Line", "text": "Text"}
TOOL_SYMBOLS = {
    "select": "cursorarrow",
    "rectangle": "rectangle",
    "circle": "circle",
    "line": "line.diagonal",
    "text": "character.textbox",
}
SHAPE_BUTTON_SYMBOL = "square.on.circle"
SHAPE_TOOLS = ("rectangle", "circle", "line")
TOOL_ICON_SIZE = 18
LINE_WIDTHS_MM = (0.25, 0.5, 1.0, 2.0)
_SHAPE_BUTTON_STYLE = (
    "QToolButton { background: transparent; border: none; border-radius: 6px; padding: 5px 26px 5px 7px; }"
    "QToolButton:hover { background: rgba(128, 128, 128, 40); }"
    "QToolButton:pressed { background: rgba(128, 128, 128, 70); }"
    "QToolButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: right center; width: 7px; height: 4px; margin-right: 8px; }"
)
_SHAPE_GRID_STYLE = (
    "QToolButton { background: transparent; border: none; border-radius: 6px; padding: 6px; }"
    "QToolButton:hover { background: rgba(128, 128, 128, 40); }"
)


def menu_style(palette: QPalette) -> str:
    accent = (system_accent_colour() or palette.color(QPalette.ColorRole.Highlight)).name()
    text = palette.color(QPalette.ColorRole.HighlightedText).name()
    return (
        "QMenu { padding: 6px 0px; }"
        "QMenu::item { padding: 6px 24px 6px 16px; margin: 0px 6px; border-radius: 5px; }"
        f"QMenu::item:selected {{ background: {accent}; color: {text}; }}"
        "QMenu::item:selected:disabled { background: transparent; }"
        "QMenu::separator { height: 1px; margin: 6px 0px; }"
    )


def _spin_style(palette: QPalette) -> str:
    background, border = field_colours(palette)
    return (
        f"QAbstractSpinBox {{ background: {background}; border: 1px solid {border}; border-radius: 7px;"
        " padding: 4px 24px 4px 10px; }"
        " QLineEdit { border: none; background: transparent; padding: 0px; }"
    )


FONT_FAVOURITES = ("Helvetica", "Times", "Menlo")
FONT_LIST_HEIGHT = 420
FONT_LIST_PADDING = 2 * (16 + 6) + 16


def font_list_style(palette: QPalette) -> str:
    accent = (system_accent_colour() or palette.color(QPalette.ColorRole.Highlight)).name()
    text = palette.color(QPalette.ColorRole.WindowText).name()
    selected_text = palette.color(QPalette.ColorRole.HighlightedText).name()
    background = palette.color(QPalette.ColorRole.Window).name()
    return (
        f"QListWidget {{ background: {background}; color: {text}; border: none; padding: 6px 0px; outline: none; }}"
        "QListWidget::item { padding: 6px 16px; margin: 0px 6px; border-radius: 5px; }"
        f"QListWidget::item:selected {{ background: {accent}; color: {selected_text}; }}"
    )


class _FontField(QFontComboBox):
    """Font dropdown listing each family in its own typeface, active one in accent colour."""

    paintEvent = PopupField.paintEvent

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(30)
        self._list = QListWidget(self)
        self._list.setWindowFlags(Qt.WindowType.Popup)
        self._list.setFrameShape(QFrame.Shape.NoFrame)
        self._list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._list.setStyleSheet(font_list_style(self.palette()))
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._content_width = 0
        self._populate_list()
        self._list.itemClicked.connect(self._on_item_chosen)
        self._list.itemActivated.connect(self._on_item_chosen)

    def showPopup(self) -> None:
        current = self.currentFont().family()
        for row in range(self._list.count()):
            item = self._list.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == current:
                self._list.setCurrentItem(item)
                self._list.scrollToItem(item)
                break
        self._list.setFixedWidth(max(self.width(), self._content_width + FONT_LIST_PADDING))
        self._list.setFixedHeight(FONT_LIST_HEIGHT)
        self._list.move(self.mapToGlobal(QPoint(0, self.height() + 4)))
        self._list.show()

    def _populate_list(self) -> None:
        for family in FONT_FAVOURITES:
            self._add_family_item(family)
        self._add_separator_item()
        for family in QFontDatabase.families():
            self._add_family_item(family)

    def _add_family_item(self, family: str) -> None:
        item = QListWidgetItem(family)
        item.setData(Qt.ItemDataRole.UserRole, family)
        font = QFont(family)
        item.setFont(font)
        self._list.addItem(item)
        self._content_width = max(self._content_width, QFontMetrics(font).horizontalAdvance(family))

    def _add_separator_item(self) -> None:
        item = QListWidgetItem()
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        item.setSizeHint(QSize(0, 13))
        self._list.addItem(item)
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Plain)
        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(16, 6, 16, 6)
        layout.addWidget(line)
        self._list.setItemWidget(item, holder)

    def _on_item_chosen(self, item: QListWidgetItem) -> None:
        family = item.data(Qt.ItemDataRole.UserRole)
        if not family:
            return
        self._list.hide()
        self.setCurrentFont(QFont(family))


class EditorToolbar(QWidget):
    tool_selected = pyqtSignal(str)
    shape_requested = pyqtSignal(str)
    image_requested = pyqtSignal()
    text_requested = pyqtSignal()
    fill_toggled = pyqtSignal(bool)
    line_width_selected = pyqtSignal(int)
    font_selected = pyqtSignal(str)
    font_size_selected = pyqtSignal(int)
    bold_toggled = pyqtSignal(bool)
    italic_toggled = pyqtSignal(bool)
    underline_toggled = pyqtSignal(bool)
    rotate_requested = pyqtSignal()
    send_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAutoFillBackground(True)
        bar = QHBoxLayout(self)
        bar.setContentsMargins(8, 16, 8, 12)
        bar.setSpacing(8)
        self.tool_group = QButtonGroup(self)
        self.tool_group.setExclusive(True)
        self._tool_buttons: dict[str, QPushButton] = {}
        bar.addWidget(self._make_tool_button("select"))
        bar.addWidget(self._make_shape_button())
        bar.addWidget(self._make_action_button("photo", "Image", self.image_requested.emit))
        bar.addWidget(self._make_action_button(TOOL_SYMBOLS["text"], TOOL_LABELS["text"], self.text_requested.emit))
        self._rotate_button = self._make_action_button("rotate.right", "Rotate 90°", self.rotate_requested.emit)
        bar.addWidget(self._rotate_button)
        self._context_separator = self._make_separator()
        bar.addWidget(self._context_separator)
        bar.addWidget(self._make_shape_group())
        bar.addWidget(self._make_text_group())
        bar.addStretch(1)
        self._send_button = self._make_action_button("paperplane", "Send to Playground", self.send_requested.emit)
        bar.addWidget(self._send_button)
        self._style_bar()
        self.setFixedHeight(self._full_height())

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:
            self._style_bar()

    def set_active_tool(self, tool: str) -> None:
        if tool in self._tool_buttons:
            self._tool_buttons[tool].setChecked(True)

    def set_fill_enabled(self, enabled: bool) -> None:
        self._fill_button.setEnabled(enabled)

    def set_fill_checked(self, filled: bool) -> None:
        self._fill_button.blockSignals(True)
        self._fill_button.setChecked(filled)
        self._fill_button.blockSignals(False)

    def set_width_enabled(self, enabled: bool) -> None:
        self._width_combo.setEnabled(enabled)

    def set_width_index(self, index: int) -> None:
        self._width_combo.blockSignals(True)
        self._width_combo.setCurrentIndex(index)
        self._width_combo.blockSignals(False)

    def set_rotate_enabled(self, enabled: bool) -> None:
        self._rotate_button.setEnabled(enabled)

    def set_send_enabled(self, enabled: bool) -> None:
        self._send_button.setEnabled(enabled)

    def set_context(self, shapes: bool, text: bool) -> None:
        self._shape_group.setVisible(shapes)
        self._text_group.setVisible(text)
        self._context_separator.setVisible(shapes or text)

    def set_text_format(self, family: str, size: int, bold: bool, italic: bool, underline: bool) -> None:
        widgets = (self._font_combo, self._size_spin, self._bold_button, self._italic_button, self._underline_button)
        for widget in widgets:
            widget.blockSignals(True)
        self._font_combo.setCurrentFont(QFont(family))
        self._size_spin.setValue(size)
        self._bold_button.setChecked(bold)
        self._italic_button.setChecked(italic)
        self._underline_button.setChecked(underline)
        for widget in widgets:
            widget.blockSignals(False)

    def _full_height(self) -> int:
        groups = (self._shape_group, self._text_group)
        for group in groups:
            group.setVisible(True)
        self.layout().invalidate()
        height = self.sizeHint().height()
        for group in groups:
            group.setVisible(False)
        self.layout().invalidate()
        return height

    def _style_bar(self) -> None:
        colour = window_bar_colour(is_dark(QApplication.palette()))
        if colour is None:
            colour = QApplication.palette().color(QPalette.ColorRole.Window)
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, colour)
        self.setPalette(palette)
        self._size_spin.setStyleSheet(_spin_style(self.palette()))

    def _make_tool_button(self, tool: str) -> QPushButton:
        button = QPushButton()
        set_ghost_button(button, TOOL_SYMBOLS[tool], TOOL_LABELS[tool], size=TOOL_ICON_SIZE)
        button.setCheckable(True)
        button.setChecked(tool == "select")
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(lambda _checked, t=tool: self.tool_selected.emit(t))
        self.tool_group.addButton(button)
        self._tool_buttons[tool] = button
        return button

    def _make_shape_button(self) -> QToolButton:
        button = QToolButton()
        menu = QMenu(button)
        grid_host = QWidget()
        grid_host.setStyleSheet(_SHAPE_GRID_STYLE)
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(8, 8, 8, 8)
        grid.setSpacing(4)
        for index, tool in enumerate(SHAPE_TOOLS):
            tile = QToolButton()
            tile.setIcon(sf_icon(TOOL_SYMBOLS[tool], symbol_colour(self.palette())) or QIcon())
            tile.setIconSize(QSize(TOOL_ICON_SIZE, TOOL_ICON_SIZE))
            tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            tile.setCursor(Qt.CursorShape.PointingHandCursor)
            tile.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            tile.clicked.connect(lambda _checked=False, t=tool: (menu.close(), self.shape_requested.emit(t)))
            grid.addWidget(tile, index // 2, index % 2)
        grid_action = QWidgetAction(menu)
        grid_action.setDefaultWidget(grid_host)
        menu.addAction(grid_action)
        button.setMenu(menu)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        set_ghost_button(button, SHAPE_BUTTON_SYMBOL, "Shapes", size=TOOL_ICON_SIZE)
        button.setStyleSheet(_SHAPE_BUTTON_STYLE)
        return button

    def _make_fill_button(self) -> QPushButton:
        button = QPushButton()
        set_ghost_button(button, "square.fill", "Fill", size=TOOL_ICON_SIZE)
        button.setCheckable(True)
        button.setEnabled(False)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.toggled.connect(self.fill_toggled.emit)
        self._fill_button = button
        return button

    def _make_width_combo(self) -> QComboBox:
        combo = QComboBox()
        for width in LINE_WIDTHS_MM:
            combo.addItem(f"{width:g} mm", width)
        combo.setEnabled(False)
        combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        combo.currentIndexChanged.connect(self.line_width_selected.emit)
        self._width_combo = combo
        return combo

    def _make_separator(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.VLine)
        line.setFrameShadow(QFrame.Shadow.Plain)
        line.setFixedHeight(22)
        line.setVisible(False)
        return line

    def _make_shape_group(self) -> QWidget:
        group = QWidget()
        row = QHBoxLayout(group)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(self._make_fill_button())
        row.addWidget(self._make_width_combo())
        group.setVisible(False)
        self._shape_group = group
        return group

    def _make_text_group(self) -> QWidget:
        group = QWidget()
        row = QHBoxLayout(group)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self._font_combo = _FontField()
        self._font_combo.setFixedWidth(200)
        self._font_combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._font_combo.currentFontChanged.connect(lambda font: self.font_selected.emit(font.family()))
        self._size_spin = IntStepperBox()
        self._size_spin.setRange(1, 400)
        self._size_spin.setFixedWidth(76)
        self._size_spin.setMinimumHeight(30)
        self._size_spin.setStyleSheet(_spin_style(self.palette()))
        self._size_spin.valueChanged.connect(self.font_size_selected.emit)
        self._bold_button = self._make_format_button("bold", "Bold", self.bold_toggled)
        self._italic_button = self._make_format_button("italic", "Italic", self.italic_toggled)
        self._underline_button = self._make_format_button("underline", "Underline", self.underline_toggled)
        for widget in (
            self._font_combo,
            self._size_spin,
            self._bold_button,
            self._italic_button,
            self._underline_button,
        ):
            widget.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            row.addWidget(widget)
        self._size_spin.lineEdit().setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        group.setVisible(False)
        self._text_group = group
        return group

    def _make_format_button(self, symbol: str, label: str, signal: pyqtSignal) -> QPushButton:
        button = QPushButton()
        set_ghost_button(button, symbol, label, size=TOOL_ICON_SIZE)
        button.setCheckable(True)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.toggled.connect(signal.emit)
        return button

    def _make_action_button(self, symbol: str, label: str, on_click) -> QPushButton:
        button = QPushButton()
        set_ghost_button(button, symbol, label, size=TOOL_ICON_SIZE)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(lambda _checked=False: on_click())
        return button

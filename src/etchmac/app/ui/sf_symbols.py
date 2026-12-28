from __future__ import annotations

from PyQt6.QtCore import QByteArray, QEvent, QObject, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PyQt6.QtWidgets import QAbstractButton, QApplication, QWidget

from ...appearance import is_dark

try:
    import AppKit
except ImportError:  # not macOS, or PyObjC is not installed
    AppKit = None

_SCALE = 2  # render at 2x for Retina displays
_SYMBOL = "sfSymbol"
_LABEL = "sfLabel"
_SIZE = "sfSize"
_ACCENT = "sfAccent"
_GHOST = "sfGhost"
_HOVER = "sfHover"
_GHOST_STYLE = (
    "QAbstractButton { background: transparent; border: none; border-radius: 6px; padding: 5px 7px; }"
    "QAbstractButton:hover { background: rgba(128, 128, 128, 40); }"
    "QAbstractButton:pressed { background: rgba(128, 128, 128, 70); }"
)


def sf_icon(name: str, colour: QColor, size: int = 16) -> QIcon | None:
    """MacOS SF Symbol tinted to colour, or None when SF Symbols are unavailable."""
    if AppKit is None:
        return None
    image = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, None)
    if image is None:
        return None
    config = AppKit.NSImageSymbolConfiguration.configurationWithPointSize_weight_scale_(size * _SCALE, 0.0, 2)
    rep = AppKit.NSBitmapImageRep.imageRepWithData_(image.imageWithSymbolConfiguration_(config).TIFFRepresentation())
    if rep is None:
        return None
    png = rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypePNG, None)
    if png is None:
        return None
    source = QPixmap()
    if not source.loadFromData(QByteArray(bytes(png)), "PNG"):
        return None
    source = source.scaled(
        size * _SCALE,
        size * _SCALE,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    source.setDevicePixelRatio(_SCALE)
    tinted = QPixmap(source.size())
    tinted.fill(Qt.GlobalColor.transparent)
    tinted.setDevicePixelRatio(_SCALE)
    painter = QPainter(tinted)
    painter.drawPixmap(0, 0, source)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(QRectF(0, 0, size, size), colour)
    painter.end()
    return QIcon(tinted)


def window_bar_colour(dark: bool) -> QColor | None:
    """macOS window background for the light or dark appearance, or None off-mac."""
    if AppKit is None:
        return None
    name = AppKit.NSAppearanceNameDarkAqua if dark else AppKit.NSAppearanceNameAqua
    appearance = AppKit.NSAppearance.appearanceNamed_(name)
    resolved: list[QColor] = []

    def resolve() -> None:
        colour = AppKit.NSColor.windowBackgroundColor().colorUsingColorSpace_(AppKit.NSColorSpace.sRGBColorSpace())
        resolved.append(QColor.fromRgbF(colour.redComponent(), colour.greenComponent(), colour.blueComponent()))

    appearance.performAsCurrentDrawingAppearance_(resolve)
    return resolved[0] if resolved else None


def system_accent_colour() -> QColor | None:
    """The macOS system accent colour (System Settings > Appearance), or None off-mac."""
    if AppKit is None:
        return None
    colour = AppKit.NSColor.controlAccentColor().colorUsingColorSpace_(AppKit.NSColorSpace.sRGBColorSpace())
    if colour is None:
        return None
    return QColor.fromRgbF(colour.redComponent(), colour.greenComponent(), colour.blueComponent())


def is_dark_theme() -> bool:
    """Dark appearance from the macOS effective appearance, falling back to the application palette."""
    if AppKit is None:
        return is_dark(QApplication.palette())
    app = AppKit.NSApplication.sharedApplication()
    appearance = app.effectiveAppearance()
    match = appearance.bestMatchFromAppearancesWithNames_(
        [AppKit.NSAppearanceNameAqua, AppKit.NSAppearanceNameDarkAqua]
    )
    return match == AppKit.NSAppearanceNameDarkAqua


def symbol_colour(palette, accent: bool = False) -> QColor:
    if accent:
        return QColor(Qt.GlobalColor.white)
    return QColor("#f5f5f7") if is_dark_theme() else QColor("#1d1d1f")


def set_symbol_button(
    button: QAbstractButton, symbol: str, label: str, accent: bool = False, size: int = 16, tooltip: str | None = None
) -> None:
    """Icon-only button with the label as tooltip; shows the label as text when SF Symbols are unavailable."""
    button.setProperty(_SYMBOL, symbol)
    button.setProperty(_LABEL, label)
    button.setProperty(_SIZE, size)
    button.setProperty(_ACCENT, accent)
    button.setAccessibleName(label)
    button.setToolTip(tooltip or label)
    _apply_symbol(button)


class _HoverAccent(QObject):
    """Repaints a ghost button's icon when the pointer enters or leaves it."""

    def __init__(self, button: QAbstractButton) -> None:
        super().__init__(button)
        self._button = button

    def eventFilter(self, _obj, event) -> bool:  # noqa: N802
        if event.type() in (QEvent.Type.Enter, QEvent.Type.Leave):
            self._button.setProperty(_HOVER, event.type() == QEvent.Type.Enter)
            _apply_symbol(self._button)
        return False


def set_ghost_button(button: QAbstractButton, symbol: str, label: str, size: int = 16) -> None:
    """Borderless icon button; the icon takes the accent colour when checked or hovered."""
    button.setProperty(_GHOST, True)
    button.setStyleSheet(_GHOST_STYLE)
    set_symbol_button(button, symbol, label, size=size)
    button.toggled.connect(lambda _checked: _apply_symbol(button))
    button.installEventFilter(_HoverAccent(button))


def set_symbol_icon(button: QAbstractButton, symbol: str) -> None:
    button.setProperty(_SYMBOL, symbol)
    _apply_symbol(button)


def refresh_symbol_buttons(root: QWidget) -> None:
    for button in root.findChildren(QAbstractButton):
        if button.property(_SYMBOL):
            _apply_symbol(button)


def _apply_symbol(button: QAbstractButton) -> None:
    size = int(button.property(_SIZE))
    colour = symbol_colour(button.palette(), bool(button.property(_ACCENT)))
    if button.property(_GHOST) and button.isEnabled() and (button.isChecked() or button.property(_HOVER)):
        colour = system_accent_colour() or QColor(button.palette().color(QPalette.ColorRole.Highlight))
    icon = sf_icon(button.property(_SYMBOL), colour, size)
    if icon is None:
        button.setText(button.property(_LABEL))
        return
    disabled = sf_icon(button.property(_SYMBOL), QColor("#8e8e93"), size)
    if disabled is not None:
        icon.addPixmap(disabled.pixmap(QSize(size, size)), QIcon.Mode.Disabled)
    button.setText("")
    button.setIcon(icon)
    button.setIconSize(QSize(size, size))

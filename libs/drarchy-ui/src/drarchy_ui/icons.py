"""Load and tint locally packaged SVG icons."""

from __future__ import annotations

import re
from functools import lru_cache
from importlib.resources import files

from PySide6.QtCore import QByteArray, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QIconEngine, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

from .theme import to_qcolor


@lru_cache(maxsize=32)
def _read_svg(name: str) -> bytes | None:
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        return None
    try:
        return files("drarchy_ui").joinpath("assets", "icons", f"{name}.svg").read_bytes()
    except FileNotFoundError:
        return None


class _SvgIconEngine(QIconEngine):
    def __init__(self, svg: bytes, normal: QColor, disabled: QColor) -> None:
        super().__init__()
        self._svg = svg
        self._normal = QColor(normal)
        self._disabled = QColor(disabled)
        self._renderers = tuple(
            QSvgRenderer(QByteArray(svg.replace(b"currentColor", color.name().encode("ascii"))))
            for color in (normal, disabled)
        )

    def clone(self) -> QIconEngine:
        return _SvgIconEngine(self._svg, self._normal, self._disabled)

    def paint(self, painter: QPainter, rect: QRect, mode: QIcon.Mode, state: QIcon.State) -> None:
        disabled = mode == QIcon.Mode.Disabled
        color = self._disabled if disabled else self._normal
        side = min(rect.width(), rect.height())
        bounds = QRectF(0, 0, side, side)
        bounds.moveCenter(QRectF(rect).center())
        painter.save()
        painter.setOpacity(painter.opacity() * color.alphaF())
        self._renderers[disabled].render(painter, bounds)
        painter.restore()

    def pixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QPixmap:
        return self.scaledPixmap(size, mode, state, 1.0)

    def scaledPixmap(
        self, size: QSize, mode: QIcon.Mode, state: QIcon.State, scale: float
    ) -> QPixmap:
        if size.isEmpty():
            return QPixmap()
        pixmap = QPixmap(size * scale)
        pixmap.fill(Qt.GlobalColor.transparent)
        pixmap.setDevicePixelRatio(scale)
        with QPainter(pixmap) as painter:
            self.paint(painter, QRect(0, 0, size.width(), size.height()), mode, state)
        return pixmap


def get_icon(
    name: str,
    color: QColor | str | None = None,
    *,
    disabled_color: QColor | str | None = None,
) -> QIcon:
    """Return a scalable local icon, or an empty QIcon for an unknown name.

    Colors default to the current application palette. Request the icon again
    after theme changes when passing a QIcon directly to a widget.
    """
    svg = _read_svg(name)
    if svg is None:
        return QIcon()
    palette = QApplication.palette()
    normal = palette.color(QPalette.ColorRole.WindowText) if color is None else color
    disabled = (
        palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText)
        if disabled_color is None
        else disabled_color
    )
    return QIcon(
        _SvgIconEngine(
            svg,
            to_qcolor(normal) if isinstance(normal, str) else normal,
            to_qcolor(disabled) if isinstance(disabled, str) else disabled,
        )
    )

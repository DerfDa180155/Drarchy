"""Themed horizontal and vertical Qt sliders."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPaintEvent
from PySide6.QtWidgets import QSlider, QStyle, QStyleOptionSlider, QWidget

from ..theme import QtTheme
from ._style import active_qt_theme


class DrarchySlider(QSlider):
    """A Qt slider styled by the application's central stylesheet."""

    def __init__(
        self, orientation: Qt.Orientation = Qt.Orientation.Horizontal, parent: QWidget | None = None
    ) -> None:
        super().__init__(orientation, parent)

    def paintEvent(self, event: QPaintEvent) -> None:
        qt_theme = active_qt_theme()
        if qt_theme is not None:
            self._paint_track(qt_theme)
        super().paintEvent(event)

    def _paint_track(self, qt_theme: QtTheme) -> None:
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        style = self.style()
        control = QStyle.ComplexControl.CC_Slider
        track = QRectF(
            style.subControlRect(control, option, QStyle.SubControl.SC_SliderGroove, self)
        )
        handle = style.subControlRect(control, option, QStyle.SubControl.SC_SliderHandle, self)
        span = QRectF(track)
        horizontal = self.orientation() == Qt.Orientation.Horizontal
        if horizontal:
            position = min(track.right(), max(track.left(), handle.center().x()))
            if option.upsideDown:
                span.setLeft(position)
            else:
                span.setRight(position)
        else:
            position = min(track.bottom(), max(track.top(), handle.center().y()))
            if option.upsideDown:
                span.setTop(position)
            else:
                span.setBottom(position)
        radius = (track.height() if horizontal else track.width()) / 2
        shape = QPainterPath()
        shape.addRoundedRect(track, radius, radius)
        enabled = self.isEnabled()
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.fillPath(
                shape, qt_theme.color("border_inactive" if enabled else "disabled_border")
            )
            painter.setClipPath(shape)
            painter.fillRect(span, qt_theme.color("primary" if enabled else "disabled_text"))

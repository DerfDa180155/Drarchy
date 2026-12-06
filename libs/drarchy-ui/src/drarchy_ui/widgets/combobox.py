"""A theme-aware Qt combo box."""

from __future__ import annotations

from PySide6.QtGui import QIcon, QPainter, QPaintEvent
from PySide6.QtWidgets import QComboBox, QStyle, QStyleOptionComboBox, QWidget

from ..icons import get_icon
from ._style import active_qt_theme, bind_theme


class DrarchyComboBox(QComboBox):
    """A Qt combo box with a theme-colored dropdown indicator."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._arrow = QIcon()
        bind_theme(self._update_theme)

    def _update_theme(self) -> None:
        qt_theme = active_qt_theme()
        if qt_theme is not None:
            self._arrow = get_icon("chevron-down", qt_theme.color("text_muted"))
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        if self._arrow.isNull():
            return
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        rect = self.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, option, QStyle.SubControl.SC_ComboBoxArrow, self
        )
        mode = QIcon.Mode.Normal if self.isEnabled() else QIcon.Mode.Disabled
        with QPainter(self) as painter:
            self._arrow.paint(painter, rect, mode=mode)

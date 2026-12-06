"""A themed checkbox that retains Qt check-state and tristate behavior."""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QIcon, QPainter, QPaintEvent
from PySide6.QtWidgets import QCheckBox, QStyle, QStyleOptionButton, QWidget

from ..icons import get_icon
from ._style import active_qt_theme, bind_theme


class DrarchyCheckbox(QCheckBox):
    """A Qt checkbox with theme-colored SVG check and partial marks."""

    def __init__(
        self, text: str = "", parent: QWidget | None = None, *, checked: bool = False
    ) -> None:
        super().__init__(text, parent)
        self.setChecked(checked)
        self._mark = QIcon()
        self._partial_mark = QIcon()
        bind_theme(self._update_theme)

    def _update_theme(self) -> None:
        qt_theme = active_qt_theme()
        if qt_theme is not None:
            color = qt_theme.color("on_primary")
            self._mark = get_icon("check", color)
            self._partial_mark = get_icon("minus", color)
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        if self.checkState() == Qt.CheckState.Unchecked or self._mark.isNull():
            return
        qt_theme = active_qt_theme()
        assert qt_theme is not None
        option = QStyleOptionButton()
        self.initStyleOption(option)
        indicator = self.style().subElementRect(
            QStyle.SubElement.SE_CheckBoxIndicator, option, self
        )
        side = min(indicator.width(), indicator.height()) - 2 * qt_theme.theme.ui.border_width
        if side <= 0:
            return
        rect = QRect(0, 0, side, side)
        rect.moveCenter(indicator.center())
        partial = self.checkState() == Qt.CheckState.PartiallyChecked
        icon = self._partial_mark if partial else self._mark
        mode = QIcon.Mode.Normal if self.isEnabled() else QIcon.Mode.Disabled
        with QPainter(self) as painter:
            icon.paint(painter, rect, mode=mode)

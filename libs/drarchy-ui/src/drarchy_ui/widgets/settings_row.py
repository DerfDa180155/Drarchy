"""Presentation-only row pairing text with a control."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..icons import get_icon
from ._style import active_qt_theme, bind_theme
from .label import DrarchyLabel


class DrarchySettingsRow(QWidget):
    """Show an optional icon, descriptive text, and any Qt control."""

    def __init__(
        self,
        title: str,
        control: QWidget,
        parent: QWidget | None = None,
        *,
        description: str | None = None,
        icon: QIcon | str | None = None,
    ) -> None:
        super().__init__(parent)
        self.control = control
        self._icon = icon
        self._layout = QHBoxLayout(self)
        self._icon_label = QLabel()
        if icon is not None:
            self._layout.addWidget(self._icon_label, alignment=Qt.AlignmentFlag.AlignVCenter)
        else:
            self._icon_label.setParent(self)
            self._icon_label.hide()

        self._text = QVBoxLayout()
        self.title_label = DrarchyLabel(title)
        self.title_label.setWordWrap(True)
        self.title_label.setTextFormat(Qt.TextFormat.PlainText)
        self.title_label.setBuddy(control)
        self._text.addWidget(self.title_label)
        if description:
            label = DrarchyLabel(description, variant="muted")
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            self._text.addWidget(label)
            if not control.accessibleDescription():
                control.setAccessibleDescription(description)
        if not control.accessibleName():
            control.setAccessibleName(title)
        self._layout.addLayout(self._text, 1)
        self._layout.addWidget(control, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        bind_theme(self._update_theme)

    def _update_theme(self) -> None:
        qt_theme = active_qt_theme()
        if qt_theme is not None:
            spacing = qt_theme.theme.spacing
            self._layout.setContentsMargins(0, spacing.sm, 0, spacing.sm)
            self._layout.setSpacing(spacing.md)
            self._text.setSpacing(spacing.xs)
        if self._icon is None:
            return
        if isinstance(self._icon, str):
            color = qt_theme.color("text_muted") if qt_theme is not None else None
            icon = get_icon(self._icon, color)
        else:
            icon = self._icon
        side = qt_theme.theme.ui.icon_size if qt_theme is not None else self.fontMetrics().height()
        mode = QIcon.Mode.Normal if self.isEnabled() else QIcon.Mode.Disabled
        self._icon_label.setPixmap(icon.pixmap(QSize(side, side), self.devicePixelRatioF(), mode))

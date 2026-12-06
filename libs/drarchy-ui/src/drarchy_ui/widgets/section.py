"""Vertical grouping with a heading and optional description."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ._style import active_qt_theme, bind_theme
from .label import DrarchyLabel


class DrarchySection(QWidget):
    """Group arbitrary widgets under a shared heading."""

    def __init__(
        self, title: str, parent: QWidget | None = None, *, description: str | None = None
    ) -> None:
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._header = QVBoxLayout()
        self.title_label = DrarchyLabel(title, variant="section")
        self.title_label.setTextFormat(Qt.TextFormat.PlainText)
        self.title_label.setWordWrap(True)
        self._header.addWidget(self.title_label)
        if description:
            label = DrarchyLabel(description, variant="muted")
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            self._header.addWidget(label)
        self._layout.addLayout(self._header)
        self.content_layout = QVBoxLayout()
        self._layout.addLayout(self.content_layout)
        bind_theme(self._update_theme)

    def _update_theme(self) -> None:
        qt_theme = active_qt_theme()
        if qt_theme is not None:
            spacing = qt_theme.theme.spacing
            self._layout.setSpacing(spacing.lg)
            self._header.setSpacing(spacing.xs)
            self.content_layout.setSpacing(spacing.md)

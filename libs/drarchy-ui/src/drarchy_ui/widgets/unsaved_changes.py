"""Reusable footer for pending settings changes."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QWidget

from ._style import active_qt_theme, bind_theme
from .button import DrarchyButton
from .label import DrarchyLabel


class DrarchyUnsavedChangesBar(QFrame):
    """Offer Apply and Discard actions without owning the pending changes."""

    apply_requested = Signal()
    discard_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        message = DrarchyLabel("You have unsaved changes")
        message.setWordWrap(True)
        self._layout.addWidget(message, 1)

        discard = DrarchyButton("Discard")
        discard.clicked.connect(self.discard_requested.emit)
        self._layout.addWidget(discard)
        apply = DrarchyButton("Apply", variant="primary")
        apply.clicked.connect(self.apply_requested.emit)
        self._layout.addWidget(apply)
        bind_theme(self._update_theme)

    def _update_theme(self) -> None:
        theme = active_qt_theme()
        if theme is not None:
            spacing = theme.theme.spacing
            self._layout.setContentsMargins(spacing.lg, spacing.sm, spacing.lg, spacing.sm)
            self._layout.setSpacing(spacing.md)

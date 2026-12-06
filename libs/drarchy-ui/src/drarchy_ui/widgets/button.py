"""Buttons supporting shared styles and optional named icons."""

from __future__ import annotations

from typing import Literal

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QPushButton, QToolButton, QWidget

from ._style import (
    active_qt_theme,
    bind_theme,
    refresh_button_icon,
    set_button_icon,
    set_style_property,
)

ButtonVariant = Literal["primary", "secondary", "outline", "ghost", "danger", "success"]
_ICON_COLORS = {
    "primary": "on_primary",
    "secondary": "text",
    "outline": "primary",
    "ghost": "text_muted",
    "danger": "on_error",
    "success": "on_success",
}


class DrarchyButton(QPushButton):
    """A push button with a semantic appearance variant."""

    def __init__(
        self,
        text: str = "",
        parent: QWidget | None = None,
        *,
        variant: ButtonVariant = "secondary",
        icon: QIcon | str | None = None,
    ) -> None:
        super().__init__(text, parent)
        set_button_icon(self, icon)
        self.set_variant(variant)
        bind_theme(self._update_theme)

    @property
    def variant(self) -> ButtonVariant:
        return self._variant

    def set_variant(self, variant: ButtonVariant) -> None:
        """Set the button appearance without changing its Qt behavior."""
        if variant not in _ICON_COLORS:
            raise ValueError(f"Unknown button variant: {variant!r}")
        self._variant = variant
        set_style_property(self, "drarchyVariant", variant)
        self._update_theme()

    def _update_theme(self) -> None:
        refresh_button_icon(self, _ICON_COLORS[self.variant])


class DrarchyIconButton(QToolButton):
    """An icon-only tool button with an explicit accessible name."""

    def __init__(
        self,
        icon: QIcon | str,
        parent: QWidget | None = None,
        *,
        accessible_name: str,
        tooltip: str | None = None,
    ) -> None:
        if not accessible_name.strip():
            raise ValueError("An icon button needs an accessible name")
        super().__init__(parent)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(accessible_name)
        if tooltip is not None:
            self.setToolTip(tooltip)
        set_button_icon(self, icon)
        bind_theme(self._update_theme)

    def _update_theme(self) -> None:
        refresh_button_icon(self, "text_muted")
        qt_theme = active_qt_theme()
        if qt_theme is not None:
            ui, spacing = qt_theme.theme.ui, qt_theme.theme.spacing
            side = max(ui.button_height, ui.icon_size + 2 * (spacing.xs + ui.border_width))
            self.setFixedSize(side, side)

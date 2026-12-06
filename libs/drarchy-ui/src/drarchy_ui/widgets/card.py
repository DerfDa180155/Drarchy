"""Lightweight surface for grouping arbitrary Qt content."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget

from ._style import active_qt_theme, bind_theme, set_style_property


class DrarchyCard(QFrame):
    """A themed surface exposing a layout for widgets and nested layouts."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        bordered: bool = True,
        padding: int | None = None,
    ) -> None:
        super().__init__(parent)
        self.content_layout = QVBoxLayout(self)
        self._padding = padding
        self.set_bordered(bordered)
        bind_theme(self._update_theme)

    def set_bordered(self, bordered: bool) -> None:
        """Enable or disable the surface border."""
        set_style_property(self, "drarchyBorder", bordered)

    def set_padding(self, padding: int | None) -> None:
        """Use explicit logical pixels or the theme default when padding is None."""
        self._padding = padding
        self._update_theme()

    def _update_theme(self) -> None:
        theme = active_qt_theme()
        if theme is not None:
            spacing = theme.theme.spacing
            padding = spacing.lg if self._padding is None else self._padding
            self.content_layout.setSpacing(spacing.md)
        else:
            padding = -1 if self._padding is None else self._padding
        self.content_layout.setContentsMargins(padding, padding, padding, padding)

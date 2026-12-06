"""Styled single-line text input."""

from __future__ import annotations

from PySide6.QtWidgets import QLineEdit, QWidget

from ._style import set_style_property


class DrarchyInput(QLineEdit):
    """A line edit with an optional application-controlled error state."""

    def __init__(
        self,
        text: str = "",
        parent: QWidget | None = None,
        *,
        placeholder: str | None = None,
        error: bool = False,
    ) -> None:
        super().__init__(text, parent)
        if placeholder is not None:
            self.setPlaceholderText(placeholder)
        self.set_error(error)

    def set_error(self, error: bool) -> None:
        """Show or clear error styling."""
        set_style_property(self, "drarchyError", error)

    def has_error(self) -> bool:
        """Return whether error styling is requested."""
        return bool(self.property("drarchyError"))

"""Text roles for common headings and body copy."""

from __future__ import annotations

from typing import Literal

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel, QWidget

from ._style import active_qt_theme, bind_theme, set_style_property

LabelVariant = Literal["heading", "section", "body", "muted", "caption", "monospace"]
_VARIANTS = {"heading", "section", "body", "muted", "caption", "monospace"}


class DrarchyLabel(QLabel):
    """A Qt label with a semantic text role."""

    def __init__(
        self, text: str = "", parent: QWidget | None = None, *, variant: LabelVariant = "body"
    ) -> None:
        super().__init__(text, parent)
        self._variant: LabelVariant = "body"
        self.set_variant(variant)
        bind_theme(self._update_theme)

    @property
    def variant(self) -> LabelVariant:
        return self._variant

    def set_variant(self, variant: LabelVariant) -> None:
        """Set the label's semantic text role."""
        if variant not in _VARIANTS:
            raise ValueError(f"Unknown label variant: {variant!r}")
        if self._variant == "monospace" and variant != "monospace":
            self.setFont(QFont())
        self._variant = variant
        set_style_property(self, "drarchyVariant", variant)
        self._update_theme()

    def _update_theme(self) -> None:
        qt_theme = active_qt_theme()
        if self.variant == "monospace" and qt_theme is not None:
            self.setFont(qt_theme.font(monospace=True))

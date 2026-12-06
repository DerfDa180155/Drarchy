"""Native top-level windows with common Drarchy defaults."""

from __future__ import annotations

from PySide6.QtWidgets import QMainWindow, QWidget


class DrarchyWindow(QMainWindow):
    """A QMainWindow sized for Drarchy desktop applications."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        initial_size: tuple[int, int] = (1100, 750),
        minimum_size: tuple[int, int] = (900, 600),
    ) -> None:
        super().__init__(parent)
        self.setMinimumSize(*minimum_size)
        self.resize(*initial_size)

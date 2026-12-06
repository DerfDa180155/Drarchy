"""Reusable sidebar and exclusive navigation items."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QButtonGroup, QPushButton, QVBoxLayout, QWidget

from ._style import active_qt_theme, bind_theme, refresh_button_icon, set_button_icon
from .label import DrarchyLabel


class DrarchySidebarItem(QPushButton):
    """A checkable navigation button normally managed by DrarchySidebar."""

    def __init__(
        self, text: str, parent: QWidget | None = None, *, icon: QIcon | str | None = None
    ) -> None:
        super().__init__(text, parent)
        self.setCheckable(True)
        set_button_icon(self, icon)
        self.toggled.connect(self._update_theme)
        bind_theme(self._update_theme)

    def _update_theme(self) -> None:
        refresh_button_icon(self, "primary" if self.isChecked() else "text_muted")


class DrarchySidebar(QWidget):
    """Select one of a sequence of navigation items by index."""

    current_index_changed = Signal(int)

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        header: QWidget | None = None,
        footer: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._layout = QVBoxLayout(self)
        self._items = QVBoxLayout()
        self._buttons = QButtonGroup(self)
        self._buttons.idToggled.connect(self._on_item_toggled)
        if header is not None:
            self._layout.addWidget(header)
        self._layout.addLayout(self._items)
        self._layout.addStretch()
        if footer is not None:
            self._layout.addWidget(footer)
        self._count = 0
        bind_theme(self._update_theme)

    def add_group(self, title: str) -> DrarchyLabel:
        """Insert a heading for the navigation items that follow."""
        label = DrarchyLabel(title, variant="caption")
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        self._items.addWidget(label)
        return label

    def add_item(
        self, text: str, *, icon: QIcon | str | None = None, enabled: bool = True
    ) -> DrarchySidebarItem:
        """Append a navigation item and select it if it is the first."""
        item = DrarchySidebarItem(text, self, icon=icon)
        item.setEnabled(enabled)
        index = self._count
        self._count += 1
        self._buttons.addButton(item, index)
        self._items.addWidget(item)
        if index == 0:
            item.setChecked(True)
        return item

    @property
    def current_index(self) -> int:
        """Return the selected item index, or -1 while the sidebar is empty."""
        return self._buttons.checkedId()

    def set_current_index(self, index: int) -> None:
        """Select an item programmatically using its insertion index."""
        button = self._buttons.button(index)
        if button is None:
            raise IndexError(f"No sidebar item at index {index}")
        button.setChecked(True)

    def _on_item_toggled(self, index: int, checked: bool) -> None:
        if checked:
            self.current_index_changed.emit(index)

    def _update_theme(self) -> None:
        qt_theme = active_qt_theme()
        if qt_theme is not None:
            theme = qt_theme.theme
            margin = theme.spacing.lg
            self.setFixedWidth(theme.ui.sidebar_width)
            self._layout.setContentsMargins(margin, margin, margin, margin)
            self._layout.setSpacing(theme.spacing.lg)
            self._items.setSpacing(theme.spacing.xs)

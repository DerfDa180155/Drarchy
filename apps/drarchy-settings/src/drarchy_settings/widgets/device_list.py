"""Selectable device and network lists with stable selection when refreshed."""

from dataclasses import dataclass
from html import escape

from drarchy_ui import DrarchyApplication, get_icon
from PySide6.QtCore import QSignalBlocker, QSize, Qt
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QSizePolicy


@dataclass(frozen=True)
class DeviceListEntry:
    key: str | tuple
    title: str
    detail: str
    icon: str


class DeviceList(QListWidget):
    def __init__(self, app: DrarchyApplication, accessible_name: str) -> None:
        super().__init__()
        self._entries: tuple[DeviceListEntry, ...] = ()
        self.setAccessibleName(accessible_name)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setUniformItemSizes(True)
        self.hide()
        app.theme_changed.connect(self._apply_theme)
        self._apply_theme(app.theme)

    def selected_key(self) -> str | tuple | None:
        item = self.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def set_entries(self, entries: tuple[DeviceListEntry, ...]) -> None:
        if entries == self._entries:
            return
        previous = self.selected_key()
        scroll = self.verticalScrollBar().value()
        self._entries = entries
        with QSignalBlocker(self):
            self.clear()
            for entry in entries:
                item = QListWidgetItem(get_icon(entry.icon), f"{entry.title}\n{entry.detail}")
                item.setData(Qt.ItemDataRole.UserRole, entry.key)
                item.setToolTip(f"<p>{escape(entry.title)}<br>{escape(entry.detail)}</p>")
                self.addItem(item)
            if entries:
                self.setCurrentRow(
                    next((i for i, entry in enumerate(entries) if entry.key == previous), 0)
                )
            self.verticalScrollBar().setValue(scroll)
        self.setVisible(bool(entries))

    def _apply_theme(self, theme) -> None:
        side = theme.ui.icon_size
        self.setIconSize(QSize(side, side))
        self.setFixedHeight(theme.ui.button_height * 4)
        for index, entry in enumerate(self._entries):
            self.item(index).setIcon(get_icon(entry.icon))

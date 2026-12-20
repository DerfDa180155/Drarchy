from dataclasses import dataclass

from drarchy_core import Theme
from drarchy_ui import (
    DrarchyApplication,
    DrarchyCard,
    DrarchyComboBox,
    DrarchyLabel,
    DrarchySettingsRow,
)
from PySide6.QtCore import QPoint, QSignalBlocker, Qt, QTimer
from PySide6.QtWidgets import QAbstractButton, QApplication, QHBoxLayout, QWidget

from ..widgets.module_order import ModuleDragHandle, ModuleDropIndicator
from ..widgets.waybar import WaybarPreview
from .base import SettingsPage, options


@dataclass(frozen=True)
class Module:
    key: str
    title: str
    description: str
    icon: str
    enabled: bool = True


# Initial arrangement from config/waybar/layout.jsonc, with additional available modules.
DEFAULT_GROUPS = (
    (
        "Left",
        (
            Module("custom/launcher", "Launcher", "Open the application launcher.", "layout-grid"),
            Module("hyprland/workspaces", "Workspaces", "Switch between workspaces.", "columns-2"),
            Module(
                "hyprland/window", "Active window", "Show the focused window title.", "app-window"
            ),
            Module("custom/lock", "Lock screen", "Show a screen lock shortcut.", "lock", False),
        ),
    ),
    ("Center", (Module("clock", "Clock", "Show the time and date.", "clock"),)),
    (
        "Right",
        (
            Module("cpu", "CPU usage", "Show current processor usage.", "cpu"),
            Module("memory", "Memory usage", "Show how much memory is in use.", "memory-stick"),
            Module("network", "Network", "Show connection status.", "network"),
            Module("pulseaudio", "Volume", "Show the output volume and mute state.", "volume-2"),
            Module("tray", "System tray", "Show status icons from running applications.", "inbox"),
            Module("custom/power", "Power menu", "Show the session power menu shortcut.", "power"),
            Module("battery", "Battery", "Show the battery charge level.", "battery", False),
            Module(
                "bluetooth", "Bluetooth", "Show Bluetooth connection status.", "bluetooth", False
            ),
            Module("backlight", "Brightness", "Show the display brightness level.", "sun", False),
            Module(
                "temperature", "Temperature", "Show a system temperature.", "thermometer", False
            ),
            Module("disk", "Disk usage", "Show how much storage is in use.", "hard-drive", False),
            Module(
                "idle_inhibitor",
                "Idle inhibitor",
                "Show whether the display is being kept awake.",
                "alarm-clock-off",
                False,
            ),
        ),
    ),
)


class ModuleControls(QWidget):
    """Controls for one module's placement and visibility."""

    def __init__(
        self, app: DrarchyApplication, module: Module, placement: str, checkbox: QAbstractButton
    ) -> None:
        super().__init__()
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self.placement = DrarchyComboBox()
        self.placement.setObjectName(f"status_bar.placement.{module.key}")
        self.placement.setAccessibleName(f"Position of {module.title}")
        self.placement.addItems([group for group, _ in DEFAULT_GROUPS])
        self.placement.setCurrentText(placement)
        checkbox.setToolTip(f"Show {module.title} in the status bar")
        self._layout.addWidget(self.placement)
        self._layout.addWidget(checkbox)
        self.setFocusProxy(checkbox)
        app.theme_changed.connect(self._update_metrics)
        self._update_metrics(app.theme)

    def _update_metrics(self, theme: Theme) -> None:
        self._layout.setSpacing(theme.spacing.md)


class StatusBarPage(SettingsPage):
    title = "Status Bar"
    description = "Arrange Waybar modules and choose which ones are visible."
    icon = "panel-top"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        self._order = {
            group: [module.key for module in modules] for group, modules in DEFAULT_GROUPS
        }
        self.state.set_value("status_bar.layout", self._order)
        self._modules = {module.key: module for _, modules in DEFAULT_GROUPS for module in modules}
        self._cards: dict[str, DrarchyCard] = {}
        self._rows: dict[str, DrarchySettingsRow] = {}
        self._controls: dict[str, ModuleControls] = {}
        self._empty: dict[str, DrarchyLabel] = {}
        preview = self.group("Waybar preview")
        self._preview = WaybarPreview(app)
        preview.content_layout.addWidget(self._preview)
        self._position = self.row(
            preview,
            "Position",
            "Place the bar on the edge of the screen.",
            self.combo("status_bar.position", options("Top", "Bottom")),
            icon="arrow-down-up",
        )
        self._position.currentIndexChanged.connect(self._update_preview)
        self._drop_indicator = ModuleDropIndicator(app, self, self._cards)
        for group, modules in DEFAULT_GROUPS:
            card = self._cards[group] = self.group(f"{group} modules")
            for module in modules:
                self._add_module(card, group, module)
            self._empty[group] = DrarchyLabel("No modules", variant="muted")
            card.content_layout.addWidget(self._empty[group])
        self._update_layout()

    def _add_module(self, card: DrarchyCard, group: str, module: Module) -> None:
        key = module.key
        checkbox = self.toggle(f"status_bar.modules.{key}", default=module.enabled, checkbox=True)
        controls = ModuleControls(self.app, module, group, checkbox)
        self.row(card, module.title, module.description, controls, icon=module.icon)
        row = self._rows[key] = self.entries[-1].row
        handle = ModuleDragHandle(module.title)
        handle.setObjectName(f"status_bar.reorder.{key}")
        row.layout().insertWidget(0, handle, alignment=Qt.AlignmentFlag.AlignVCenter)
        handle.drag_moved.connect(self._drop_indicator.track)
        handle.drag_cancelled.connect(self._drop_indicator.clear)
        handle.drag_finished.connect(lambda position: self._drop_module(key, position))
        handle.step_requested.connect(lambda step: self._reorder(key, step))
        self._controls[key] = controls
        checkbox.toggled.connect(self._update_preview)
        controls.placement.currentTextChanged.connect(
            lambda group: self._move_module(key, group, len(self._order[group]))
        )

    def _group_for(self, key: str) -> str:
        return next(group for group, keys in self._order.items() if key in keys)

    def _drop_module(self, key: str, position: QPoint) -> None:
        target = self._drop_indicator.finish(position)
        if target is not None:
            self._move_module(key, *target)

    def _reorder(self, key: str, step: int) -> None:
        group = self._group_for(key)
        order = self._order[group]
        current = order.index(key)
        target = current + step
        if not 0 <= target < len(order):
            return
        self._move_module(key, group, target + 1 if step > 0 else target)

    def _move_module(self, key: str, destination: str, insertion: int) -> None:
        source = self._group_for(key)
        current_order = self._order[source]
        current = current_order.index(key)
        if source == destination:
            if insertion > current:
                insertion -= 1
            if insertion == current:
                return

        row = self._rows[key]
        focus = QApplication.focusWidget()
        restore_focus = focus is not None and row.isAncestorOf(focus)
        current_order.pop(current)
        self._order[destination].insert(insertion, key)
        self._cards[source].content_layout.removeWidget(row)
        self._cards[destination].content_layout.insertWidget(insertion, row)
        row.show()
        placement = self._controls[key].placement
        with QSignalBlocker(placement):
            placement.setCurrentText(destination)
        self._update_layout()
        if restore_focus:
            focus.setFocus()
        QTimer.singleShot(0, self, lambda: self.ensureWidgetVisible(row))

    def _update_layout(self) -> None:
        for group, keys in self._order.items():
            self._empty[group].setVisible(not keys)
        self._update_preview()

    def _update_preview(self) -> None:
        groups = tuple(
            [
                self._modules[key].title
                for key in keys
                if self.state.value(f"status_bar.modules.{key}")
            ]
            for keys in self._order.values()
        )
        self._preview.set_modules(self._position.currentData(), groups)

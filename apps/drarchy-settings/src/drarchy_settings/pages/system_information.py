from drarchy_ui import DrarchyLabel
from PySide6.QtCore import Qt

from ..system_information import collect_system_information
from .base import SettingsPage

SECTIONS = (
    (
        "System",
        (
            ("hostname", "Hostname", "server"),
            ("os", "Operating system", "computer"),
            ("kernel", "Kernel version", "file-code"),
            ("architecture", "Architecture", "layers"),
        ),
    ),
    (
        "Hardware",
        (
            ("device", "Device model", "pc-case"),
            ("cpu", "CPU", "cpu"),
            ("gpus", "GPU", "microchip"),
        ),
    ),
    (
        "Memory & storage",
        (
            ("memory", "Memory (RAM)", "memory-stick"),
            ("disk", "Storage capacity", "hard-drive"),
        ),
    ),
    (
        "Desktop",
        (
            ("desktop", "Desktop environment", "layout-dashboard"),
            ("displays", "Displays", "monitor"),
        ),
    ),
)


class SystemInformationPage(SettingsPage):
    title = "System Information"
    description = "View details about this computer, hardware, and desktop session."
    icon = "info"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        self._values: dict[str, DrarchyLabel] = {}
        for section, fields in SECTIONS:
            card = self.group(section)
            for key, title, icon in fields:
                label = self._values[key] = self.row(
                    card, title, "", self._value_label(), icon=icon
                )
                layout = self.entries[-1].row.layout()
                # Size the title to its text and let the value use the remaining width.
                layout.setStretch(1, 0)
                layout.setStretchFactor(label, 1)

    @staticmethod
    def _value_label() -> DrarchyLabel:
        label = DrarchyLabel("Unavailable")
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return label

    def showEvent(self, event) -> None:
        super().showEvent(event)
        values = collect_system_information()
        values["displays"] = self._displays()
        for key, label in self._values.items():
            label.setText(values.get(key) or "Unavailable")

    def _displays(self) -> str:
        if self.app.platformName() in {"offscreen", "minimal"}:
            return ""
        displays = []
        for screen in self.app.screens():
            scale = screen.devicePixelRatio()
            size = screen.size() * scale
            rate = screen.refreshRate()
            details = [screen.name() or "Display", f"{size.width()} x {size.height()}"]
            if rate > 0:
                details.append(f"{rate:.2f}".rstrip("0").rstrip(".") + " Hz")
            details.append(f"{scale:.0%} scale")
            displays.append(" · ".join(details))
        return "\n".join(displays)

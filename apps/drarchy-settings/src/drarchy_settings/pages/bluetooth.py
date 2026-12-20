from .base import SettingsPage


class BluetoothPage(SettingsPage):
    title = "Bluetooth"
    description = "Manage Bluetooth and nearby accessories."
    icon = "bluetooth"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        adapter = self.group("Bluetooth adapter")
        self.pending(
            adapter, "Bluetooth", "Allow nearby accessories to connect.", icon="toggle-right"
        )

        connected = self.group("Connected devices")
        self.pending(
            connected,
            "Device list",
            "View connected Bluetooth accessories.",
            icon="bluetooth-connected",
        )

        available = self.group("Available devices")
        self.pending(
            available,
            "Scan for devices",
            "Discover nearby Bluetooth accessories.",
            icon="bluetooth-searching",
        )

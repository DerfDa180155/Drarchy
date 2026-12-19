from .base import SettingsPage


class BluetoothPage(SettingsPage):
    title = "Bluetooth"
    description = "Manage Bluetooth and nearby accessories."
    icon = "refresh-cw"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        adapter = self.group("Bluetooth adapter")
        self.pending(adapter, "Bluetooth", "Allow nearby accessories to connect.")

        connected = self.group("Connected devices")
        self.pending(connected, "Device list", "View connected Bluetooth accessories.")

        available = self.group("Available devices")
        self.pending(available, "Scan for devices", "Discover nearby Bluetooth accessories.")

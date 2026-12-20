from .base import SettingsPage


class NetworkPage(SettingsPage):
    title = "Network"
    description = "Manage Wi-Fi, Ethernet, and connection information."
    icon = "network"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        connections = self.group("Connections")
        self.pending(connections, "Wi-Fi", "Enable the wireless adapter.", icon="wifi")
        self.pending(connections, "Ethernet", "Enable the wired adapter.", icon="ethernet-port")

        networks = self.group("Available networks")
        self.pending(
            networks, "Wi-Fi networks", "Find nearby wireless networks.", icon="radio-tower"
        )

        information = self.group("Connection information")
        self.pending(information, "Wi-Fi network", "Active wireless connection.", icon="wifi-high")
        self.pending(information, "IPv4 address", "Address on the active network.", icon="globe")
        self.pending(information, "Wired link", "Ethernet adapter status.", icon="cable")

from .base import SettingsPage


class NetworkPage(SettingsPage):
    title = "Network"
    description = "Manage Wi-Fi, Ethernet, and connection information."
    icon = "search"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        connections = self.group("Connections")
        self.pending(connections, "Wi-Fi", "Enable the wireless adapter.")
        self.pending(connections, "Ethernet", "Enable the wired adapter.")

        networks = self.group("Available networks")
        self.pending(networks, "Wi-Fi networks", "Find nearby wireless networks.")

        information = self.group("Connection information")
        self.pending(information, "Wi-Fi network", "Active wireless connection.")
        self.pending(information, "IPv4 address", "Address on the active network.")
        self.pending(information, "Wired link", "Ethernet adapter status.")

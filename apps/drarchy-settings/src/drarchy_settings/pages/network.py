from drarchy_ui import DrarchyButton, DrarchyLabel, DrarchySwitch
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QLineEdit

from ..network import (
    ETHERNET,
    WIFI,
    NetworkManager,
    NetworkSnapshot,
    WiFiNetwork,
    WiFiPasswordRequired,
)
from ..system_bus import DeviceError
from ..widgets.device_list import DeviceList, DeviceListEntry
from .base import setting_combo
from .live import LiveSettingsPage, update_adapters


class NetworkPage(LiveSettingsPage):
    title = "Network"
    description = "Manage Wi-Fi, Ethernet, and connection information."
    icon = "network"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        self._manager = NetworkManager(self.bus)
        self._snapshot: NetworkSnapshot | None = None
        self._wifi_devices = ()
        self._ethernet_devices = ()
        self._networks = {}

        wifi = self.group("Wi-Fi")
        self._wifi = self.row(
            wifi, "Wi-Fi", "Enable wireless networking.", DrarchySwitch(), icon="wifi"
        )
        self._wifi.toggled.connect(self._set_wifi)
        self._scan = self.row(
            wifi,
            "Wi-Fi networks",
            "Find nearby wireless networks.",
            DrarchyButton("Scan", icon="refresh-cw"),
            icon="radio-tower",
        )
        self._scan.clicked.connect(self._scan_wifi)
        self._wifi_message = DrarchyLabel(variant="muted")
        self._wifi_message.setWordWrap(True)
        wifi.content_layout.addWidget(self._wifi_message)
        self._wifi_list = DeviceList(app, "Available Wi-Fi networks")
        self._wifi_list.currentItemChanged.connect(self.update_controls)
        self._wifi_list.itemActivated.connect(self._connect_wifi)
        wifi.content_layout.addWidget(self._wifi_list)
        self._wifi_action = DrarchyButton("Connect", icon="link")
        self._wifi_action.clicked.connect(self._connect_wifi)
        self._forget = DrarchyButton("Forget…", variant="outline", icon="trash-2")
        self._forget.setAccessibleName("Forget selected Wi-Fi network")
        self._forget.clicked.connect(self._forget_wifi)
        actions = QHBoxLayout()
        actions.addWidget(self._wifi_action)
        actions.addWidget(self._forget)
        actions.addStretch()
        wifi.content_layout.addLayout(actions)

        ethernet = self.group("Ethernet")
        self._ethernet = self.row(
            ethernet,
            "Ethernet adapter",
            "Choose a wired interface.",
            setting_combo("network.ethernet"),
            icon="ethernet-port",
        )
        self._ethernet.currentIndexChanged.connect(self.update_controls)
        self._wired_action = self.row(
            ethernet,
            "Wired connection",
            "Connect or disconnect the selected adapter.",
            DrarchyButton("Connect", icon="plug"),
            icon="cable",
        )
        self._wired_action.clicked.connect(self._connect_wired)

        information = self.group("Connection information")
        self._active_wifi = self._information(information, "Wi-Fi network", "wifi-high")
        self._ipv4 = self._information(information, "IPv4 address", "globe")
        self._ipv6 = self._information(information, "IPv6 address", "network")
        self._wired = self._information(information, "Wired link", "link")
        self.render(None)
        self.update_controls()

    def _information(self, card, title: str, icon: str) -> DrarchyLabel:
        value = DrarchyLabel("Unavailable", variant="muted")
        value.setTextFormat(Qt.TextFormat.PlainText)
        value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        value.setWordWrap(True)
        value.setMaximumWidth(self.app.theme.ui.sidebar_width)
        return self.row(card, title, "", value, icon=icon)

    def read(self):
        return self._manager.snapshot()

    def render(self, snapshot: NetworkSnapshot | None) -> None:
        self._snapshot = snapshot
        devices = snapshot.devices if snapshot else ()
        networks = snapshot.networks if snapshot else ()
        self._wifi_devices = tuple(item for item in devices if item.kind == WIFI and item.managed)
        self._ethernet_devices = tuple(item for item in devices if item.kind == ETHERNET)
        self._networks = {network.key: network for network in networks}
        with QSignalBlocker(self._wifi):
            self._wifi.setChecked(bool(snapshot and snapshot.wifi_enabled))
        update_adapters(
            self._ethernet, tuple((item.name, item.path) for item in self._ethernet_devices)
        )
        self._wifi_list.set_entries(tuple(self._entry(network) for network in networks))
        self._wifi_message.setText(self._empty_message())
        self._wifi_message.setVisible(not networks)
        self._active_wifi.setText(
            "\n".join(f"{item.device.name}: {item.name}" for item in networks if item.active)
            or ("Disconnected" if snapshot else "Unavailable")
        )
        for ipv6, label in ((False, self._ipv4), (True, self._ipv6)):
            label.setText(
                "\n".join(
                    f"{device.name}: {address}"
                    for device in devices
                    for address in device.addresses
                    if (":" in address) == ipv6
                )
                or ("No addresses" if snapshot else "Unavailable")
            )
        self._wired.setText(
            "\n".join(f"{item.name}: {item.status}" for item in self._ethernet_devices)
            or ("No adapter" if snapshot else "Unavailable")
        )

    def _entry(self, network: WiFiNetwork) -> DeviceListEntry:
        strength = network.strength
        icon = (
            "wifi"
            if strength >= 75
            else "wifi-high"
            if strength >= 50
            else "wifi-low"
            if strength
            else "wifi-zero"
        )
        detail = f"{network.security_label} · {strength}%"
        if len(self._wifi_devices) > 1:
            detail += f" · {network.device.name}"
        if network.active:
            detail += " · Connected"
        return DeviceListEntry(network.key, network.name, detail, icon)

    def _empty_message(self) -> str:
        if self._snapshot is None:
            return "Wi-Fi status is unavailable."
        if not self._wifi_devices:
            return "No managed Wi-Fi adapter was found."
        if not self._snapshot.wifi_hardware_enabled:
            return "Wi-Fi is blocked by a hardware switch or airplane mode."
        if not self._snapshot.wifi_enabled:
            return "Turn on Wi-Fi to find nearby networks."
        return "No networks found. Scan to refresh the list."

    def _wired_device(self):
        selection = self._ethernet.currentData()
        return next((device for device in self._ethernet_devices if device.path == selection), None)

    def update_controls(self) -> None:
        wifi_ready = bool(
            self._snapshot and self._snapshot.wifi_hardware_enabled and self._wifi_devices
        )
        self._wifi.setEnabled(wifi_ready and not self.busy)
        self._scan.setEnabled(wifi_ready and self._wifi.isChecked() and not self.busy)
        network = self._networks.get(self._wifi_list.selected_key())
        self._wifi_action.setText("Disconnect" if network and network.active else "Connect")
        self._wifi_action.setEnabled(network is not None and not self.busy)
        self._forget.setEnabled(network is not None and not self.busy)
        device = self._wired_device()
        self._ethernet.setEnabled(bool(self._ethernet_devices) and not self.busy)
        action = "Disconnect" if device and device.connected else "Connect"
        self._wired_action.setText(action)
        self._wired_action.setAccessibleName(f"{action} selected Ethernet adapter")
        self._wired_action.setEnabled(
            bool(device and device.managed and (device.carrier or device.connected))
            and not self.busy
        )

    def _set_wifi(self, enabled: bool) -> None:
        self.change(self._manager.power(enabled), "Changing Wi-Fi state…")

    def _scan_wifi(self) -> None:
        self.change(self._manager.scan(self._wifi_devices), "Scanning for Wi-Fi networks…")

    def _connect_wifi(self) -> None:
        network = self._networks.get(self._wifi_list.selected_key())
        if network is None or self.busy:
            return
        if network.active:
            self.change(self._manager.disconnect(network.device), "Disconnecting Wi-Fi…")
        else:
            self.change(
                self._manager.connect_wifi(network),
                "Connecting to Wi-Fi…",
                recover=lambda error: self._ask_password(network, error),
            )

    def _ask_password(self, network: WiFiNetwork, error: DeviceError) -> bool:
        if not isinstance(error, WiFiPasswordRequired):
            return False
        dialog = QInputDialog(self.window())
        dialog.setWindowTitle("Wi-Fi password")
        dialog.setLabelText("Enter the password for the selected Wi-Fi network.")
        dialog.setTextEchoMode(QLineEdit.EchoMode.Password)

        def finish(accepted: int) -> None:
            if accepted:
                self.change(
                    self._manager.connect_wifi(network, dialog.textValue()), "Connecting to Wi-Fi…"
                )
            else:
                self.show_status("")
                self.update_controls()
            dialog.deleteLater()

        dialog.finished.connect(finish)
        dialog.open()
        return True

    def _forget_wifi(self) -> None:
        network = self._networks.get(self._wifi_list.selected_key())
        if network is None:
            return
        self.confirm(
            "Forget Wi-Fi network",
            f"Remove the saved profile for {network.name}?",
            lambda: self.change(
                self._manager.forget_wifi(network), "Removing the saved Wi-Fi profile…"
            ),
        )

    def _connect_wired(self) -> None:
        device = self._wired_device()
        if device is None:
            return
        if device.connected:
            self.change(self._manager.disconnect(device), "Disconnecting Ethernet…")
        else:
            self.change(self._manager.connect_wired(device), "Connecting Ethernet…")

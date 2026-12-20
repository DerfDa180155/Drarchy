from concurrent.futures import InvalidStateError
from contextlib import suppress

from drarchy_ui import DrarchyButton, DrarchyLabel, DrarchySwitch
from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QLabel, QMessageBox, QWidget

from ..bluetooth import BluetoothDevice, BluetoothManager, BluetoothSnapshot, PairingRequest
from ..widgets.device_list import DeviceList, DeviceListEntry
from .base import setting_combo
from .live import LiveSettingsPage, update_adapters

DEVICE_ICONS = {
    "audio-headset": "headphones",
    "audio-headphones": "headphones",
    "audio-speakers": "speaker",
    "input-gaming": "gamepad-2",
    "input-keyboard": "keyboard",
    "input-mouse": "mouse",
    "input-tablet": "tablet",
    "phone": "smartphone",
    "computer": "laptop",
    "printer": "printer",
}


class BluetoothPage(LiveSettingsPage):
    title = "Bluetooth"
    description = "Manage Bluetooth and nearby accessories."
    icon = "bluetooth"
    _pairing_event = Signal(object)

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        self._manager = BluetoothManager(self.bus)
        self._snapshot: BluetoothSnapshot | None = None
        self._devices: dict[str, BluetoothDevice] = {}
        self._prompt: QInputDialog | QMessageBox | None = None
        self._scan_timer = QTimer(self, singleShot=True)
        self._scan_timer.timeout.connect(self._stop_scan)
        self._pairing_event.connect(self._show_pairing_request, Qt.ConnectionType.QueuedConnection)

        adapter = self.group("Bluetooth adapter")
        self._adapter = self.row(
            adapter,
            "Adapter",
            "Choose the Bluetooth controller.",
            setting_combo("bluetooth.adapter"),
            icon="usb",
        )
        self._adapter.currentIndexChanged.connect(self._render_devices)
        self._power = self.row(
            adapter, "Bluetooth", "Turn Bluetooth on or off.", DrarchySwitch(), icon="toggle-right"
        )
        self._power.toggled.connect(self._set_power)

        paired = self.group("Paired and connected devices")
        self._paired_message = DrarchyLabel("No paired devices", variant="muted")
        paired.content_layout.addWidget(self._paired_message)
        self._paired = DeviceList(app, "Paired and connected Bluetooth devices")
        self._paired.currentItemChanged.connect(self.update_controls)
        self._paired.itemActivated.connect(self._connect_device)
        paired.content_layout.addWidget(self._paired)
        self._device_action = DrarchyButton("Connect", icon="link")
        self._device_action.clicked.connect(self._connect_device)
        self._forget = DrarchyButton("Forget…", variant="outline", icon="trash-2")
        self._forget.setAccessibleName("Forget selected Bluetooth device")
        self._forget.clicked.connect(self._forget_device)
        controls = QWidget()
        actions = QHBoxLayout(controls)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.addWidget(self._device_action)
        actions.addWidget(self._forget)
        controls.setFocusProxy(self._device_action)
        self.row(paired, "Device list", "Manage the selected accessory.", controls, icon="list")

        nearby = self.group("Nearby devices")
        self._scan = self.row(
            nearby,
            "Scan for devices",
            "Discover nearby Bluetooth accessories.",
            DrarchyButton("Scan", icon="refresh-cw"),
            icon="bluetooth-searching",
        )
        self._scan.clicked.connect(self._scan_devices)
        self._nearby_message = DrarchyLabel(variant="muted")
        self._nearby_message.setWordWrap(True)
        nearby.content_layout.addWidget(self._nearby_message)
        self._nearby = DeviceList(app, "Nearby Bluetooth devices")
        self._nearby.currentItemChanged.connect(self.update_controls)
        self._nearby.itemActivated.connect(self._pair_device)
        nearby.content_layout.addWidget(self._nearby)
        self._pair = self.row(
            nearby,
            "Pair a device",
            "Pair and connect the selected accessory.",
            DrarchyButton("Pair", icon="link"),
            icon="bluetooth-connected",
        )
        self._pair.clicked.connect(self._pair_device)
        self.render(None)

    def read(self):
        return self._manager.snapshot()

    def render(self, snapshot: BluetoothSnapshot | None) -> None:
        self._snapshot = snapshot
        adapters = snapshot.adapters if snapshot else ()
        update_adapters(
            self._adapter,
            tuple(
                (f"{adapter.name} ({adapter.path.rsplit('/', 1)[-1]})", adapter.path)
                for adapter in adapters
            ),
        )
        self._render_devices()

    def _selected_adapter(self):
        if self._snapshot:
            path = self._adapter.currentData()
            return next(
                (adapter for adapter in self._snapshot.adapters if adapter.path == path), None
            )
        return None

    def _render_devices(self) -> None:
        adapter = self._selected_adapter()
        devices = (
            tuple(device for device in self._snapshot.devices if device.adapter == adapter.path)
            if self._snapshot and adapter
            else ()
        )
        self._devices = {device.path: device for device in devices}
        paired = tuple(
            self._entry(device) for device in devices if device.paired or device.connected
        )
        nearby = tuple(
            self._entry(device) for device in devices if not device.paired and not device.connected
        )
        self._paired.set_entries(paired)
        self._nearby.set_entries(nearby if adapter and adapter.powered else ())
        self._paired_message.setVisible(not paired)
        self._nearby_message.setVisible(not nearby or not adapter or not adapter.powered)
        if adapter is None:
            message = (
                "No Bluetooth adapter found."
                if self._snapshot
                else "Bluetooth status is unavailable."
            )
        elif not adapter.powered:
            message = "Turn on Bluetooth to discover nearby devices."
        elif adapter.discovering:
            message = "Looking for nearby devices…"
        else:
            message = "Put your accessory in pairing mode, then scan."
        self._nearby_message.setText(message)
        with QSignalBlocker(self._power):
            self._power.setChecked(bool(adapter and adapter.powered))
        if not (self._snapshot and self._snapshot.discovery):
            self._scan_timer.stop()
        self.update_controls()

    @staticmethod
    def _entry(device: BluetoothDevice) -> DeviceListEntry:
        state = "Connected" if device.connected else "Paired" if device.paired else "Available"
        icon = DEVICE_ICONS.get(
            device.icon, "bluetooth-connected" if device.connected else "bluetooth"
        )
        return DeviceListEntry(device.path, device.name, f"{device.address} · {state}", icon)

    def update_controls(self) -> None:
        adapter = self._selected_adapter()
        scanning = bool(self._snapshot and self._snapshot.discovery)
        enabled = bool(adapter and adapter.powered and not self.busy)
        paired = self._devices.get(self._paired.selected_key())
        self._adapter.setEnabled(adapter is not None and not scanning and not self.busy)
        self._power.setEnabled(adapter is not None and not self.busy)
        self._scan.setEnabled(enabled)
        self._scan.setText("Stop scan" if scanning else "Scan")
        self._pair.setEnabled(enabled and self._nearby.selected_key() in self._devices)
        self._forget.setEnabled(enabled and paired is not None)
        self._device_action.setEnabled(enabled and paired is not None)
        action = "Disconnect" if paired and paired.connected else "Connect"
        self._device_action.setText(action)
        self._device_action.setAccessibleName(f"{action} selected Bluetooth device")

    def _set_power(self, enabled: bool) -> None:
        if (adapter := self._selected_adapter()) is not None:
            self.change(self._manager.power(adapter, enabled), "Changing Bluetooth state…")

    def _scan_devices(self) -> None:
        if self._snapshot and self._snapshot.discovery:
            self._stop_scan()
        elif (adapter := self._selected_adapter()) is not None:
            self._scan_timer.start(30000)
            self.change(self._manager.start_discovery(adapter), "Starting Bluetooth scan…")

    def _stop_scan(self) -> None:
        if self.busy:
            self._scan_timer.start(1000)
        else:
            self._scan_timer.stop()
            self.change(self._manager.stop_discovery(), "Stopping Bluetooth scan…")

    def _connect_device(self) -> None:
        if (device := self._devices.get(self._paired.selected_key())) is not None:
            if device.connected:
                self.change(
                    self._manager.disconnect_device(device), "Disconnecting Bluetooth device…"
                )
            else:
                self.change(self._manager.connect_device(device), "Connecting Bluetooth device…")

    def _forget_device(self) -> None:
        if (device := self._devices.get(self._paired.selected_key())) is None:
            return
        self.confirm(
            "Forget Bluetooth device",
            f"Remove the pairing for {device.name}?",
            lambda: self.change(self._manager.forget(device), "Removing Bluetooth device…"),
        )

    def _pair_device(self) -> None:
        if self._pair.isEnabled() and (device := self._devices.get(self._nearby.selected_key())):
            self.change(
                self._manager.pair(device, self._notify_pairing), "Pairing Bluetooth device…"
            )

    def _notify_pairing(self, request: PairingRequest | None) -> None:
        with suppress(RuntimeError):
            self._pairing_event.emit(request)

    def _show_pairing_request(self, request: PairingRequest | None) -> None:
        if self._prompt is not None:
            self._prompt.reject()
        if request is None:
            self.show_status("Pairing Bluetooth device…")
            return
        if request.response is None:
            self.show_status(request.message)
            return
        if request.mode == "confirm":
            dialog = QMessageBox(self.window())
            dialog.setTextFormat(Qt.TextFormat.PlainText)
            dialog.setText(request.message)
            dialog.setStandardButtons(
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
            )
            dialog.setDefaultButton(QMessageBox.StandardButton.Cancel)
            dialog.finished.connect(
                lambda result: self._finish_prompt(
                    dialog, request, "" if result == QMessageBox.StandardButton.Yes else None
                )
            )
        else:
            dialog = QInputDialog(self.window())
            dialog.setLabelText(request.message)
            if (label := dialog.findChild(QLabel)) is not None:
                label.setTextFormat(Qt.TextFormat.PlainText)
            if request.mode == "passkey":
                dialog.setIntRange(0, 999999)
                dialog.setInputMode(QInputDialog.InputMode.IntInput)
            dialog.finished.connect(
                lambda result: self._finish_prompt(
                    dialog,
                    request,
                    (str(dialog.intValue()) if request.mode == "passkey" else dialog.textValue())
                    if result
                    else None,
                )
            )
        dialog.setWindowTitle("Bluetooth pairing")
        self._prompt = dialog
        dialog.open()

    def _finish_prompt(self, dialog, request: PairingRequest, value: str | None) -> None:
        if value is None:
            request.response.cancel()
        else:
            with suppress(InvalidStateError):
                request.response.set_result(value)
        self._prompt = None
        dialog.deleteLater()

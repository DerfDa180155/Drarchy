import asyncio
import shutil
import subprocess
from contextlib import suppress
from select import select
from tempfile import TemporaryDirectory

import pytest
from dbus_next import BusType, Message, MessageType, Variant
from dbus_next.aio import MessageBus
from PySide6.QtWidgets import QInputDialog, QMessageBox

from drarchy_settings import bluetooth as bt
from drarchy_settings import network as nm
from drarchy_settings.system_bus import PROPERTIES, SystemBus

WLAN = f"{nm.ROOT}/Devices/1"
ETHERNET = f"{nm.ROOT}/Devices/2"
FIRST_AP = f"{nm.ROOT}/AccessPoint/1"
OTHER_AP = f"{nm.ROOT}/AccessPoint/2"
ACTIVE = f"{nm.ROOT}/ActiveConnection/1"
PROFILE = f"{nm.ROOT}/Settings/1"
IP4 = f"{nm.ROOT}/IP4Config/1"
ADAPTER = "/org/bluez/hci0"
ACCESSORY = f"{ADAPTER}/dev_00_11_22_33_44_55"


def properties(**values):
    return {key: Variant(signature, value) for key, (signature, value) in values.items()}


class NetworkService:
    name = nm.NM

    def __init__(self):
        self.saved = False
        self.deleted = False
        self.fail_activation = False
        self.calls = []
        self.settings = {}
        self.values = {
            (nm.ROOT, nm.NM): properties(
                Devices=("ao", [WLAN, ETHERNET]),
                WirelessEnabled=("b", True),
                WirelessHardwareEnabled=("b", True),
            ),
            (WLAN, nm.DEVICE): properties(
                DeviceType=("u", nm.WIFI),
                Interface=("s", "wlan0"),
                State=("u", 30),
                Managed=("b", True),
                AvailableConnections=("ao", []),
            ),
            (ETHERNET, nm.DEVICE): properties(
                DeviceType=("u", nm.ETHERNET),
                Interface=("s", "eth0"),
                State=("u", 30),
                Managed=("b", True),
                AvailableConnections=("ao", [PROFILE]),
            ),
            (ETHERNET, nm.WIRED): properties(Carrier=("b", True)),
            (WLAN, nm.WIRELESS): properties(
                AccessPoints=("ao", [FIRST_AP, OTHER_AP]),
                ActiveAccessPoint=("o", "/"),
                LastScan=("x", 0),
            ),
            (ACTIVE, nm.ACTIVE): properties(Id=("s", "Connected profile"), State=("u", 2)),
            (IP4, f"{nm.NM}.IP4Config"): properties(
                AddressData=("aa{sv}", [properties(address=("s", "192.0.2.2"))]),
            ),
        }
        for path, strength in ((FIRST_AP, 33), (OTHER_AP, 85)):
            self.values[path, nm.AP] = properties(
                Ssid=("ay", b"WiFi:test\\name"),
                Mode=("u", 2),
                Strength=("y", strength),
                Flags=("u", 1),
                WpaFlags=("u", 0),
                RsnFlags=("u", 0x100),
            )

    def _activate(self, device, ap):
        if self.fail_activation:
            self.values[ACTIVE, nm.ACTIVE]["State"] = Variant("u", 4)
            self.values[device, nm.DEVICE]["StateReason"] = Variant("(uu)", [120, 7])
            return
        self.values[device, nm.DEVICE].update(
            properties(
                State=("u", 100),
                ActiveConnection=("o", ACTIVE),
                Ip4Config=("o", IP4),
            )
        )
        if device == WLAN:
            self.values[WLAN, nm.WIRELESS]["ActiveAccessPoint"] = Variant("o", ap)

    def handle(self, message):
        method, path, body = message.member, message.path, message.body
        self.calls.append(method)
        if message.interface == PROPERTIES and method == "GetAll":
            return Message.new_method_return(message, "a{sv}", [self.values[path, body[0]]])
        if message.interface == PROPERTIES and method == "Set":
            self.values[path, body[0]][body[1]] = body[2]
        elif method == "RequestScan":
            self.values[WLAN, nm.WIRELESS]["LastScan"] = Variant("x", 1)
        elif method == "AddAndActivateConnection2":
            self.settings, device, ap, options = body
            assert options["persist"].value == "volatile"
            assert self.settings["802-11-wireless"]["ssid"].value == b"WiFi:test\\name"
            assert self.settings["802-11-wireless-security"]["psk"].value == "test password"
            assert ap == OTHER_AP
            self._activate(device, ap)
            return Message.new_method_return(message, "ooa{sv}", [PROFILE, ACTIVE, {}])
        elif method == "Save":
            self.saved = True
            self.values[WLAN, nm.DEVICE]["AvailableConnections"] = Variant("ao", [PROFILE])
        elif method == "GetSettings":
            return Message.new_method_return(message, "a{sa{sv}}", [self.settings])
        elif method == "ActivateConnection":
            _, device, ap = body
            self._activate(device, ap)
            return Message.new_method_return(message, "o", [ACTIVE])
        elif method == "Disconnect":
            self.values[path, nm.DEVICE].update(
                properties(
                    State=("u", 30),
                    ActiveConnection=("o", "/"),
                    Ip4Config=("o", "/"),
                )
            )
            if path == WLAN:
                self.values[WLAN, nm.WIRELESS]["ActiveAccessPoint"] = Variant("o", "/")
        elif method == "Delete":
            self.deleted = True
            self.values[WLAN, nm.DEVICE]["AvailableConnections"] = Variant("ao", [])
        else:
            return False
        return Message.new_method_return(message)


class BluetoothService:
    name = bt.BLUEZ

    def __init__(self):
        self.adapter = properties(
            Alias=("s", "Bluetooth"), Powered=("b", False), Discovering=("b", False)
        )
        self.device = properties(
            Adapter=("o", ADAPTER),
            Alias=("s", "Test keyboard"),
            Address=("s", "00:11:22:33:44:55"),
            Icon=("s", "input-keyboard"),
            Paired=("b", False),
            Connected=("b", False),
            Trusted=("b", False),
        )
        self.visible = False
        self.agent = None
        self.pairing = None

    def handle(self, message):
        method, path, body = message.member, message.path, message.body
        if method == "GetManagedObjects":
            devices = {ADAPTER: {bt.ADAPTER: self.adapter}}
            if self.visible:
                devices[ACCESSORY] = {bt.DEVICE: self.device}
            return Message.new_method_return(message, "a{oa{sa{sv}}}", [devices])
        if method == "Set":
            (self.adapter if path == ADAPTER else self.device)[body[1]] = body[2]
        elif method == "StartDiscovery":
            self.adapter["Discovering"] = Variant("b", True)
            self.visible = True
        elif method == "StopDiscovery":
            self.adapter["Discovering"] = Variant("b", False)
        elif method == "RegisterAgent":
            self.agent = body[0]
        elif method == "UnregisterAgent":
            self.agent = None
        elif method == "Pair":
            self.pairing = asyncio.create_task(self._pair(message))
            return True
        elif method == "Connect":
            self.device["Connected"] = Variant("b", True)
        elif method == "Disconnect":
            self.device["Connected"] = Variant("b", False)
        elif method == "RemoveDevice":
            self.visible = False
        elif method != "CancelPairing":
            return False
        return Message.new_method_return(message)

    async def _pair(self, message):
        reply = await self.bus.call(
            Message(
                destination=message.sender,
                path=self.agent,
                interface=bt.AGENT,
                member="RequestConfirmation",
                signature="ou",
                body=[ACCESSORY, 1234],
            )
        )
        if reply.message_type == MessageType.ERROR:
            answer = Message.new_error(
                message, f"{bt.BLUEZ}.Error.AuthenticationCanceled", "Pairing cancelled."
            )
        else:
            self.device["Paired"] = Variant("b", True)
            answer = Message.new_method_return(message)
        await self.bus.send(answer)


@pytest.fixture
def private_bus(tmp_path, window, qapp, monkeypatch):
    executable = shutil.which("dbus-daemon")
    if not executable:
        pytest.skip("Requires dbus-daemon for an isolated integration test")
    with TemporaryDirectory(prefix="drarchy-dbus-") as socket_directory:
        config = tmp_path / "bus.conf"
        config.write_text(
            f"<busconfig><type>session</type><listen>unix:tmpdir={socket_directory}</listen>"
            '<auth>EXTERNAL</auth><policy context="default"><allow send_destination="*"/>'
            '<allow receive_sender="*"/><allow own="*"/></policy></busconfig>',
            encoding="utf-8",
        )
        with subprocess.Popen(
            [executable, f"--config-file={config}", "--nofork", "--print-address=1"],
            stdout=subprocess.PIPE,
            text=True,
        ) as daemon:
            yield from attach_bus(daemon, window, qapp, monkeypatch)


def attach_bus(daemon, window, qapp, monkeypatch):
    bus = SystemBus(qapp)
    services = []

    async def start(service):
        connection = await MessageBus(bus_type=BusType.SYSTEM).connect()
        await connection.request_name(service.name)
        service.bus = connection
        connection.add_message_handler(service.handle)
        services.append(connection)

    async def stop():
        for connection in services:
            connection.disconnect()
            await connection.wait_for_disconnect()

    try:
        assert select([daemon.stdout], [], [], 5)[0], "Private D-Bus did not start"
        monkeypatch.setenv("DBUS_SYSTEM_BUS_ADDRESS", daemon.stdout.readline().strip())
        for page in window.pages:
            if page.title in {"Network", "Bluetooth"}:
                page.bus = bus
                page._manager.bus = bus
        yield lambda service: bus.submit(start(service)).result(timeout=5)
    finally:
        if services:
            with suppress(TimeoutError):
                bus.submit(stop()).result(timeout=5)
        bus.close()
        bus.deleteLater()
        daemon.terminate()


def open_page(window, title):
    index = next(i for i, page in enumerate(window.pages) if page.title == title)
    window.sidebar.set_current_index(index)
    return window.pages[index]


def accept_password(window, qtbot):
    qtbot.waitUntil(lambda: window.findChild(QInputDialog) is not None)
    dialog = window.findChild(QInputDialog)
    dialog.setTextValue("test password")
    dialog.accept()


def answer_confirmation(window, qtbot, button):
    def confirmation():
        return next(
            (dialog for dialog in window.findChildren(QMessageBox) if dialog.isVisible()), None
        )

    qtbot.waitUntil(lambda: confirmation() is not None)
    dialog = confirmation()
    text = dialog.text()
    dialog.button(button).click()
    return text


def test_network_scans_connects_saves_and_reuses_profiles(window, qtbot, private_bus):
    service = NetworkService()
    private_bus(service)
    window.resize(720, 400)
    page = open_page(window, "Network")
    qtbot.waitUntil(page._scan.isEnabled)
    assert page._wifi_list.count() == 1
    assert "85%" in page._wifi_list.item(0).text()
    page._scan.click()
    qtbot.waitUntil(lambda: "RequestScan" in service.calls and page._wifi_action.isEnabled())
    page._wifi_action.click()
    accept_password(window, qtbot)
    qtbot.waitUntil(lambda: page._wifi_action.text() == "Disconnect")
    assert service.saved
    assert page._ipv4.text() == "wlan0: 192.0.2.2"
    page._wifi_action.click()
    qtbot.waitUntil(lambda: page._wifi_action.text() == "Connect")
    page._wifi_action.click()
    qtbot.waitUntil(lambda: page._wifi_action.text() == "Disconnect")
    assert service.calls.count("AddAndActivateConnection2") == 1
    assert service.calls.count("ActivateConnection") == 1
    page._wired_action.click()
    qtbot.waitUntil(lambda: "eth0: 192.0.2.2" in page._ipv4.text())
    page._forget.click()
    answer_confirmation(window, qtbot, QMessageBox.StandardButton.Yes)
    qtbot.waitUntil(lambda: service.deleted)
    assert page.horizontalScrollBar().maximum() == 0


def test_failed_wifi_credentials_remove_only_the_unsaved_profile(window, qtbot, private_bus):
    service = NetworkService()
    service.fail_activation = True
    private_bus(service)
    page = open_page(window, "Network")
    qtbot.waitUntil(page._wifi_action.isEnabled)
    page._wifi_action.click()
    accept_password(window, qtbot)
    qtbot.waitUntil(lambda: "authentication failed" in page.status.text())
    assert service.deleted and not service.saved


def test_bluetooth_scans_prompts_pairs_and_disconnects(window, qtbot, private_bus):
    service = BluetoothService()
    private_bus(service)
    page = open_page(window, "Bluetooth")
    qtbot.waitUntil(page._power.isEnabled)
    assert not page._scan.isEnabled()
    page._power.click()
    qtbot.waitUntil(page._scan.isEnabled)
    page._scan.click()
    qtbot.waitUntil(page._pair.isEnabled)
    assert page._nearby.item(0).text().startswith("Test keyboard")
    page._pair.click()
    assert "001234" in answer_confirmation(window, qtbot, QMessageBox.StandardButton.Cancel)
    qtbot.waitUntil(lambda: "Pairing cancelled" in page.status.text() and page._pair.isEnabled())
    assert not service.device["Trusted"].value
    page._pair.click()
    answer_confirmation(window, qtbot, QMessageBox.StandardButton.Yes)
    qtbot.waitUntil(lambda: page._device_action.text() == "Disconnect")
    assert service.agent is None and service.device["Trusted"].value
    page._device_action.click()
    qtbot.waitUntil(lambda: page._device_action.text() == "Connect")
    page._scan.click()
    qtbot.waitUntil(lambda: page._scan.text() == "Scan")
    assert not service.adapter["Discovering"].value
    page._forget.click()
    answer_confirmation(window, qtbot, QMessageBox.StandardButton.Yes)
    qtbot.waitUntil(lambda: page._paired.count() == 0)
    assert not service.visible


def test_missing_services_keep_controls_disabled(window, qtbot, private_bus):
    for title, service in (("Network", "NetworkManager"), ("Bluetooth", "BlueZ")):
        page = open_page(window, title)
        qtbot.waitUntil(
            lambda service=service, page=page: f"{service} is not running" in page.status.text()
        )
        assert not page._scan.isEnabled()

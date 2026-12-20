"""Manage wired devices and Wi-Fi profiles through NetworkManager."""

import asyncio
from contextlib import suppress
from dataclasses import dataclass
from string import hexdigits

from dbus_next import Variant

from .system_bus import BusService, DeviceError, SystemBus

NM = "org.freedesktop.NetworkManager"
ROOT = "/org/freedesktop/NetworkManager"
DEVICE = f"{NM}.Device"
WIRELESS = f"{DEVICE}.Wireless"
WIRED = f"{DEVICE}.Wired"
AP = f"{NM}.AccessPoint"
PROFILE = f"{NM}.Settings.Connection"
ACTIVE = f"{NM}.Connection.Active"
ETHERNET, WIFI = 1, 2
DEVICE_DISCONNECTED, DEVICE_CONNECTED = 30, 100
ACTIVE_ACTIVATED, ACTIVE_DEACTIVATING = 2, 3


@dataclass(frozen=True)
class NetworkDevice:
    path: str
    name: str
    kind: int
    state: int
    managed: bool
    carrier: bool
    connection: str
    addresses: tuple[str, ...]

    @property
    def connected(self) -> bool:
        return self.state == DEVICE_CONNECTED

    @property
    def status(self) -> str:
        if not self.managed:
            return "Unmanaged"
        if self.connected:
            return self.connection or "Connected"
        if self.kind == ETHERNET and not self.carrier:
            return "Cable disconnected"
        if self.state < DEVICE_DISCONNECTED:
            return "Unavailable"
        if DEVICE_DISCONNECTED < self.state < DEVICE_CONNECTED:
            return "Connecting…"
        return "Disconnected"


@dataclass(frozen=True)
class WiFiNetwork:
    path: str
    device: NetworkDevice
    ssid: bytes
    strength: int
    security: tuple[str, ...]
    active: bool
    bssid: str

    @property
    def name(self) -> str:
        return self.ssid.decode("utf-8", errors="replace")

    @property
    def key(self) -> tuple:
        return self.device.path, self.ssid, self.security

    @property
    def security_label(self) -> str:
        for protocol, label in (
            ("sae", "WPA3 Personal"),
            ("wpa-psk", "WPA Personal"),
            ("wpa-eap", "Enterprise"),
            ("wpa-eap-suite-b-192", "Enterprise"),
            ("owe", "Enhanced Open"),
            ("none", "Legacy security"),
        ):
            if protocol in self.security:
                return label
        return "Open"


@dataclass(frozen=True)
class NetworkSnapshot:
    wifi_enabled: bool
    wifi_hardware_enabled: bool
    devices: tuple[NetworkDevice, ...]
    networks: tuple[WiFiNetwork, ...]


class WiFiPasswordRequired(DeviceError):
    pass


def wifi_security(flags: int, wpa: int, rsn: int) -> tuple[str, ...]:
    modes = wpa | rsn
    security = tuple(
        protocol
        for mask, protocol in (
            (0x100, "wpa-psk"),
            (0x400, "sae"),
            (0x200, "wpa-eap"),
            (0x2000, "wpa-eap-suite-b-192"),
            (0x1800, "owe"),
        )
        if modes & mask
    )
    return security or (("none",) if flags & 1 else ())


class NetworkManager(BusService):
    def __init__(self, bus: SystemBus) -> None:
        super().__init__(bus, NM)

    async def _optional_properties(self, path: str, interface: str) -> dict:
        if path == "/":
            return {}
        try:
            return await self.properties(path, interface)
        except DeviceError as error:
            if not error.missing:
                raise
            return {}

    async def snapshot(self) -> NetworkSnapshot:
        manager = await self.properties(ROOT, NM)
        results = await asyncio.gather(*(self._device(path) for path in manager.get("Devices", [])))
        devices = tuple(
            sorted((device for device in results if device), key=lambda item: item.name)
        )
        wifi_enabled = manager.get("WirelessEnabled", False)
        results = await asyncio.gather(
            *(
                self._scan_results(device)
                for device in devices
                if wifi_enabled and device.kind == WIFI and device.managed
            )
        )
        networks = sorted(
            (network for group in results for network in group),
            key=lambda item: (not item.active, -item.strength, item.name.casefold()),
        )
        return NetworkSnapshot(
            wifi_enabled, manager.get("WirelessHardwareEnabled", False), devices, tuple(networks)
        )

    async def _device(self, path: str) -> NetworkDevice | None:
        props = await self._optional_properties(path, DEVICE)
        kind = props.get("DeviceType")
        if kind not in {ETHERNET, WIFI}:
            return None
        wired = await self._optional_properties(path, WIRED) if kind == ETHERNET else {}
        active = await self._optional_properties(props.get("ActiveConnection", "/"), ACTIVE)
        addresses = []
        for version in (4, 6):
            ip = await self._optional_properties(
                props.get(f"Ip{version}Config", "/"), f"{NM}.IP{version}Config"
            )
            addresses.extend(
                entry["address"].value for entry in ip.get("AddressData", []) if "address" in entry
            )
        return NetworkDevice(
            path,
            props["Interface"],
            kind,
            props["State"],
            props["Managed"],
            wired.get("Carrier", False),
            active.get("Id", ""),
            tuple(addresses),
        )

    async def _scan_results(self, device: NetworkDevice) -> list[WiFiNetwork]:
        wireless = await self._optional_properties(device.path, WIRELESS)
        active = wireless.get("ActiveAccessPoint")
        paths = list(wireless.get("AccessPoints", []))
        if active and active != "/" and active not in paths:
            paths.append(active)
        props = await asyncio.gather(*(self._optional_properties(path, AP) for path in paths))
        networks: dict[tuple, WiFiNetwork] = {}
        for path, point in zip(paths, props, strict=True):
            if not point.get("Ssid") or point.get("Mode") != 2:
                continue
            network = WiFiNetwork(
                path,
                device,
                bytes(point["Ssid"]),
                point["Strength"],
                wifi_security(point["Flags"], point["WpaFlags"], point["RsnFlags"]),
                path == active and device.connected,
                point.get("HwAddress", "").lower(),
            )
            previous = networks.get(network.key)
            if (
                previous is None
                or network.active
                or (not previous.active and network.strength > previous.strength)
            ):
                networks[network.key] = network
        return list(networks.values())

    async def power(self, enabled: bool) -> None:
        await self.set(ROOT, NM, "WirelessEnabled", Variant("b", enabled))

    async def scan(self, devices: tuple[NetworkDevice, ...]) -> None:
        results = await asyncio.gather(
            *(self._request_scan(device) for device in devices), return_exceptions=True
        )
        if results and all(isinstance(result, Exception) for result in results):
            raise results[0]

    async def _request_scan(self, device: NetworkDevice) -> None:
        before = (await self.properties(device.path, WIRELESS)).get("LastScan")
        await self.call(
            device.path, WIRELESS, "RequestScan", "a{sv}", [{}], action=True, timeout=30
        )
        for _ in range(20):
            await asyncio.sleep(0.5)
            if (await self.properties(device.path, WIRELESS)).get("LastScan") != before:
                return
        raise DeviceError("The Wi-Fi scan has not finished yet.")

    async def disconnect(self, device: NetworkDevice) -> None:
        await self.call(device.path, DEVICE, "Disconnect", action=True, timeout=60)

    async def connect_wired(self, device: NetworkDevice) -> None:
        props = await self.properties(device.path, DEVICE)
        if props.get("AvailableConnections"):
            await self._activate("/", device.path, "/")
        else:
            await self._activate("/", device.path, "/", {})

    async def _saved_wifi(self, network: WiFiNetwork) -> str | None:
        device = await self.properties(network.device.path, DEVICE)
        active = await self._optional_properties(device.get("ActiveConnection", "/"), ACTIVE)
        profiles = []
        for path in device.get("AvailableConnections", []):
            try:
                (settings,) = await self.call(path, PROFILE, "GetSettings")
            except DeviceError as error:
                if error.missing:
                    continue
                raise
            wireless = settings.get("802-11-wireless", {})
            if "ssid" not in wireless or bytes(wireless["ssid"].value) != network.ssid:
                continue
            bssid = wireless.get("bssid")
            if bssid is not None and bytes(bssid.value).hex(":") != network.bssid:
                continue
            security = settings.get("802-11-wireless-security", {})
            key = security.get("key-mgmt", Variant("s", "")).value
            compatible = key in network.security if network.security else not key
            if compatible:
                details = settings.get("connection", {})
                priority = details.get("autoconnect-priority", Variant("i", 0)).value
                timestamp = details.get("timestamp", Variant("t", 0)).value
                profiles.append((path == active.get("Connection"), priority, timestamp, path))
        return max(profiles)[-1] if profiles else None

    async def forget_wifi(self, network: WiFiNetwork) -> None:
        saved = await self._saved_wifi(network)
        if saved is None:
            raise DeviceError("There is no saved profile for this Wi-Fi network.")
        await self.call(saved, PROFILE, "Delete", action=True, timeout=60)

    async def connect_wifi(self, network: WiFiNetwork, password: str | None = None) -> None:
        if password is None and (saved := await self._saved_wifi(network)) is not None:
            await self._activate(saved, network.device.path, network.path)
            return
        settings = {"802-11-wireless": {"ssid": Variant("ay", network.ssid)}}
        if network.security:
            key = network.security[0]
            security = {"key-mgmt": Variant("s", key)}
            if key in {"wpa-psk", "sae"}:
                if password is None:
                    raise WiFiPasswordRequired("Enter the Wi-Fi password.")
                if key == "wpa-psk" and not (
                    8 <= len(password.encode()) <= 63
                    or (len(password) == 64 and all(char in hexdigits for char in password))
                ):
                    raise DeviceError(
                        "Enter a passphrase of 8 to 63 bytes or a 64-digit hexadecimal key."
                    )
                if not password or "\0" in password:
                    raise DeviceError("Enter a valid Wi-Fi password.")
                security["psk"] = Variant("s", password)
            elif key != "owe":
                raise DeviceError("This network requires an existing NetworkManager profile.")
            settings["802-11-wireless-security"] = security
        await self._activate("/", network.device.path, network.path, settings)

    async def _activate(self, profile: str, device: str, access_point: str, settings=None) -> None:
        new_profile = None
        if settings is None:
            (active,) = await self.call(
                ROOT,
                NM,
                "ActivateConnection",
                "ooo",
                [profile, device, access_point],
                action=True,
                timeout=60,
            )
        else:
            new_profile, active, _ = await self.call(
                ROOT,
                NM,
                "AddAndActivateConnection2",
                "a{sa{sv}}ooa{sv}",
                [settings, device, access_point, {"persist": Variant("s", "volatile")}],
                action=True,
                timeout=60,
            )
        try:
            await self._wait_for_activation(active, device)
        except (DeviceError, asyncio.CancelledError):
            if new_profile is not None:
                with suppress(DeviceError):
                    await self.call(new_profile, PROFILE, "Delete", action=True)
            raise
        if new_profile is not None:
            try:
                await self.call(new_profile, PROFILE, "Save", action=True, timeout=60)
            except DeviceError as error:
                raise DeviceError(
                    f"Connected, but the profile could not be saved. {error}"
                ) from error

    async def _wait_for_activation(self, active: str, device: str) -> None:
        for _ in range(60):
            state = (await self._optional_properties(active, ACTIVE)).get("State", 0)
            if state == ACTIVE_ACTIVATED:
                return
            if state == 0 or state >= ACTIVE_DEACTIVATING:
                props = await self._optional_properties(device, DEVICE)
                _, reason = props.get("StateReason", [0, 0])
                if props.get("DeviceType") == WIFI and reason in {7, 8, 9, 10, 11}:
                    raise DeviceError(
                        "Wi-Fi authentication failed. Check the password or forget the profile."
                    )
                raise DeviceError("NetworkManager could not establish the connection.")
            await asyncio.sleep(0.5)
        raise DeviceError("The network connection did not finish in time.")

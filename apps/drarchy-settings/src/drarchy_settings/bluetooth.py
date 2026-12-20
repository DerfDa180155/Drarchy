"""Manage BlueZ adapters, devices, and pairing requests."""

import asyncio
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import suppress
from dataclasses import dataclass
from uuid import uuid4

from dbus_next import Message, MessageType, Variant
from dbus_next.aio import MessageBus

from .system_bus import DBUS, DBUS_ERROR, DBUS_PATH, BusService, DeviceError, SystemBus

BLUEZ = "org.bluez"
ADAPTER = f"{BLUEZ}.Adapter1"
DEVICE = f"{BLUEZ}.Device1"
AGENT = f"{BLUEZ}.Agent1"
AGENT_MANAGER = f"{BLUEZ}.AgentManager1"


@dataclass(frozen=True)
class BluetoothAdapter:
    path: str
    name: str
    powered: bool
    discovering: bool


@dataclass(frozen=True)
class BluetoothDevice:
    path: str
    adapter: str
    name: str
    address: str
    icon: str
    paired: bool
    connected: bool


@dataclass(frozen=True)
class BluetoothSnapshot:
    adapters: tuple[BluetoothAdapter, ...]
    devices: tuple[BluetoothDevice, ...]
    discovery: str | None


@dataclass(frozen=True)
class PairingRequest:
    mode: str
    message: str
    response: Future[str] | None = None


class BluetoothManager(BusService):
    def __init__(self, bus: SystemBus) -> None:
        super().__init__(bus, BLUEZ)
        self._discovery: str | None = None
        self._scan_lock = asyncio.Lock()

    async def snapshot(self) -> BluetoothSnapshot:
        (objects,) = await self.call("/", f"{DBUS}.ObjectManager", "GetManagedObjects")
        adapters = []
        devices = []
        for path, interfaces in objects.items():
            if ADAPTER in interfaces:
                adapter = {key: value.value for key, value in interfaces[ADAPTER].items()}
                adapters.append(
                    BluetoothAdapter(
                        path, adapter["Alias"], adapter["Powered"], adapter["Discovering"]
                    )
                )
            if DEVICE in interfaces:
                props = {key: value.value for key, value in interfaces[DEVICE].items()}
                devices.append(
                    BluetoothDevice(
                        path,
                        props["Adapter"],
                        props["Alias"],
                        props["Address"],
                        props.get("Icon", ""),
                        props.get("Paired", False),
                        props.get("Connected", False),
                    )
                )
        if not any(item.path == self._discovery and item.discovering for item in adapters):
            self._discovery = None
        return BluetoothSnapshot(
            tuple(sorted(adapters, key=lambda item: item.path)),
            tuple(
                sorted(
                    devices,
                    key=lambda item: (not item.connected, item.name.casefold(), item.address),
                )
            ),
            self._discovery,
        )

    async def power(self, adapter: BluetoothAdapter, enabled: bool) -> None:
        await self.set(adapter.path, ADAPTER, "Powered", Variant("b", enabled))
        if not enabled and adapter.path == self._discovery:
            self._discovery = None

    async def start_discovery(self, adapter: BluetoothAdapter) -> None:
        async with self._scan_lock:
            if self._discovery != adapter.path:
                await self._stop_discovery()
                await self.call(adapter.path, ADAPTER, "StartDiscovery", action=True)
                self._discovery = adapter.path

    async def stop_discovery(self) -> None:
        async with self._scan_lock:
            await self._stop_discovery()

    async def _stop_discovery(self) -> None:
        if self._discovery is not None:
            try:
                await self.call(self._discovery, ADAPTER, "StopDiscovery", action=True)
            except DeviceError as error:
                if not error.missing and error.name not in {
                    f"{BLUEZ}.Error.NotReady",
                    f"{BLUEZ}.Error.Failed",
                    f"{DBUS_ERROR}.ServiceUnknown",
                    f"{DBUS_ERROR}.NameHasNoOwner",
                }:
                    raise
            self._discovery = None

    async def connect_device(self, device: BluetoothDevice) -> None:
        await self.call(device.path, DEVICE, "Connect", action=True, timeout=45)

    async def disconnect_device(self, device: BluetoothDevice) -> None:
        await self.call(device.path, DEVICE, "Disconnect", action=True)

    async def forget(self, device: BluetoothDevice) -> None:
        await self.call(device.adapter, ADAPTER, "RemoveDevice", "o", [device.path], action=True)

    async def pair(
        self, device: BluetoothDevice, notify: Callable[[PairingRequest | None], None]
    ) -> None:
        connection = await self.bus.connection()
        (owner,) = await self.bus.call(DBUS, DBUS_PATH, DBUS, "GetNameOwner", "s", [BLUEZ])
        agent = PairingAgent(connection, owner, device, notify)
        connection.add_message_handler(agent.handle)
        try:
            await self.call(
                "/org/bluez",
                AGENT_MANAGER,
                "RegisterAgent",
                "os",
                [agent.path, "KeyboardDisplay"],
                action=True,
            )
            try:
                await self.call(device.path, DEVICE, "Pair", action=True, timeout=90)
            except (DeviceError, asyncio.CancelledError):
                with suppress(DeviceError):
                    await self.call(device.path, DEVICE, "CancelPairing", action=True)
                raise
            finally:
                with suppress(DeviceError):
                    await self.call(
                        "/org/bluez", AGENT_MANAGER, "UnregisterAgent", "o", [agent.path]
                    )
        finally:
            agent.dismiss()
            connection.remove_message_handler(agent.handle)
        await self.set(device.path, DEVICE, "Trusted", Variant("b", True))
        try:
            await self.connect_device(device)
        except DeviceError as error:
            if error.name != f"{BLUEZ}.Error.AlreadyConnected":
                raise DeviceError(f"Paired, but the device could not connect. {error}") from error


class PairingAgent:
    def __init__(
        self,
        bus: MessageBus,
        owner: str,
        device: BluetoothDevice,
        notify: Callable[[PairingRequest | None], None],
    ) -> None:
        self.path = f"/org/drarchy/Settings/Agent_{uuid4().hex}"
        self._bus = bus
        self._owner = owner
        self._device = device
        self._notify = notify
        self._response: Future[str] | None = None
        self._task: asyncio.Task | None = None

    def dismiss(self) -> None:
        if self._response is not None:
            self._response.cancel()
        self._notify(None)

    def handle(self, message: Message) -> Message | bool:
        if (
            message.message_type != MessageType.METHOD_CALL
            or message.path != self.path
            or message.interface != AGENT
            or message.sender != self._owner
        ):
            return False
        method = message.member
        if method in {"Cancel", "Release"}:
            self.dismiss()
            return Message.new_method_return(message)
        if not message.body or message.body[0] != self._device.path:
            return Message.new_error(message, f"{BLUEZ}.Error.Rejected", "Unexpected device.")
        name = self._device.name
        if method == "DisplayPinCode":
            self._notify(
                PairingRequest("display", f"Type {message.body[1]} on {name}, then press Enter.")
            )
        elif method == "DisplayPasskey":
            passkey, entered = message.body[1:]
            self._notify(
                PairingRequest(
                    "display",
                    f"Type {passkey:06d} on {name}, then press Enter ({entered}/6 entered).",
                )
            )
        elif method in {
            "RequestPinCode",
            "RequestPasskey",
            "RequestConfirmation",
            "RequestAuthorization",
            "AuthorizeService",
        }:
            if self._task is not None and not self._task.done():
                return Message.new_error(
                    message, f"{BLUEZ}.Error.Rejected", "A pairing request is already open."
                )
            self._response = Future()
            mode = {"RequestPinCode": "pin", "RequestPasskey": "passkey"}.get(method, "confirm")
            if method == "RequestConfirmation":
                prompt = f"Does {name} show the code {message.body[1]:06d}?"
            elif mode == "confirm":
                prompt = f"Allow {name} to connect?"
            else:
                prompt = f"Enter the {'PIN' if mode == 'pin' else 'passkey'} for {name}."
            self._notify(PairingRequest(mode, prompt, self._response))
            self._task = asyncio.create_task(self._answer(message, mode, self._response))
            return True
        else:
            return False
        return Message.new_method_return(message)

    async def _answer(self, message: Message, mode: str, response: Future[str]) -> None:
        try:
            value = await asyncio.wrap_future(response)
            if mode == "pin" and 1 <= len(value) <= 16:
                reply = Message.new_method_return(message, "s", [value])
            elif mode == "passkey" and value.isascii() and value.isdecimal() and len(value) <= 6:
                reply = Message.new_method_return(message, "u", [int(value)])
            elif mode == "confirm":
                reply = Message.new_method_return(message)
            else:
                reply = Message.new_error(message, f"{BLUEZ}.Error.Rejected", "Invalid code.")
        except asyncio.CancelledError:
            reply = Message.new_error(message, f"{BLUEZ}.Error.Canceled", "Pairing was cancelled.")
        with suppress(OSError, EOFError):
            await self._bus.send(reply)

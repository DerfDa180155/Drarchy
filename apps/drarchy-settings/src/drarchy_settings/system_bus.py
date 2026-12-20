"""Run system D-Bus calls off the Qt GUI thread."""

import asyncio
from collections.abc import Coroutine
from concurrent.futures import Future
from threading import Thread
from typing import Any, TypeVar

from dbus_next import BusType, Message, MessageFlag, MessageType, Variant
from dbus_next.aio import MessageBus
from dbus_next.errors import AuthError, DBusError
from PySide6.QtCore import QObject

PROPERTIES = "org.freedesktop.DBus.Properties"
DBUS = "org.freedesktop.DBus"
DBUS_PATH = "/org/freedesktop/DBus"
DBUS_ERROR = f"{DBUS}.Error"
T = TypeVar("T")


class DeviceError(Exception):
    def __init__(self, message: str, *, name: str = "") -> None:
        super().__init__(message)
        self.name = name

    @property
    def missing(self) -> bool:
        return self.name in {f"{DBUS_ERROR}.UnknownObject", f"{DBUS_ERROR}.UnknownMethod"}


class SystemBus(QObject):
    def __init__(self, app) -> None:
        super().__init__(app)
        self._bus: MessageBus | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: Thread | None = None
        self._connection_lock = asyncio.Lock()
        app.aboutToQuit.connect(self.close)

    @classmethod
    def for_app(cls, app) -> "SystemBus":
        return app.findChild(cls) or cls(app)

    def submit(self, operation: Coroutine[Any, Any, T]) -> Future[T]:
        if self._loop is None:
            self._loop = asyncio.new_event_loop()
            self._thread = Thread(target=self._run, args=(self._loop,), daemon=True)
            self._thread.start()
        return asyncio.run_coroutine_threadsafe(operation, self._loop)

    def _run(self, loop: asyncio.AbstractEventLoop) -> None:
        asyncio.set_event_loop(loop)
        loop.run_forever()
        pending = asyncio.all_tasks(loop)
        for task in pending:
            task.cancel()
        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        if self._bus is not None and self._bus.connected:
            self._bus.disconnect()
            loop.run_until_complete(self._bus.wait_for_disconnect())
        loop.close()

    def close(self) -> None:
        if self._loop is not None and not self._loop.is_closed() and self._thread is not None:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=1)

    async def connection(self) -> MessageBus:
        async with self._connection_lock:
            if self._bus is None or not self._bus.connected:
                try:
                    self._bus = await asyncio.wait_for(
                        MessageBus(bus_type=BusType.SYSTEM).connect(), 5
                    )
                except (OSError, EOFError, TimeoutError, ValueError, AuthError, DBusError) as error:
                    raise DeviceError("The system D-Bus is unavailable.") from error
            return self._bus

    async def call(
        self, service, path, interface, method, signature="", body=None, *, action=False, timeout=8
    ) -> list:
        bus = await self.connection()
        flags = MessageFlag.ALLOW_INTERACTIVE_AUTHORIZATION if action else MessageFlag.NO_AUTOSTART
        message = Message(
            destination=service,
            path=path,
            interface=interface,
            member=method,
            signature=signature,
            body=body or [],
            flags=flags,
        )
        try:
            reply = await asyncio.wait_for(bus.call(message), timeout)
        except TimeoutError as error:
            raise DeviceError("The service did not respond in time.") from error
        except (OSError, EOFError) as error:
            raise DeviceError("The connection to the system D-Bus was lost.") from error
        if reply.message_type == MessageType.ERROR:
            name = reply.error_name
            if name in {f"{DBUS_ERROR}.ServiceUnknown", f"{DBUS_ERROR}.NameHasNoOwner"}:
                target = body[0] if service == DBUS and method == "GetNameOwner" else service
                title = "BlueZ" if target == "org.bluez" else target.rsplit(".", 1)[-1]
                raise DeviceError(f"{title} is not running.", name=name)
            if name.endswith((".AccessDenied", ".NotAuthorized", ".PermissionDenied")):
                raise DeviceError("Permission was denied by the system service.", name=name)
            raise DeviceError(str(reply.body[0]) if reply.body else name, name=name)
        return reply.body


class BusService:
    def __init__(self, bus: SystemBus, name: str) -> None:
        self.bus = bus
        self.name = name

    async def call(self, path, interface, method, signature="", body=None, **options) -> list:
        return await self.bus.call(self.name, path, interface, method, signature, body, **options)

    async def properties(self, path: str, interface: str) -> dict:
        (properties,) = await self.call(path, PROPERTIES, "GetAll", "s", [interface])
        return {key: value.value for key, value in properties.items()}

    async def set(self, path, interface, name, value: Variant) -> None:
        await self.call(
            path, PROPERTIES, "Set", "ssv", [interface, name, value], action=True, timeout=60
        )

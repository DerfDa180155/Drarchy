"""Refresh live settings only while their page is visible."""

import logging
from collections.abc import Callable, Coroutine
from concurrent.futures import CancelledError, Future
from contextlib import suppress
from typing import Any

from drarchy_ui import DrarchyComboBox, DrarchyLabel
from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import QMessageBox

from ..system_bus import DeviceError, SystemBus
from .base import SettingsPage

LOGGER = logging.getLogger(__name__)


def update_adapters(combo: DrarchyComboBox, adapters: tuple[tuple[str, str], ...]) -> None:
    options = adapters or (("No adapter", None),)
    current = tuple((combo.itemText(i), combo.itemData(i)) for i in range(combo.count()))
    if current == options:
        return
    previous = combo.currentData()
    with QSignalBlocker(combo):
        combo.clear()
        for label, path in options:
            combo.addItem(label, path)
        combo.setCurrentIndex(max(0, combo.findData(previous)))


class LiveSettingsPage(SettingsPage):
    _completed = Signal(object)

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        self.bus = SystemBus.for_app(app)
        self.busy = False
        self._running = False
        self._queued = None
        self._read_failed = False
        self.status = DrarchyLabel("Reading system status…", variant="muted")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.content.addWidget(self.status)
        self._refresh_timer = QTimer(self, interval=4000)
        self._refresh_timer.timeout.connect(self.refresh)
        self._completed.connect(self._finish, Qt.ConnectionType.QueuedConnection)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._refresh_timer.start()
        self.refresh()

    def hideEvent(self, event) -> None:
        self._refresh_timer.stop()
        super().hideEvent(event)

    def refresh(self) -> None:
        if not self._running and not self.busy:
            self._submit(self.read(), None, None)

    def change(
        self,
        operation: Coroutine,
        message: str,
        *,
        recover: Callable[[DeviceError], bool] | None = None,
    ) -> None:
        if self.busy:
            operation.close()
            return
        self.busy = True
        self.show_status(message)
        self.update_controls()
        if self._running:
            self._queued = (operation, message, recover)
        else:
            self._submit(operation, message, recover)

    def _submit(self, operation: Coroutine, message: str | None, recover) -> None:
        self._running = True
        self._message = message
        self._recover = recover
        self.bus.submit(operation).add_done_callback(self._notify_completed)

    def _notify_completed(self, future: Future) -> None:
        with suppress(RuntimeError):
            self._completed.emit(future)

    def _finish(self, future: Future) -> None:
        self._running = False
        if self._queued is not None:
            queued, self._queued = self._queued, None
            self._submit(*queued)
            return
        self.busy = False
        reading = self._message is None
        recover = self._recover
        self._recover = None
        try:
            result = future.result()
        except CancelledError:
            return
        except DeviceError as error:
            if recover is not None and recover(error):
                return
            self.show_status(str(error))
            if reading:
                self._read_failed = True
                self.render(None)
        except Exception as error:
            LOGGER.error("Device service operation failed (%s)", type(error).__name__)
            self.show_status("The system operation failed.")
            if reading:
                self._read_failed = True
                self.render(None)
        else:
            if not reading or self._read_failed or self.status.text() == "Reading system status…":
                self.show_status("")
            if reading:
                self._read_failed = False
                self.render(result)
        self.update_controls()
        if not reading and self.isVisible():
            self.refresh()

    def show_status(self, message: str) -> None:
        self.status.setText(message)
        self.status.setVisible(bool(message))

    def confirm(self, title: str, message: str, accepted: Callable[[], None]) -> None:
        dialog = QMessageBox(self.window())
        dialog.setWindowTitle(title)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(message)
        dialog.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
        )
        dialog.setDefaultButton(QMessageBox.StandardButton.Cancel)

        def finish(result: int) -> None:
            if result == QMessageBox.StandardButton.Yes:
                accepted()
            dialog.deleteLater()

        dialog.finished.connect(finish)
        dialog.open()

    def read(self) -> Coroutine[Any, Any, Any]:
        raise NotImplementedError

    def render(self, snapshot: Any) -> None:
        raise NotImplementedError

    def update_controls(self) -> None:
        raise NotImplementedError

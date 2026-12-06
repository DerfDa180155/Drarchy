"""Shared widget styling hooks."""

from collections.abc import Callable

from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget

from ..application import DrarchyApplication
from ..icons import get_icon
from ..theme import QtTheme


def active_qt_theme() -> QtTheme | None:
    app = QApplication.instance()
    return app.qt_theme if isinstance(app, DrarchyApplication) else None


def bind_theme(update: Callable[[], None]) -> None:
    """Run a widget's bound update method now and after application theme changes."""
    app = QApplication.instance()
    if isinstance(app, DrarchyApplication):
        app.theme_changed.connect(update)
    update()


def set_style_property(widget: QWidget, name: str, value: str | bool) -> None:
    """Refresh Qt style rules when a selector property changes."""
    if widget.property(name) == value:
        return
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.updateGeometry()
    widget.update()


def set_button_icon(button: QAbstractButton, icon: QIcon | str | None) -> None:
    if isinstance(icon, str):
        button.setProperty("drarchyIconName", icon)
        button.setProperty("drarchyIconKey", str(button.icon().cacheKey()))
    elif icon is not None:
        button.setIcon(icon)


def refresh_button_icon(button: QAbstractButton, color_token: str) -> None:
    qt_theme = active_qt_theme()
    if qt_theme is not None:
        size = qt_theme.theme.ui.icon_size
        button.setIconSize(QSize(size, size))
    name = button.property("drarchyIconName")
    if name and button.property("drarchyIconKey") == str(button.icon().cacheKey()):
        color = qt_theme.color(color_token) if qt_theme is not None else None
        button.setIcon(get_icon(name, color))
        button.setProperty("drarchyIconKey", str(button.icon().cacheKey()))

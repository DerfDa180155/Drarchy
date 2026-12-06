"""Application-wide theme setup for Qt Widgets."""

from __future__ import annotations

from drarchy_core import ConfigManager, PathManager, Theme, ThemeManager, ThemeResolution
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QApplication

from .theme import QtTheme


class DrarchyApplication(QApplication):
    """Load a Core theme and apply it to a Qt Widgets application."""

    theme_changed = Signal(Theme)

    def __init__(
        self,
        argv: list[str] | None = None,
        *,
        paths: PathManager | None = None,
        config: ConfigManager | None = None,
        theme_manager: ThemeManager | None = None,
    ) -> None:
        if theme_manager is not None:
            if config is not None and config is not theme_manager.config:
                raise ValueError("config must belong to theme_manager")
            if paths is not None and paths is not theme_manager.paths:
                raise ValueError("paths must belong to theme_manager")
        else:
            if config is not None and paths is not None and paths is not config.paths:
                raise ValueError("paths must belong to config")
            paths = paths or (config.paths if config is not None else PathManager())
            config = config if config is not None else ConfigManager(paths)
            theme_manager = ThemeManager(paths, config)

        resolution = theme_manager.resolve_active_theme()
        super().__init__(argv if argv is not None else [])
        self._theme_manager = theme_manager
        self._theme_resolution = resolution
        self.setStyle("Fusion")
        self.apply_theme(resolution.theme)

    @property
    def theme_manager(self) -> ThemeManager:
        """Return the Core theme manager used by the application."""
        return self._theme_manager

    @property
    def theme_resolution(self) -> ThemeResolution:
        """Report how the last configured theme was resolved, including any warnings."""
        return self._theme_resolution

    @property
    def theme(self) -> Theme:
        """Return the currently displayed theme, including temporary previews."""
        return self._qt_theme.theme

    @property
    def qt_theme(self) -> QtTheme:
        """Return the Qt representation of the currently displayed theme."""
        return self._qt_theme

    def apply_theme(self, theme: Theme) -> None:
        """Apply a validated theme to this process and emit theme_changed."""
        qt_theme = QtTheme(theme)
        stylesheet = qt_theme.stylesheet()
        self._qt_theme = qt_theme
        self.setPalette(qt_theme.palette())
        self.setFont(qt_theme.font())
        self.setStyleSheet(stylesheet)
        self.theme_changed.emit(theme)

    def reload_theme(self, *, reload_config: bool = True) -> ThemeResolution:
        """Resolve the configured theme again and end any local preview.

        By default this re-reads settings from disk. Pass reload_config=False
        to resolve using the settings already held by the Core ConfigManager.
        """
        resolution = self.theme_manager.resolve_active_theme(reload_config=reload_config)
        self._theme_resolution = resolution
        self.apply_theme(resolution.theme)
        return resolution

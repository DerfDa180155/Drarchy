"""Discovery, selection, and override handling for Drarchy themes."""

from __future__ import annotations

import logging
from collections.abc import Mapping, MutableMapping
from copy import deepcopy
from pathlib import Path
from typing import Any, Final

from drarchy_core.config import ConfigManager
from drarchy_core.exceptions import FileReadError, ThemeNotFoundError, ThemeValidationError
from drarchy_core.files import FileManager
from drarchy_core.models.theme import Theme, ThemeColors, ThemeFonts, ThemeMetadata
from drarchy_core.paths import PathManager

LOGGER = logging.getLogger(__name__)
DEFAULT_THEME_ID: Final = "drarchy-midnight"


class ThemeManager:
    """Find and load themes from system, user, and development locations."""

    def __init__(
        self,
        paths: PathManager,
        config: ConfigManager,
        *,
        file_manager: FileManager | None = None,
        default_theme_id: str = DEFAULT_THEME_ID,
    ) -> None:
        self.paths = paths
        self.config = config
        self.files = file_manager or FileManager()
        self.default_theme_id = default_theme_id

    def find_themes(self) -> dict[str, Theme]:
        """Return all valid themes after applying directory priority.

        Priority is deterministic and ascending: system, user, development.
        A valid theme in a later directory replaces an earlier theme with the
        same ID. Invalid themes are logged and ignored.
        """

        themes: dict[str, Theme] = {}
        for directory in self.paths.theme_directories:
            if not directory.is_dir():
                continue
            for theme_file in sorted(directory.glob("*/theme.toml")):
                try:
                    theme = self._load_file(theme_file)
                    if theme.meta.id != theme_file.parent.name:
                        raise ThemeValidationError(
                            f"Theme ID {theme.meta.id!r} does not match directory "
                            f"{theme_file.parent.name!r}"
                        )
                    themes[theme.meta.id] = theme
                except ThemeValidationError as error:
                    LOGGER.warning("Ignoring invalid theme %s: %s", theme_file, error)
        return themes

    def load_theme(self, theme_id: str, *, apply_user_overrides: bool = True) -> Theme:
        """Load a theme by ID and optionally apply explicit user overrides."""

        theme = self.find_themes().get(theme_id)
        if theme is None:
            raise ThemeNotFoundError(
                f"Theme {theme_id!r} was not found in: "
                + ", ".join(str(path) for path in self.paths.theme_directories)
            )
        return self._apply_user_overrides(theme) if apply_user_overrides else theme

    def get_active_theme(self) -> Theme:
        """Load the selected theme, falling back to the bundled default ID."""

        selected = self.config.get("appearance.theme", self.default_theme_id)
        try:
            return self.load_theme(selected)
        except (ThemeNotFoundError, ThemeValidationError) as error:
            if selected == self.default_theme_id:
                raise
            LOGGER.warning(
                "Could not load active theme %s; falling back to %s: %s",
                selected,
                self.default_theme_id,
                error,
            )
            return self.load_theme(self.default_theme_id)

    def set_active_theme(self, theme_id: str, *, save: bool = True) -> Theme:
        """Validate and select a theme without modifying desktop services."""

        theme = self.load_theme(theme_id)
        self.config.set("appearance.theme", theme_id)
        if save:
            self.config.save()
        return theme

    def get_theme_metadata(self, theme_id: str) -> ThemeMetadata:
        """Return metadata for a theme."""

        return self.load_theme(theme_id).meta

    def get_theme_colors(self, theme_id: str) -> ThemeColors:
        """Return semantic colors for a theme."""

        return self.load_theme(theme_id).colors

    def get_theme_fonts(self, theme_id: str) -> ThemeFonts:
        """Return font choices and sizes for a theme."""

        return self.load_theme(theme_id).fonts

    def validate_theme(self, path: str | Path) -> Theme:
        """Validate a specific ``theme.toml`` and return its model."""

        return self._load_file(Path(path))

    def _load_file(self, path: Path) -> Theme:
        try:
            document = self.files.read_toml(path)
        except FileReadError as error:
            raise ThemeValidationError(f"Could not read theme {path}: {error}") from error
        return Theme.from_mapping(document.unwrap(), path)

    def _apply_user_overrides(self, theme: Theme) -> Theme:
        overrides = self.config.get("appearance.overrides", {})
        if not isinstance(overrides, Mapping):
            raise ThemeValidationError("Setting 'appearance.overrides' must be a table")

        merged = theme.to_mapping()
        safe_overrides = {
            key: value
            for key, value in overrides.items()
            if key in {"colors", "fonts", "ui", "spacing", "window", "effects", "wallpaper"}
        }
        self._deep_merge(merged, safe_overrides)

        # Desktop animations are a user preference only when explicitly set,
        # not merely when supplied by the default settings schema.
        if self.config.is_explicit("desktop.animations"):
            merged["effects"]["animations"] = self.config.get("desktop.animations")
        return Theme.from_mapping(merged, theme.source_path)

    @classmethod
    def _deep_merge(cls, target: MutableMapping[str, Any], overrides: Mapping[str, Any]) -> None:
        for key, value in overrides.items():
            if isinstance(value, Mapping) and isinstance(target.get(key), MutableMapping):
                cls._deep_merge(target[key], value)
            else:
                target[key] = deepcopy(value)

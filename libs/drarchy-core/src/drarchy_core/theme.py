"""Discovery, selection, and override handling for Drarchy themes."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, MutableMapping
from copy import deepcopy
from dataclasses import dataclass
from enum import StrEnum
from importlib.resources import files
from pathlib import Path
from typing import Any, Final

import tomlkit

from drarchy_core.config import ConfigManager
from drarchy_core.exceptions import (
    ConfigError,
    FileReadError,
    ThemeError,
    ThemeNotFoundError,
    ThemeValidationError,
)
from drarchy_core.files import FileManager
from drarchy_core.models.theme import Theme, ThemeColors, ThemeFonts, ThemeMetadata
from drarchy_core.paths import PathManager

LOGGER = logging.getLogger(__name__)
DEFAULT_THEME_ID: Final = "drarchy-midnight"


class ThemeResolutionStage(StrEnum):
    """Identify which step supplied the theme."""

    SELECTED = "selected"
    SELECTED_WITHOUT_OVERRIDES = "selected-without-overrides"
    CANONICAL = "canonical"
    BUNDLED = "bundled"


@dataclass(frozen=True, slots=True)
class ThemeResolution:
    """Resolved theme and diagnostics suitable for a UI."""

    theme: Theme
    requested_id: str | None
    stage: ThemeResolutionStage
    warnings: tuple[str, ...] = ()

    @property
    def used_fallback(self) -> bool:
        """Return whether the requested theme and overrides could be applied."""
        return self.stage != ThemeResolutionStage.SELECTED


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

    def find_themes(self, *, include_bundled: bool = False) -> dict[str, Theme]:
        """Return all valid themes after applying directory priority.

        Priority is deterministic and ascending: system, user, development.
        A valid theme in a later directory replaces an earlier theme with the
        same ID. Invalid themes are logged and ignored.
        """

        themes: dict[str, Theme] = {}
        if include_bundled:
            try:
                themes[DEFAULT_THEME_ID] = self._load_bundled()
            except ThemeError as error:
                LOGGER.warning("Could not list bundled theme: %s", error)
        for directory in self.paths.theme_directories:
            try:
                theme_files = sorted(directory.glob("*/theme.toml"))
            except OSError as error:
                LOGGER.warning("Could not search theme directory %s: %s", directory, error)
                continue
            for theme_file in theme_files:
                try:
                    theme = self._load_file(theme_file, expected_id=theme_file.parent.name)
                    themes[theme.meta.id] = theme
                except ThemeValidationError as error:
                    LOGGER.warning("Ignoring invalid theme %s: %s", theme_file, error)
        return themes

    def load_theme(self, theme_id: str, *, apply_user_overrides: bool = True) -> Theme:
        """Load a theme by ID and optionally apply explicit user overrides."""
        theme = self._load_selected(theme_id)
        return self._apply_user_overrides(theme) if apply_user_overrides else theme

    def get_active_theme(self, *, strict: bool = False) -> Theme:
        """Return the active theme, optionally reporting errors without fallback."""
        if strict:
            return self.load_theme(self._selected_id())
        return self.resolve_active_theme().theme

    def resolve_active_theme(self, *, reload_config: bool = False) -> ThemeResolution:
        """Resolve the configured theme and report each failed resolution step.

        Pass reload_config=True to re-read settings from disk before resolving.
        """
        warnings: list[str] = []
        selected = None
        try:
            if reload_config:
                self.config.reload()
            selected = self._selected_id()
            theme = self._load_selected(selected)
        except (ConfigError, ThemeError) as error:
            warnings.append(f"Could not load the selected theme: {error}")
        else:
            try:
                overridden = self._apply_user_overrides(theme)
            except (ConfigError, ThemeValidationError) as error:
                warnings.append(f"Ignoring user overrides for {selected!r}: {error}")
                return self._resolution(
                    theme, selected, ThemeResolutionStage.SELECTED_WITHOUT_OVERRIDES, warnings
                )
            return self._resolution(overridden, selected, ThemeResolutionStage.SELECTED, warnings)

        canonical_directories = (self.paths.system_themes_dir, self.paths.development_themes_dir)
        try:
            canonical = self._load_named(
                DEFAULT_THEME_ID, (path for path in canonical_directories if path is not None)
            )
        except ThemeError as error:
            warnings.append(f"Could not load the canonical theme: {error}")
        else:
            return self._resolution(canonical, selected, ThemeResolutionStage.CANONICAL, warnings)
        try:
            bundled = self._load_bundled()
        except ThemeError:
            for warning in warnings:
                LOGGER.warning("%s", warning)
            raise
        return self._resolution(bundled, selected, ThemeResolutionStage.BUNDLED, warnings)

    def _selected_id(self) -> str:
        if self.default_theme_id != DEFAULT_THEME_ID and not self.config.is_explicit(
            "appearance.theme"
        ):
            return self.default_theme_id
        return self.config.get("appearance.theme", self.default_theme_id)

    def _load_selected(self, theme_id: str) -> Theme:
        try:
            return self._load_named(theme_id, reversed(self.paths.theme_directories))
        except ThemeNotFoundError:
            if theme_id != DEFAULT_THEME_ID:
                raise
            return self._load_bundled()

    @staticmethod
    def _resolution(
        theme: Theme, selected: str | None, stage: ThemeResolutionStage, warnings: list[str]
    ) -> ThemeResolution:
        for warning in warnings:
            LOGGER.warning("%s", warning)
        return ThemeResolution(theme, selected, stage, tuple(warnings))

    def preview_theme(self, theme_id: str, *, apply_user_overrides: bool = False) -> Theme:
        """Load a theme for a local preview without changing the saved selection."""
        return self.load_theme(theme_id, apply_user_overrides=apply_user_overrides)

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

    def _load_named(self, theme_id: str, directories: Iterable[Path]) -> Theme:
        if (
            not isinstance(theme_id, str)
            or not theme_id
            or "\0" in theme_id
            or Path(theme_id).name != theme_id
            or theme_id in {".", ".."}
        ):
            raise ThemeValidationError(f"Invalid theme identifier: {theme_id!r}")
        failures: list[str] = []
        for directory in directories:
            path = directory / theme_id / "theme.toml"
            try:
                path.lstat()
                return self._load_file(path, expected_id=theme_id)
            except FileNotFoundError:
                continue
            except (OSError, ThemeValidationError) as error:
                failures.append(f"{path}: {error}")
                LOGGER.warning("Ignoring invalid theme %s: %s", path, error)
        if failures:
            raise ThemeValidationError(" | ".join(failures))
        raise ThemeNotFoundError(f"Theme {theme_id!r} was not found")

    def _load_file(self, path: Path, *, expected_id: str | None = None) -> Theme:
        try:
            document = self.files.read_toml(path)
        except FileReadError as error:
            raise ThemeValidationError(f"Could not read theme {path}: {error}") from error
        theme = Theme.from_mapping(document.unwrap(), path)
        if expected_id is not None and theme.meta.id != expected_id:
            raise ThemeValidationError(
                f"Theme ID {theme.meta.id!r} does not match directory {expected_id!r}"
            )
        return theme

    def _load_bundled(self) -> Theme:
        resource = files("drarchy_core").joinpath("resources", DEFAULT_THEME_ID, "theme.toml")
        try:
            data = resource.read_text(encoding="utf-8")
        except FileNotFoundError:
            # A source checkout uses its canonical file directly.
            checkout = Path(__file__).resolve().parents[4]
            return self._load_file(
                checkout / "themes" / DEFAULT_THEME_ID / "theme.toml",
                expected_id=DEFAULT_THEME_ID,
            )
        except (OSError, UnicodeError) as error:
            raise ThemeValidationError(f"Could not read the bundled theme: {error}") from error
        try:
            theme = Theme.from_mapping(tomlkit.parse(data).unwrap(), Path(str(resource)))
        except tomlkit.exceptions.ParseError as error:
            raise ThemeValidationError(f"Invalid bundled theme TOML: {error}") from error
        if theme.meta.id != DEFAULT_THEME_ID:
            raise ThemeValidationError(f"Unexpected bundled theme ID: {theme.meta.id!r}")
        return theme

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

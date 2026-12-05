"""Comment-preserving management of Drarchy's ``settings.toml``."""

from __future__ import annotations

import logging
from collections.abc import Mapping, MutableMapping
from copy import deepcopy
from pathlib import Path
from typing import Any, Final

import tomlkit
from tomlkit import TOMLDocument

from drarchy_core.backup import BackupManager, BackupRecord
from drarchy_core.exceptions import (
    ConfigError,
    ConfigParseError,
    ConfigValidationError,
    FileReadError,
)
from drarchy_core.files import FileManager
from drarchy_core.models.settings import DEFAULT_SETTINGS, Settings
from drarchy_core.paths import PathManager

LOGGER = logging.getLogger(__name__)
_MISSING: Final = object()


class ConfigManager:
    """Load, validate, update, and atomically save Drarchy settings."""

    def __init__(
        self,
        paths: PathManager,
        *,
        file_manager: FileManager | None = None,
        backup_manager: BackupManager | None = None,
        defaults: Mapping[str, Any] | None = None,
    ) -> None:
        self.paths = paths
        self.files = file_manager or FileManager()
        self.backups = backup_manager or BackupManager(paths, self.files)
        self.defaults = deepcopy(dict(defaults or DEFAULT_SETTINGS))
        self._document: TOMLDocument | None = None
        self._explicit_document: dict[str, Any] = {}
        self._overridden_keys: set[str] = set()

    @property
    def path(self) -> Path:
        """Return the configured settings path."""

        return self.paths.settings_file

    @property
    def document(self) -> TOMLDocument:
        """Return the loaded document, loading it on first access."""

        return self._document if self._document is not None else self.load()

    def load(self) -> TOMLDocument:
        """Load settings, fill missing defaults in memory, and validate them."""

        if self.path.exists():
            try:
                document = self.files.read_toml(self.path)
            except FileReadError as error:
                raise ConfigParseError(
                    f"Could not load settings from {self.path}: {error}"
                ) from error
            self._explicit_document = deepcopy(document.unwrap())
        else:
            document = tomlkit.document()
            self._explicit_document = {}

        self._merge_missing(document, self.defaults)
        self.validate(document)
        self._document = document
        self._overridden_keys.clear()
        return document

    def reload(self) -> TOMLDocument:
        """Discard in-memory changes and reload settings from disk."""

        self._document = None
        return self.load()

    def save(self, *, create_backup: bool = True) -> Path:
        """Validate and atomically persist the current document."""

        document = self.document
        self.validate(document)
        if create_backup and self.path.exists():
            self.create_backup()
        try:
            saved_path = self.files.write_toml(self.path, document, mode=0o600)
        except Exception as error:
            if isinstance(error, ConfigError):
                raise
            raise ConfigError(f"Could not save settings to {self.path}: {error}") from error
        self._explicit_document = deepcopy(document.unwrap())
        self._overridden_keys.clear()
        LOGGER.info("Saved settings to %s", saved_path)
        return saved_path

    def get(self, dotted_key: str, default: Any = _MISSING) -> Any:
        """Read a value using a dotted key such as ``appearance.theme``."""

        current: Any = self.document
        for part in self._key_parts(dotted_key):
            if not isinstance(current, Mapping) or part not in current:
                if default is _MISSING:
                    raise KeyError(dotted_key)
                return default
            current = current[part]
        return current.unwrap() if hasattr(current, "unwrap") else current

    def set(self, dotted_key: str, value: Any, *, save: bool = False) -> None:
        """Set a nested value after validating all known settings."""

        candidate = tomlkit.parse(tomlkit.dumps(self.document))
        parts = self._key_parts(dotted_key)
        current: MutableMapping[str, Any] = candidate
        for part in parts[:-1]:
            child = current.get(part)
            if child is None:
                child = tomlkit.table()
                current[part] = child
            if not isinstance(child, MutableMapping):
                raise ConfigValidationError(f"Cannot set {dotted_key!r}: {part!r} is not a table")
            current = child
        try:
            current[parts[-1]] = value
        except (TypeError, ValueError) as error:
            raise ConfigValidationError(
                f"Value for setting {dotted_key!r} cannot be represented in TOML: {error}"
            ) from error
        self.validate(candidate)
        self._document = candidate
        self._overridden_keys.add(dotted_key)
        if save:
            self.save()

    def is_explicit(self, dotted_key: str) -> bool:
        """Return whether a key existed on disk rather than coming from defaults."""

        if dotted_key in self._overridden_keys:
            return True
        current: Any = self._explicit_document
        for part in self._key_parts(dotted_key):
            if not isinstance(current, Mapping) or part not in current:
                return False
            current = current[part]
        return True

    def validate(self, document: Mapping[str, Any] | None = None) -> Settings:
        """Validate known values and return their typed representation."""

        source = document if document is not None else self.document
        plain = source.unwrap() if hasattr(source, "unwrap") else dict(source)
        return Settings.from_mapping(plain)

    def as_settings(self) -> Settings:
        """Return the current known settings as immutable dataclasses."""

        return self.validate()

    def reset(self, *, save: bool = True, create_backup: bool = True) -> TOMLDocument:
        """Reset all settings to defaults, optionally persisting the result."""

        document = tomlkit.document()
        self._merge_missing(document, self.defaults)
        self.validate(document)
        self._document = document
        self._overridden_keys.clear()
        if save:
            self.save(create_backup=create_backup)
        return document

    def create_backup(self) -> BackupRecord:
        """Create a timestamped backup of the current settings file."""

        if not self.path.exists() and not self.path.is_symlink():
            raise ConfigError(f"Cannot back up missing settings file: {self.path}")
        try:
            return self.backups.create_backup(self.path, label="settings")
        except Exception as error:
            raise ConfigError(f"Could not back up settings: {error}") from error

    @classmethod
    def _merge_missing(cls, target: MutableMapping[str, Any], defaults: Mapping[str, Any]) -> None:
        for key, default_value in defaults.items():
            if key not in target:
                target[key] = deepcopy(default_value)
                continue
            current = target[key]
            if isinstance(default_value, Mapping) and isinstance(current, MutableMapping):
                cls._merge_missing(current, default_value)

    @staticmethod
    def _key_parts(dotted_key: str) -> tuple[str, ...]:
        parts = tuple(dotted_key.split("."))
        if not parts or any(not part for part in parts):
            raise ValueError(f"Invalid dotted setting key: {dotted_key!r}")
        return parts

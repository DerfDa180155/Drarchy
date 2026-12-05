"""Comment-preserving management of Drarchy's ``settings.toml``."""

from __future__ import annotations

import logging
from collections.abc import Mapping, MutableMapping
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import tomlkit
from tomlkit import TOMLDocument

from drarchy_core.backup import BackupManager, BackupRecord
from drarchy_core.exceptions import (
    BackupError,
    ConfigCommitError,
    ConfigConflictError,
    ConfigError,
    ConfigParseError,
    ConfigValidationError,
    FileCommitError,
    FileOperationError,
    ThemeValidationError,
)
from drarchy_core.files import FileManager
from drarchy_core.models.settings import DEFAULT_SETTINGS, Settings
from drarchy_core.models.theme import validate_override_changes
from drarchy_core.paths import PathManager

LOGGER = logging.getLogger(__name__)
_MISSING: Final = object()


@dataclass(frozen=True)
class _Edit:
    parts: tuple[str, ...]
    value: Any = _MISSING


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
        self.defaults = deepcopy(dict(DEFAULT_SETTINGS if defaults is None else defaults))
        self._document: TOMLDocument | None = None
        self._explicit = tomlkit.document()
        self._baseline: dict[str, Any] = {}
        self._edits: list[_Edit] = []
        self._reset_pending = False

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

        explicit = self._parse(self._read_bytes(self.path))
        self._set_state(explicit, [])
        self._reset_pending = False
        return self.document

    def reload(self) -> TOMLDocument:
        """Discard in-memory changes and reload settings from disk."""

        return self.load()

    def save(self, *, create_backup: bool = True) -> Path:
        """Apply pending edits to the latest file under a single destination lock."""
        edits = [*self._edits, *self._direct_edits()]
        try:
            with self.files._locked_destination(self.path) as destination:
                self.files._existing_mode(destination)
                original = self._read_bytes(destination)
                explicit = tomlkit.document() if self._reset_pending else self._parse(original)
                previous = explicit.unwrap()
                for edit in edits:
                    self._apply(explicit, edit)
                self._validate_changes(previous, explicit)
                if original is not None and not edits and not self._reset_pending:
                    self._set_state(explicit, [])
                    return self.path

                def check_snapshot() -> None:
                    self.files._existing_mode(destination)
                    if self._read_bytes(destination) != original:
                        raise ConfigConflictError(f"Settings changed during save: {self.path}")

                if create_backup and original is not None:
                    backup = self._create_backup_unlocked(destination)
                    if self._read_bytes(backup.path / "payload") != original:
                        raise ConfigConflictError(f"Settings changed during backup: {self.path}")
                try:
                    self.files._write_text_locked(
                        destination,
                        tomlkit.dumps(explicit),
                        mode=0o600,
                        before_publish=check_snapshot,
                    )
                except FileCommitError as error:
                    self._set_state(explicit, [])
                    self._reset_pending = False
                    raise ConfigCommitError(str(error)) from error
                self._set_state(explicit, [])
                self._reset_pending = False
        except FileOperationError as error:
            raise ConfigError(f"Could not save settings to {self.path}: {error}") from error
        LOGGER.info("Saved settings to %s", self.path)
        return self.path

    def get(self, dotted_key: str, default: Any = _MISSING) -> Any:
        """Read a value using a dotted key such as ``appearance.theme``."""

        current = self._lookup(self.document, self._key_parts(dotted_key))
        if current is _MISSING:
            if default is _MISSING:
                raise KeyError(dotted_key)
            return default
        return current.unwrap() if hasattr(current, "unwrap") else current

    def set(self, dotted_key: str, value: Any, *, save: bool = False) -> None:
        """Set a nested value or replace an explicit table."""
        self._stage(_Edit(self._key_parts(dotted_key), deepcopy(value)))
        if save:
            self.save()

    def remove(self, dotted_key: str, *, save: bool = False) -> bool:
        """Remove an override or subtree so missing values use their defaults."""
        if not self.is_explicit(dotted_key):
            return False
        self._stage(_Edit(self._key_parts(dotted_key)))
        if save:
            self.save()
        return True

    def is_explicit(self, dotted_key: str) -> bool:
        """Return whether a value was stored or explicitly staged."""
        parts = self._key_parts(dotted_key)
        edits = self._direct_edits()
        explicit = self._explicit
        if edits:
            explicit = deepcopy(explicit)
            for edit in edits:
                self._apply(explicit, edit)
        return self._lookup(explicit, parts) is not _MISSING

    def validate(self, document: Mapping[str, Any] | None = None) -> Settings:
        """Validate known values and return their typed representation."""

        source = document if document is not None else self.document
        plain = source.unwrap() if hasattr(source, "unwrap") else dict(source)
        return Settings.from_mapping(plain)

    def as_settings(self) -> Settings:
        """Return the current known settings as immutable dataclasses."""

        return self.validate()

    def reset(self, *, save: bool = True, create_backup: bool = True) -> TOMLDocument:
        """Clear all explicit settings and use defaults, optionally saving."""
        self._set_state(tomlkit.document(), [])
        self._reset_pending = True
        if save:
            self.save(create_backup=create_backup)
        return self.document

    def create_backup(self) -> BackupRecord:
        """Create a timestamped backup of the current settings file."""

        try:
            with self.files._locked_destination(self.path, allow_leaf_symlink=True) as destination:
                return self._create_backup_unlocked(destination)
        except FileOperationError as error:
            raise ConfigError(f"Could not back up settings: {error}") from error

    def _create_backup_unlocked(self, path: Path) -> BackupRecord:
        try:
            return self.backups.create_backup(path, label="settings")
        except BackupError as error:
            raise ConfigError(f"Could not back up settings: {error}") from error

    @staticmethod
    def _read_bytes(path: Path) -> bytes | None:
        try:
            if not path.is_file():
                path.stat()  # Distinguish an absent file from a non-regular file.
                raise OSError("expected a regular file")
            return path.read_bytes()
        except FileNotFoundError:
            return None
        except OSError as error:
            raise ConfigParseError(f"Could not load settings from {path}: {error}") from error

    def _parse(self, data: bytes | None) -> TOMLDocument:
        if data is None:
            return tomlkit.document()
        try:
            return tomlkit.parse(data.decode("utf-8"))
        except (UnicodeError, tomlkit.exceptions.ParseError) as error:
            raise ConfigParseError(f"Could not load settings from {self.path}: {error}") from error

    def _effective(self, explicit: TOMLDocument) -> TOMLDocument:
        resolved = deepcopy(explicit)
        self._merge_missing(resolved, self.defaults)
        return resolved

    def _set_state(self, explicit: TOMLDocument, edits: list[_Edit]) -> None:
        resolved = self._effective(explicit)
        self.validate(resolved)
        self._explicit = explicit
        self._document = resolved
        self._baseline = resolved.unwrap()
        self._edits = edits

    def _validate_changes(self, before: Mapping[str, Any], explicit: TOMLDocument) -> None:
        self.validate(self._effective(explicit))
        key = ("appearance", "overrides")
        old = self._lookup(before, key)
        new = self._lookup(explicit.unwrap(), key)
        if new is not _MISSING:
            try:
                validate_override_changes(old, new)
            except ThemeValidationError as error:
                raise ConfigValidationError(f"Invalid theme override: {error}") from error

    def _stage(self, edit: _Edit) -> None:
        direct = self._direct_edits()
        candidate = deepcopy(self._explicit)
        for change in (*direct, edit):
            self._apply(candidate, change)
        self._validate_changes(self._explicit.unwrap(), candidate)
        self._set_state(candidate, [*self._edits, *direct, edit])

    def _direct_edits(self) -> list[_Edit]:
        current = self.document.unwrap()
        return self._diff(self._baseline, current)

    @classmethod
    def _diff(
        cls, before: Mapping[str, Any], after: Mapping[str, Any], parent: tuple[str, ...] = ()
    ) -> list[_Edit]:
        edits: list[_Edit] = []
        for key in dict.fromkeys((*before, *after)):
            parts = (*parent, key)
            previous, value = before.get(key, _MISSING), after.get(key, _MISSING)
            if isinstance(previous, Mapping) and isinstance(value, Mapping):
                edits.extend(cls._diff(previous, value, parts))
            elif type(previous) is not type(value) or repr(previous) != repr(value):
                edits.append(_Edit(parts, value))
        return edits

    @staticmethod
    def _lookup(current: Any, parts: tuple[str, ...]) -> Any:
        for part in parts:
            if not isinstance(current, Mapping) or part not in current:
                return _MISSING
            current = current[part]
        return current

    @staticmethod
    def _apply(document: TOMLDocument, edit: _Edit) -> None:
        current: MutableMapping[str, Any] = document
        dotted_key = ".".join(edit.parts)
        for part in edit.parts[:-1]:
            child = current.get(part)
            if not isinstance(child, MutableMapping):
                if edit.value is _MISSING:
                    return
                if child is not None:
                    raise ConfigValidationError(
                        f"Cannot set {dotted_key!r}: {part!r} is not a table"
                    )
                child = tomlkit.table()
                current[part] = child
            current = child
        key = edit.parts[-1]
        if edit.value is _MISSING:
            current.pop(key, None)
            return
        try:
            current[key] = deepcopy(edit.value)
        except (TypeError, ValueError, tomlkit.exceptions.TOMLKitError) as error:
            raise ConfigValidationError(
                f"Invalid TOML value for {dotted_key!r}: {error}"
            ) from error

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

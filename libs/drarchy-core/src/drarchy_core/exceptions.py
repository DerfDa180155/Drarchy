"""Exception hierarchy for :mod:`drarchy_core`."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from drarchy_core.commands import CommandResult


class DrarchyError(Exception):
    """Base class for all errors raised by Drarchy Core."""


class FileOperationError(DrarchyError):
    """A filesystem operation could not be completed safely."""


class FileReadError(FileOperationError):
    """A file could not be read or decoded."""


class AtomicWriteError(FileOperationError):
    """An atomic write failed before the destination could be replaced."""


class FileCommitError(FileOperationError):
    """The destination was published but post-commit synchronization failed."""

    def __init__(self, path: Path) -> None:
        self.path = path
        super().__init__(f"Changes to {path} were published but could not be synchronized")


class UnsafePathError(FileOperationError):
    """An operation was refused because a path could damage a symbolic link."""


class BackupError(DrarchyError):
    """A backup could not be created, inspected, or restored."""


class BackupCommitError(BackupError):
    """A restore was published but post-commit synchronization failed."""


class ConfigError(DrarchyError):
    """Base class for configuration errors."""


class ConfigParseError(ConfigError):
    """A configuration file contains invalid TOML."""


class ConfigValidationError(ConfigError):
    """A configuration value does not satisfy the settings schema."""


class ConfigConflictError(ConfigError):
    """An external write changed the settings during a transaction."""


class ConfigCommitError(ConfigError):
    """Settings were published but post-commit synchronization failed."""


class ThemeError(DrarchyError):
    """Base class for theme errors."""


class ThemeNotFoundError(ThemeError):
    """A requested theme could not be found."""


class ThemeValidationError(ThemeError):
    """A theme is missing required data or contains invalid values."""


class CommandError(DrarchyError):
    """Base class for command execution errors."""


class CommandDecodeError(CommandError):
    """Command output could not be decoded as UTF-8."""


class CommandExecutionError(CommandError):
    """A command completed with a non-zero exit status."""

    def __init__(self, result: CommandResult) -> None:
        self.result = result
        super().__init__(f"Command exited with status {result.returncode}")


class CommandTimeoutError(CommandError):
    """A command exceeded its configured timeout."""

    def __init__(self, args: tuple[str, ...], timeout: float | None) -> None:
        self.args_list = args
        self.timeout = timeout
        super().__init__(f"Command timed out after {timeout} seconds")

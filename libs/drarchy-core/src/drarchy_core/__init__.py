"""GUI-independent core services for Drarchy applications."""

from drarchy_core.backup import BackupManager, BackupRecord
from drarchy_core.commands import CommandResult, CommandRunner
from drarchy_core.config import ConfigManager
from drarchy_core.paths import PathManager
from drarchy_core.theme import DEFAULT_THEME_ID, ThemeManager

__all__ = [
    "DEFAULT_THEME_ID",
    "BackupManager",
    "BackupRecord",
    "CommandResult",
    "CommandRunner",
    "ConfigManager",
    "PathManager",
    "ThemeManager",
]

__version__ = "0.1.0"

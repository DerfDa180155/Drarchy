"""GUI-independent core services for Drarchy applications."""

from drarchy_core.backup import BackupManager, BackupRecord, BackupRetention
from drarchy_core.commands import CommandResult, CommandRunner
from drarchy_core.config import ConfigManager
from drarchy_core.models.theme import Theme, parse_hex_color
from drarchy_core.paths import PathManager
from drarchy_core.theme import DEFAULT_THEME_ID, ThemeManager, ThemeResolution, ThemeResolutionStage

__all__ = [
    "DEFAULT_THEME_ID",
    "BackupManager",
    "BackupRecord",
    "BackupRetention",
    "CommandResult",
    "CommandRunner",
    "ConfigManager",
    "PathManager",
    "Theme",
    "ThemeManager",
    "ThemeResolution",
    "ThemeResolutionStage",
    "parse_hex_color",
]

__version__ = "0.1.0"

"""XDG-compliant path discovery for Drarchy applications."""

from __future__ import annotations

from pathlib import Path
from typing import Final

from platformdirs import PlatformDirs

APP_NAME: Final = "drarchy"
DEFAULT_SYSTEM_DATA_DIR: Final = Path("/usr/share/drarchy")


class PathManager:
    """Resolve all paths used by Drarchy Core.

    Every user path can be injected. Tests and development tools should use
    explicit temporary paths so that a real user configuration cannot be
    changed accidentally.
    """

    def __init__(
        self,
        *,
        config_dir: str | Path | None = None,
        data_dir: str | Path | None = None,
        state_dir: str | Path | None = None,
        cache_dir: str | Path | None = None,
        system_data_dir: str | Path = DEFAULT_SYSTEM_DATA_DIR,
        development_root: str | Path | None = None,
    ) -> None:
        dirs = PlatformDirs(APP_NAME, appauthor=False, roaming=False)
        self.config_dir = self._path(config_dir or dirs.user_config_path)
        self.data_dir = self._path(data_dir or dirs.user_data_path)
        self.state_dir = self._path(state_dir or dirs.user_state_path)
        self.cache_dir = self._path(cache_dir or dirs.user_cache_path)
        self.system_data_dir = self._path(system_data_dir)
        self.development_root = (
            self._path(development_root) if development_root is not None else None
        )

    @staticmethod
    def _path(value: str | Path) -> Path:
        return Path(value).expanduser()

    @property
    def settings_file(self) -> Path:
        """Return the main user settings file."""

        return self.config_dir / "settings.toml"

    @property
    def desktop_config_dir(self) -> Path:
        """Return the configuration root shared by Drarchy and desktop services."""

        return self.config_dir.parent

    @property
    def user_themes_dir(self) -> Path:
        """Return the per-user theme directory."""

        return self.data_dir / "themes"

    @property
    def backups_dir(self) -> Path:
        """Return the persistent backup directory."""

        return self.state_dir / "backups"

    @property
    def system_themes_dir(self) -> Path:
        """Return the system-wide theme directory."""

        return self.system_data_dir / "themes"

    @property
    def development_themes_dir(self) -> Path | None:
        """Return the explicitly configured repository theme directory."""

        if self.development_root is None:
            return None
        return self.development_root / "themes"

    @property
    def theme_directories(self) -> tuple[Path, ...]:
        """Return theme directories in ascending priority order.

        Later entries override themes with the same identifier from earlier
        entries: system, user, then an explicitly configured development tree.
        """

        paths = [self.system_themes_dir, self.user_themes_dir]
        if self.development_themes_dir is not None:
            paths.append(self.development_themes_dir)
        return tuple(paths)

    def create_user_directories(self) -> None:
        """Create Drarchy's user-owned XDG directories on demand."""

        for path in (
            self.config_dir,
            self.data_dir,
            self.user_themes_dir,
            self.state_dir,
            self.backups_dir,
            self.cache_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)

    def __repr__(self) -> str:
        return (
            "PathManager("
            f"config_dir={self.config_dir!r}, data_dir={self.data_dir!r}, "
            f"state_dir={self.state_dir!r}, cache_dir={self.cache_dir!r}, "
            f"system_data_dir={self.system_data_dir!r}, "
            f"development_root={self.development_root!r})"
        )

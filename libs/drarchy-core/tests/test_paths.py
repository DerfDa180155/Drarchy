"""Tests for XDG path handling."""

from __future__ import annotations

from pathlib import Path

from drarchy_core.paths import PathManager


def test_explicit_paths_and_theme_priority(tmp_path: Path) -> None:
    paths = PathManager(
        config_dir=tmp_path / "cfg",
        data_dir=tmp_path / "share",
        state_dir=tmp_path / "state",
        cache_dir=tmp_path / "cache",
        system_data_dir=tmp_path / "usr-share",
        development_root=tmp_path / "repo",
    )

    assert paths.settings_file == tmp_path / "cfg/settings.toml"
    assert paths.backups_dir == tmp_path / "state/backups"
    assert paths.theme_directories == (
        tmp_path / "usr-share/themes",
        tmp_path / "share/themes",
        tmp_path / "repo/themes",
    )


def test_xdg_environment_is_respected(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg-state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg-cache"))

    paths = PathManager(system_data_dir=tmp_path / "system")

    assert paths.config_dir == tmp_path / "xdg-config/drarchy"
    assert paths.data_dir == tmp_path / "xdg-data/drarchy"
    assert paths.state_dir == tmp_path / "xdg-state/drarchy"
    assert paths.cache_dir == tmp_path / "xdg-cache/drarchy"


def test_create_user_directories(paths: PathManager) -> None:
    paths.create_user_directories()

    assert paths.config_dir.is_dir()
    assert paths.user_themes_dir.is_dir()
    assert paths.backups_dir.is_dir()
    assert paths.cache_dir.is_dir()

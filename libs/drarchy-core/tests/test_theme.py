"""Tests for theme discovery, priority, validation, and fallback."""

from __future__ import annotations

from pathlib import Path

import pytest
import tomlkit

from drarchy_core.config import ConfigManager
from drarchy_core.exceptions import ThemeValidationError
from drarchy_core.files import FileManager
from drarchy_core.paths import PathManager
from drarchy_core.theme import ThemeManager


def _install_theme(source: Path, directory: Path, *, name: str) -> Path:
    document = tomlkit.parse(source.read_text())
    document["meta"]["name"] = name
    destination = directory / "drarchy-midnight/theme.toml"
    FileManager().write_toml(destination, document)
    return destination


def test_repository_theme_matches_existing_palette(repo_root: Path, paths: PathManager) -> None:
    paths = PathManager(
        config_dir=paths.config_dir,
        data_dir=paths.data_dir,
        state_dir=paths.state_dir,
        cache_dir=paths.cache_dir,
        system_data_dir=paths.system_data_dir,
        development_root=repo_root,
    )
    manager = ThemeManager(paths, ConfigManager(paths))

    theme = manager.load_theme("drarchy-midnight")

    assert theme.colors.background == "#0B1020"
    assert theme.colors.primary == "#61D6FF"
    assert theme.window.gaps_inner == 5
    assert theme.window.gaps_outer == 20
    assert theme.fonts.mono == "JetBrainsMono Nerd Font"
    assert theme.wallpaper_path is not None
    assert theme.has_wallpaper is False


def test_theme_priority_is_development_over_user_over_system(
    repo_root: Path, paths: PathManager
) -> None:
    source = repo_root / "themes/drarchy-midnight/theme.toml"
    _install_theme(source, paths.system_themes_dir, name="System")
    _install_theme(source, paths.user_themes_dir, name="User")
    assert paths.development_themes_dir is not None
    _install_theme(source, paths.development_themes_dir, name="Development")

    manager = ThemeManager(paths, ConfigManager(paths))

    assert manager.load_theme("drarchy-midnight").meta.name == "Development"


def test_missing_active_theme_falls_back_to_default(repo_root: Path, paths: PathManager) -> None:
    source = repo_root / "themes/drarchy-midnight/theme.toml"
    _install_theme(source, paths.system_themes_dir, name="Fallback")
    config = ConfigManager(paths)
    config.set("appearance.theme", "missing-theme")

    theme = ThemeManager(paths, config).get_active_theme()

    assert theme.meta.id == "drarchy-midnight"
    assert theme.meta.name == "Fallback"


def test_invalid_theme_is_rejected(repo_root: Path, paths: PathManager) -> None:
    source = repo_root / "themes/drarchy-midnight/theme.toml"
    destination = _install_theme(source, paths.system_themes_dir, name="Broken")
    document = tomlkit.parse(destination.read_text())
    document["colors"]["primary"] = "not-a-color"
    FileManager().write_toml(destination, document)

    manager = ThemeManager(paths, ConfigManager(paths))

    with pytest.raises(ThemeValidationError, match=r"colors\.primary"):
        manager.validate_theme(destination)
    assert manager.find_themes() == {}


def test_user_overrides_take_priority(repo_root: Path, paths: PathManager) -> None:
    source = repo_root / "themes/drarchy-midnight/theme.toml"
    _install_theme(source, paths.system_themes_dir, name="Default")
    config = ConfigManager(paths)
    config.set("appearance.overrides.ui.radius", 18)
    config.set("appearance.overrides.colors.primary", "#112233")
    config.set("desktop.animations", False)

    theme = ThemeManager(paths, config).get_active_theme()

    assert theme.ui.radius == 18
    assert theme.colors.primary == "#112233"
    assert theme.effects.animations is False


def test_setting_theme_only_updates_settings(repo_root: Path, paths: PathManager) -> None:
    source = repo_root / "themes/drarchy-midnight/theme.toml"
    _install_theme(source, paths.system_themes_dir, name="Default")
    unrelated = paths.config_dir.parent / "hyprland.lua"
    unrelated.write_text("unchanged")
    config = ConfigManager(paths)

    ThemeManager(paths, config).set_active_theme("drarchy-midnight")

    assert config.get("appearance.theme") == "drarchy-midnight"
    assert unrelated.read_text() == "unchanged"

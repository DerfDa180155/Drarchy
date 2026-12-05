"""Tests for theme discovery, priority, validation, and fallback."""

from __future__ import annotations

from pathlib import Path

import pytest
import tomlkit

from drarchy_core.config import ConfigManager
from drarchy_core.exceptions import ConfigValidationError, ThemeValidationError
from drarchy_core.files import FileManager
from drarchy_core.models.theme import parse_hex_color
from drarchy_core.paths import PathManager
from drarchy_core.theme import ThemeManager, ThemeResolutionStage


def _install_theme(
    source: Path,
    directory: Path,
    *,
    name: str,
    theme_id: str = "drarchy-midnight",
    animations: bool = True,
) -> Path:
    document = tomlkit.parse(source.read_text())
    document["meta"]["id"] = theme_id
    document["meta"]["name"] = name
    document["effects"]["animations"] = animations
    destination = directory / theme_id / "theme.toml"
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
    assert theme.has_wallpaper is theme.wallpaper_path.is_file()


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


def test_missing_wallpaper_is_optional(repo_root: Path, paths: PathManager) -> None:
    source = repo_root / "themes/drarchy-midnight/theme.toml"
    path = _install_theme(source, paths.user_themes_dir, name="No wallpaper")
    theme = ThemeManager(paths, ConfigManager(paths)).validate_theme(path)
    assert not theme.has_wallpaper
    assert theme.wallpaper_path is not None
    theme.wallpaper_path.touch()
    assert theme.has_wallpaper


def test_gallery_preview_and_switch_use_theme_defaults_after_saving_and_reload(
    repo_root: Path, paths: PathManager
) -> None:
    source = repo_root / "themes/drarchy-midnight/theme.toml"
    _install_theme(source, paths.system_themes_dir, name="Midnight")
    _install_theme(source, paths.user_themes_dir, name="Still", theme_id="still", animations=False)
    config = ConfigManager(paths)
    manager = ThemeManager(paths, config)
    assert manager.preview_theme("still").effects.animations is False
    assert config.get("appearance.theme") == "drarchy-midnight"
    assert not paths.settings_file.exists()

    config.set("applications.browser", "librewolf", save=True)
    config.reload()
    assert manager.set_active_theme("still").effects.animations is False
    config.reload()
    assert manager.get_active_theme().effects.animations is False
    config.set("desktop.animations", True, save=True)
    assert manager.get_active_theme().effects.animations is True
    config.remove("desktop.animations", save=True)
    config.reload()
    assert manager.get_active_theme().effects.animations is False
    assert manager.set_active_theme("drarchy-midnight").effects.animations is True


def test_invalid_existing_override_uses_selected_theme_without_overrides(
    repo_root: Path, paths: PathManager, caplog
) -> None:
    source = repo_root / "themes/drarchy-midnight/theme.toml"
    _install_theme(source, paths.user_themes_dir, name="Still", theme_id="still", animations=False)
    original = "[appearance]\ntheme = 'still'\n[appearance.overrides.colors]\nprimary = 'invalid'\n"
    FileManager().atomic_write_text(paths.settings_file, original)
    config = ConfigManager(paths)
    manager = ThemeManager(paths, config)
    with pytest.raises(ThemeValidationError, match=r"colors\.primary"):
        manager.get_active_theme(strict=True)

    resolution = manager.resolve_active_theme()
    assert resolution.stage == ThemeResolutionStage.SELECTED_WITHOUT_OVERRIDES
    assert resolution.used_fallback
    assert resolution.requested_id == "still"
    assert resolution.theme.meta.id == "still"
    assert resolution.theme.effects.animations is False
    assert any("colors.primary" in warning for warning in resolution.warnings)
    assert "Ignoring user overrides" in caplog.text
    assert paths.settings_file.read_text() == original
    config.set("applications.browser", "librewolf", save=True)
    assert config.get("appearance.overrides.colors.primary") == "invalid"
    config.remove("appearance.overrides.colors.primary", save=True)
    assert not manager.resolve_active_theme().used_fallback


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("appearance.overrides.colors.primary", "invalid"),
        ("appearance.overrides", {"ui": {"radius": -1}}),
        ("appearance", {"overrides": {"window": {"active_opacity": 2}}}),
        ("appearance.overrides", "invalid"),
    ],
)
def test_invalid_new_overrides_cannot_be_saved(paths: PathManager, key: str, value: object) -> None:
    config = ConfigManager(paths)
    with pytest.raises(ConfigValidationError, match="Invalid theme override"):
        config.set(key, value, save=True)
    assert not paths.settings_file.exists()
    assert not config.is_explicit("appearance.overrides")


def test_canonical_fallback_ignores_user_theme_and_overrides(
    repo_root: Path, paths: PathManager
) -> None:
    source = repo_root / "themes/drarchy-midnight/theme.toml"
    _install_theme(source, paths.system_themes_dir, name="Canonical")
    _install_theme(source, paths.user_themes_dir, name="User Midnight")
    config = ConfigManager(paths)
    config.set("appearance.theme", "missing")
    config.set("appearance.overrides.ui.radius", 22)
    resolution = ThemeManager(paths, config).resolve_active_theme()
    assert resolution.stage == ThemeResolutionStage.CANONICAL
    assert resolution.theme.meta.name == "Canonical"
    assert resolution.theme.ui.radius == 10
    assert config.get("appearance.theme") == "missing"


def test_broken_midnight_uses_bundled_fallback(paths: PathManager) -> None:
    broken = paths.user_themes_dir / "drarchy-midnight/theme.toml"
    FileManager().atomic_write_text(broken, "broken")
    manager = ThemeManager(paths, ConfigManager(paths))
    with pytest.raises(ThemeValidationError):
        manager.get_active_theme(strict=True)
    resolution = manager.resolve_active_theme()
    assert resolution.stage == ThemeResolutionStage.BUNDLED
    assert resolution.theme.meta.id == "drarchy-midnight"
    assert resolution.theme.source_path != broken
    assert manager.find_themes(include_bundled=True)["drarchy-midnight"] == resolution.theme


def test_malformed_settings_use_canonical_theme_without_overrides(paths: PathManager) -> None:
    FileManager().atomic_write_text(paths.settings_file, "corrupt")
    resolution = ThemeManager(paths, ConfigManager(paths)).resolve_active_theme()
    assert resolution.requested_id is None
    assert resolution.stage == ThemeResolutionStage.BUNDLED
    assert "Could not load settings" in resolution.warnings[0]
    assert paths.settings_file.read_text() == "corrupt"


@pytest.mark.parametrize("theme_id", ["../outside", "invalid\0theme"])
def test_invalid_selected_theme_identifier_does_not_prevent_startup(
    paths: PathManager, theme_id: str
) -> None:
    config = ConfigManager(paths)
    config.set("appearance.theme", theme_id)
    manager = ThemeManager(paths, config)
    with pytest.raises(ThemeValidationError, match="Invalid theme identifier"):
        manager.get_active_theme(strict=True)
    assert manager.resolve_active_theme().stage == ThemeResolutionStage.BUNDLED


@pytest.mark.parametrize("version", [True, 1.0, "1"])
def test_theme_schema_version_must_be_an_integer(
    repo_root: Path, paths: PathManager, version: object
) -> None:
    source = repo_root / "themes/drarchy-midnight/theme.toml"
    data = tomlkit.parse(source.read_text())
    data["schema_version"] = version
    theme_file = paths.data_dir / "theme.toml"
    FileManager().write_toml(theme_file, data)
    with pytest.raises(ThemeValidationError, match="schema_version"):
        ThemeManager(paths, ConfigManager(paths)).validate_theme(theme_file)


def test_hex_color_alpha_is_last_and_defaults_to_opaque() -> None:
    assert parse_hex_color("#11223380") == (17, 34, 51, 128)
    assert parse_hex_color("#112233") == (17, 34, 51, 255)
    with pytest.raises(ThemeValidationError):
        parse_hex_color("#1234")

"""Verify color generation, backups, and rollback through the desktop Apply entry point."""

import os
from pathlib import Path
from shutil import copytree
from unittest.mock import Mock, call

import pytest

from drarchy_core import (
    CommandResult,
    CommandRunner,
    ConfigManager,
    DesktopThemeManager,
    ThemeManager,
)
from drarchy_core.exceptions import CommandError, ConfigError, ThemeError


@pytest.fixture
def desktop(paths, repo_root: Path) -> DesktopThemeManager:
    paths.development_root = repo_root
    config = ConfigManager(paths)
    commands = Mock(spec=CommandRunner)
    commands.run.return_value = CommandResult((), 0, "", "", 0)
    return DesktopThemeManager(ThemeManager(paths, config), commands=commands)


def test_apply_backs_up_custom_colors_and_reloads_both_services(desktop, repo_root, tmp_path):
    hypr = tmp_path / "linked-hypr"
    copytree(repo_root / "config/hypr", hypr)
    (desktop.config_dir / "hypr").symlink_to(hypr, target_is_directory=True)
    waybar = tmp_path / "waybar"
    copytree(repo_root / "config/waybar", waybar)
    lua, conf, css = (
        hypr / "theme/colors.lua",
        hypr / "theme/colors.conf",
        waybar / "styles/colors.css",
    )

    active = desktop.themes.get_active_theme()
    assert all(
        not status.deviations and not status.problem for status in desktop.color_status(active)
    )
    custom = css.read_text().replace(
        "@define-color primary #61D6FF", "@define-color primary #123456"
    )
    css.write_text(custom)
    (change,) = desktop.color_status(active)[2].deviations
    assert (change.name, change.expected, change.actual) == ("primary", "#61D6FF", "#123456")
    assert css.read_text() == custom
    assert not desktop.config.path.exists()
    assert not desktop.config.paths.backups_dir.exists()
    desktop.commands.run.assert_not_called()

    desktop.config.set("appearance.overrides.colors.primary", "#12345680", save=True)
    desktop.commands.run.side_effect = [
        CommandError("Hyprland socket unavailable"),
        CommandResult((), 0, "", "", 0),
    ]
    (warning,) = desktop.apply("drarchy-light")

    assert "Hyprland" in warning
    assert ConfigManager(desktop.config.paths).get("appearance.theme") == "drarchy-light"
    assert (desktop.config_dir / "hypr").is_symlink()
    assert 'primary = "12345680"' in lua.read_text()
    assert "$primary = rgba(12345680)" in conf.read_text()
    assert "@define-color primary rgba(18, 52, 86, 0.501961);" in css.read_text()
    assert "@define-color surface_transparent alpha(@surface, 0.82);" in css.read_text()
    backups = {
        entry.source: entry.path / "payload" for entry in desktop.config.backups.list_backups()
    }
    assert {lua, conf, css, desktop.config.path} == backups.keys()
    assert backups[css].read_text() == custom
    assert all(
        not status.deviations and not status.problem
        for status in desktop.color_status(desktop.themes.get_active_theme())
    )
    assert desktop.commands.run.call_args_list == [
        call(("hyprctl", "reload"), timeout=2),
        call(("pkill", "-USR2", "-u", str(os.geteuid()), "-x", "waybar"), timeout=2),
    ]


def test_apply_rolls_back_existing_and_new_color_files_if_settings_save_fails(desktop, monkeypatch):
    statuses = desktop.color_status(desktop.themes.get_active_theme())
    lua = statuses[0].path
    lua.parent.mkdir(parents=True)
    original = 'return { primary = "123456" }\n'
    lua.write_text(original)

    def fail_save():
        raise ConfigError("Settings save failed")

    monkeypatch.setattr(desktop.config, "save", fail_save)

    with pytest.raises(ThemeError, match="Settings save failed"):
        desktop.apply("drarchy-light")

    assert lua.read_text() == original
    assert all(not status.path.exists() for status in statuses[1:])
    assert not desktop.config.path.exists()
    assert desktop.themes.get_active_theme().meta.id == "drarchy-midnight"
    desktop.commands.run.assert_not_called()

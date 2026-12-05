"""Tests for settings loading, preservation, validation, and reset."""

from __future__ import annotations

import pytest

from drarchy_core.config import ConfigManager
from drarchy_core.exceptions import ConfigParseError, ConfigValidationError
from drarchy_core.paths import PathManager


def test_missing_file_loads_verified_defaults(paths: PathManager) -> None:
    config = ConfigManager(paths)

    assert config.get("appearance.theme") == "drarchy-midnight"
    assert config.get("desktop.layout") == "dwindle"
    assert config.get("desktop.animations") is True
    assert config.get("input.keyboard.layout") == "de"
    assert config.get("input.mouse.sensitivity") == 0
    assert config.get("input.touchpad.natural_scroll") is False
    assert config.get("power.lock_timeout") == 300
    assert config.get("power.display_timeout") == 330
    assert config.get("power.suspend_timeout") == 1800
    assert config.get("applications.terminal") == "kitty"
    assert config.get("applications.file_manager") == "dolphin"
    assert config.get("applications.browser") == "firefox"
    assert config.get("applications.launcher") == "wofi"
    assert not paths.settings_file.exists()


def test_nested_set_save_and_reload(paths: PathManager) -> None:
    config = ConfigManager(paths)
    config.set("input.mouse.sensitivity", -0.5)
    config.set("custom.nested.value", "preserved")
    config.save(create_backup=False)

    reloaded = ConfigManager(paths)

    assert reloaded.get("input.mouse.sensitivity") == -0.5
    assert reloaded.get("custom.nested.value") == "preserved"


def test_comments_and_unknown_values_survive_save(paths: PathManager) -> None:
    paths.config_dir.mkdir(parents=True)
    paths.settings_file.write_text(
        "# User comment\n"
        "schema_version = 1\n"
        "unknown_root = 'keep-me'\n\n"
        "[appearance]\n"
        "theme = 'drarchy-midnight' # inline comment\n"
    )
    config = ConfigManager(paths)
    config.load()
    config.set("applications.browser", "librewolf")
    config.save(create_backup=False)

    saved = paths.settings_file.read_text()
    assert "# User comment" in saved
    assert "# inline comment" in saved
    assert "unknown_root = 'keep-me'" in saved
    assert 'browser = "librewolf"' in saved


def test_save_creates_backup_for_existing_file(paths: PathManager) -> None:
    config = ConfigManager(paths)
    config.save(create_backup=False)
    config.set("desktop.layout", "master")
    config.save()

    backups = config.backups.list_backups()
    assert len(backups) == 1
    assert backups[0].source == paths.settings_file.absolute()


def test_malformed_toml_raises_clear_error(paths: PathManager) -> None:
    paths.config_dir.mkdir(parents=True)
    paths.settings_file.write_text("[appearance\ntheme = 'broken'")

    with pytest.raises(ConfigParseError, match="Could not load settings"):
        ConfigManager(paths).load()


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("desktop.animations", "yes"),
        ("input.mouse.sensitivity", 2.0),
        ("updates.check_interval_hours", 0),
    ],
)
def test_invalid_known_values_are_rejected(paths: PathManager, key: str, value: object) -> None:
    config = ConfigManager(paths)

    with pytest.raises(ConfigValidationError):
        config.set(key, value)


def test_reset_restores_defaults(paths: PathManager) -> None:
    config = ConfigManager(paths)
    config.set("applications.browser", "librewolf")
    config.reset(save=False)

    assert config.get("applications.browser") == "firefox"

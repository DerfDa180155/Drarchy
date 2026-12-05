"""Tests for settings loading, preservation, validation, and reset."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
import tomlkit

from drarchy_core.config import ConfigManager
from drarchy_core.exceptions import (
    ConfigCommitError,
    ConfigConflictError,
    ConfigParseError,
    ConfigValidationError,
)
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


def test_concurrent_saves_merge_independent_changes_and_back_up_each_snapshot(
    paths: PathManager,
) -> None:
    paths.config_dir.mkdir(parents=True)
    paths.settings_file.write_text("# existing settings\n[custom]\nvalue = 1 # keep\n")
    first, second = ConfigManager(paths), ConfigManager(paths)
    first.set("input.mouse.sensitivity", -0.5)
    second.set("desktop.layout", "master")
    barrier = Barrier(2, timeout=5)

    def save(manager: ConfigManager) -> None:
        barrier.wait()
        manager.save()

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(save, manager) for manager in (first, second)]
        for job in jobs:
            job.result(timeout=10)

    final = ConfigManager(paths)
    assert final.get("input.mouse.sensitivity") == -0.5
    assert final.get("desktop.layout") == "master"
    assert "# keep" in paths.settings_file.read_text()
    newest, oldest = final.backups.list_backups()
    old_data = tomlkit.parse((oldest.path / "payload").read_text())
    new_data = tomlkit.parse((newest.path / "payload").read_text())
    assert set(old_data) == {"custom"}
    assert set(new_data) in ({"custom", "desktop"}, {"custom", "input"})


def test_same_key_last_commit_wins_and_external_comments_survive(paths: PathManager) -> None:
    first, second = ConfigManager(paths), ConfigManager(paths)
    first.set("desktop.layout", "master")
    second.set("desktop.layout", "scrolling")
    first.save()
    with paths.settings_file.open("a") as handle:
        handle.write("# added by another editor\n[extensions]\nplugin = true\n")
    second.save()
    assert second.get("desktop.layout") == "scrolling"
    assert second.get("extensions.plugin") is True
    assert "# added by another editor" in paths.settings_file.read_text()


def test_detects_external_edit_during_save(paths: PathManager, monkeypatch) -> None:
    config = ConfigManager(paths)
    config.set("desktop.layout", "master", save=True)
    config.set("applications.browser", "librewolf")
    original_write = config.files._write_text_locked

    def write_after_external_edit(destination: Path, content: str, **kwargs) -> Path:
        destination.write_text("[desktop]\nlayout = 'scrolling'\n")
        return original_write(destination, content, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(config.files, "_write_text_locked", write_after_external_edit)
        with pytest.raises(ConfigConflictError, match="changed during save"):
            config.save(create_backup=False)
    assert ConfigManager(paths).get("desktop.layout") == "scrolling"
    config.save(create_backup=False)
    assert config.get("desktop.layout") == "scrolling"
    assert config.get("applications.browser") == "librewolf"


def test_invalid_external_document_is_preserved(paths: PathManager) -> None:
    config = ConfigManager(paths)
    config.save()
    config.set("desktop.layout", "master")
    paths.settings_file.write_text("[bad")
    with pytest.raises(ConfigParseError):
        config.save()
    assert paths.settings_file.read_text() == "[bad"
    config.reset()
    assert (config.backups.list_backups()[0].path / "payload").read_text() == "[bad"


def test_implicit_values_remain_implicit_after_save_and_reload(paths: PathManager) -> None:
    config = ConfigManager(paths)
    assert not config.is_explicit("desktop.animations")
    config.set("applications.browser", "librewolf", save=True)
    assert set(tomlkit.parse(paths.settings_file.read_text())) == {"applications"}
    config.reload()
    assert not config.is_explicit("desktop.animations")
    assert config.is_explicit("applications.browser")
    assert not config.is_explicit("applications.terminal")


def test_parent_replacement_removal_reset_and_reload(paths: PathManager) -> None:
    config = ConfigManager(paths)
    config.set("desktop.animations", False, save=True)
    config.set("desktop", {"layout": "master"})
    assert not config.is_explicit("desktop.animations")
    assert config.is_explicit("desktop.layout")
    assert config.get("desktop.animations") is True
    config.reload()
    assert config.get("desktop.animations") is False
    assert config.remove("desktop.animations", save=True)
    assert not config.is_explicit("desktop.animations")
    assert config.get("desktop.animations") is True
    assert not config.remove("desktop.animations")
    config.set("desktop.layout", "master", save=True)
    assert config.remove("desktop", save=True)
    assert not config.is_explicit("desktop")
    config.set("custom.key", "custom", save=True)
    config.reset(save=False)
    assert not config.is_explicit("custom")
    config.reload()
    assert config.get("custom.key") == "custom"
    config.reset()
    assert not config.reload().get("custom")
    assert not config.is_explicit("desktop.animations")


def test_direct_document_value_edits_are_merged(paths: PathManager) -> None:
    first, second = ConfigManager(paths), ConfigManager(paths)
    first.document["desktop"]["layout"] = "master"
    second.set("applications.browser", "librewolf", save=True)
    first.save()
    assert first.get("applications.browser") == "librewolf"
    assert first.get("desktop.layout") == "master"
    assert not first.is_explicit("desktop.animations")


def test_commit_error_clears_published_edits(paths: PathManager, monkeypatch) -> None:
    config = ConfigManager(paths)
    config.set("desktop.layout", "master")

    def fail_sync(_path: Path) -> None:
        raise OSError("directory sync failed")

    with monkeypatch.context() as patch:
        patch.setattr(config.files, "_sync_directory", fail_sync)
        with pytest.raises(ConfigCommitError):
            config.save(create_backup=False)
    assert ConfigManager(paths).get("desktop.layout") == "master"
    ConfigManager(paths).set("desktop.layout", "scrolling", save=True)
    config.save()
    assert config.get("desktop.layout") == "scrolling"


@pytest.mark.parametrize("version", [True, 1.0, "1"])
def test_schema_version_must_be_an_integer(paths: PathManager, version: object) -> None:
    with pytest.raises(ConfigValidationError, match="schema_version"):
        ConfigManager(paths).set("schema_version", version)

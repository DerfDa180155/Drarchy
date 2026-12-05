"""Tests for timestamped backup creation and restoration."""

from __future__ import annotations

from pathlib import Path

import pytest

from drarchy_core.backup import BackupManager
from drarchy_core.exceptions import BackupError
from drarchy_core.paths import PathManager


def test_create_list_and_restore_file(paths: PathManager, tmp_path: Path) -> None:
    manager = BackupManager(paths)
    source = tmp_path / "settings.toml"
    source.write_text("original")

    record = manager.create_backup(source)
    source.write_text("changed")
    manager.restore_backup(record, overwrite=True)

    assert source.read_text() == "original"
    assert manager.list_backups() == [record]


def test_restore_to_new_destination(paths: PathManager, tmp_path: Path) -> None:
    manager = BackupManager(paths)
    source = tmp_path / "source"
    destination = tmp_path / "restored"
    source.write_text("payload")

    record = manager.create_backup(source)
    manager.restore_backup(record, destination=destination)

    assert destination.read_text() == "payload"


def test_restore_refuses_existing_destination_without_overwrite(
    paths: PathManager, tmp_path: Path
) -> None:
    manager = BackupManager(paths)
    source = tmp_path / "source"
    source.write_text("payload")
    record = manager.create_backup(source)

    with pytest.raises(BackupError, match="already exists"):
        manager.restore_backup(record)


def test_symlink_backup_and_restore(paths: PathManager, tmp_path: Path) -> None:
    manager = BackupManager(paths)
    target = tmp_path / "target"
    link = tmp_path / "link"
    restored = tmp_path / "restored-link"
    target.write_text("target")
    link.symlink_to(target.name)

    record = manager.create_backup(link)
    manager.restore_backup(record, destination=restored)

    assert restored.is_symlink()
    assert restored.readlink() == Path(target.name)

"""Tests for timestamped backup creation and restoration."""

from __future__ import annotations

import json
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier

import pytest

from drarchy_core.backup import BackupManager, BackupRetention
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


@pytest.mark.parametrize(
    "invalid",
    [[], "string", 3, {"schema_version": True}, {"schema_version": 1.0}, {"schema_version": 2}],
)
def test_invalid_metadata_does_not_prevent_backup_listing(
    paths: PathManager, tmp_path: Path, invalid: object
) -> None:
    manager = BackupManager(paths)
    source = tmp_path / "source"
    source.write_text("data")
    valid, bad = manager.create_backup(source), manager.create_backup(source)
    metadata_file = bad.path / "metadata.json"
    if isinstance(invalid, dict):
        invalid = json.loads(metadata_file.read_text()) | invalid
    metadata_file.write_text(json.dumps(invalid))
    assert manager.list_backups() == [valid]
    with pytest.raises(BackupError, match="Invalid backup"):
        manager.restore_backup(bad, overwrite=True)


@pytest.mark.parametrize(
    "invalid",
    [
        {"created_at": "yesterday"},
        {"created_at": "2026-01-01T00:00:00"},
        {"kind": "socket"},
        {"kind": []},
        {"source": "relative"},
    ],
)
def test_invalid_record_fields_are_skipped(
    paths: PathManager, tmp_path: Path, invalid: dict
) -> None:
    manager = BackupManager(paths)
    source = tmp_path / "source"
    source.write_text("data")
    record = manager.create_backup(source)
    metadata_file = record.path / "metadata.json"
    metadata_file.write_text(json.dumps(json.loads(metadata_file.read_text()) | invalid))
    assert manager.list_backups() == []


@pytest.mark.parametrize("damage", ["missing", "wrong kind", "modified"])
def test_invalid_payload_cannot_be_restored(
    paths: PathManager, tmp_path: Path, damage: str
) -> None:
    manager = BackupManager(paths)
    source = tmp_path / "source"
    source.write_text("data")
    record = manager.create_backup(source)
    payload = record.path / "payload"
    if damage == "modified":
        payload.write_text("different data")
    else:
        payload.unlink()
        if damage == "wrong kind":
            payload.mkdir()
    assert manager.list_backups() == []
    with pytest.raises(BackupError):
        manager.restore_backup(record, overwrite=True)
    assert source.read_text() == "data"


def test_recursive_backup_is_refused(paths: PathManager, tmp_path: Path) -> None:
    with pytest.raises(BackupError, match="inside the source"):
        BackupManager(paths).create_backup(tmp_path)
    assert not paths.backups_dir.exists()


def test_backup_is_private_and_retention_only_runs_when_configured(
    paths: PathManager, tmp_path: Path
) -> None:
    source = tmp_path / "source"
    source.write_text("secret")
    manager = BackupManager(paths)
    first = manager.create_backup(source)
    second = manager.create_backup(source)
    assert first.path.stat().st_mode & 0o077 == 0
    assert (first.path / "metadata.json").stat().st_mode & 0o777 == 0o600
    assert manager.prune_backups() == []
    assert manager.list_backups() == [second, first]

    other = tmp_path / "other"
    other.write_text("different source")
    manager.create_backup(other)
    keeper = BackupManager(paths, retention=BackupRetention(keep_last=1))
    latest = keeper.create_backup(source)
    assert {record.source for record in keeper.list_backups()} == {source, other}
    assert {record.path for record in keeper.list_backups() if record.source == source} == {
        latest.path
    }


def test_retention_can_expire_backups_by_age(paths: PathManager, tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.write_text("old")
    manager = BackupManager(paths, retention=BackupRetention(max_age=timedelta(days=2)))
    record = manager.create_backup(source)
    metadata_path = record.path / "metadata.json"
    metadata = json.loads(metadata_path.read_text())
    metadata["created_at"] = (datetime.now(UTC) - timedelta(days=3)).isoformat()
    metadata_path.write_text(json.dumps(metadata))
    assert manager.prune_backups() == [record.path]
    assert manager.list_backups() == []


def test_interrupted_restore_is_recoverable(
    paths: PathManager, tmp_path: Path, monkeypatch
) -> None:
    source = tmp_path / "source"
    source.write_text("old backup")
    manager = BackupManager(paths)
    record = manager.create_backup(source)
    source.write_text("current data")

    def interrupt(*args, **kwargs) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr("drarchy_core.backup.os.link", interrupt)
        with pytest.raises(KeyboardInterrupt):
            manager.restore_backup(record, overwrite=True)
    assert not source.exists()
    assert manager.recover_restore(source)
    assert source.read_text() == "current data"
    assert manager.recover_restore(source) is False


def test_successful_restore_keeps_published_data_when_cleanup_fails(
    paths: PathManager, tmp_path: Path, monkeypatch, caplog
) -> None:
    source = tmp_path / "directory"
    source.mkdir()
    child = source / "data"
    child.write_text("backed-up data")
    manager = BackupManager(paths)
    record = manager.create_backup(source)
    child.write_text("previous data")
    original_rmtree = shutil.rmtree

    def fail_cleanup(path: Path, *args, **kwargs) -> None:
        if path.name == "previous":
            raise OSError("cleanup blocked")
        original_rmtree(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr("drarchy_core.backup.shutil.rmtree", fail_cleanup)
        assert manager.restore_backup(record, overwrite=True) == source
    assert child.read_text() == "backed-up data"
    assert "Could not clean up restore journal" in caplog.text
    assert manager.recover_restore(source)
    assert child.read_text() == "backed-up data"


def test_restore_preserves_previous_data_when_external_target_appears(
    paths: PathManager, tmp_path: Path, monkeypatch
) -> None:
    source = tmp_path / "source"
    source.write_text("backup")
    manager = BackupManager(paths)
    record = manager.create_backup(source)
    source.write_text("previous")
    link = os.link

    def external_write(src: Path, dst: Path, **options) -> None:
        source.write_text("external")
        link(src, dst, **options)

    monkeypatch.setattr("drarchy_core.backup.os.link", external_write)
    with pytest.raises(BackupError, match="Recovery data"):
        manager.restore_backup(record, overwrite=True)
    assert source.read_text() == "external"
    assert (tmp_path / ".source.drarchy-restore/previous").read_text() == "previous"


def test_concurrent_restore_without_overwrite_preserves_first_target(
    paths: PathManager, tmp_path: Path
) -> None:
    manager = BackupManager(paths)
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_text("initial")
    record = manager.create_backup(source)
    ready = Barrier(2, timeout=5)

    def restore() -> bool:
        ready.wait()
        try:
            BackupManager(paths).restore_backup(record, destination=target)
        except BackupError as error:
            assert "already exists" in str(error)
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(restore) for _ in range(2)]
        assert sum(job.result(timeout=10) for job in jobs) == 1
    assert target.read_text() == "initial"

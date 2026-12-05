"""Tests for safe file operations."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from drarchy_core.exceptions import (
    AtomicWriteError,
    FileCommitError,
    FileOperationError,
    FileReadError,
    UnsafePathError,
)
from drarchy_core.files import FileManager


def test_atomic_write_replaces_complete_file(tmp_path: Path) -> None:
    files = FileManager()
    destination = tmp_path / "nested/settings.toml"

    files.atomic_write_text(destination, "first\n", mode=0o600)
    files.atomic_write_text(destination, "second\n")

    assert destination.read_text() == "second\n"
    assert destination.stat().st_mode & 0o777 == 0o600


def test_atomic_write_keeps_original_when_replace_fails(monkeypatch, tmp_path: Path) -> None:
    files = FileManager()
    destination = tmp_path / "settings.toml"
    destination.write_text("original\n")

    def fail_replace(source: Path, target: Path) -> None:
        raise OSError("simulated replace failure")

    monkeypatch.setattr("drarchy_core.files.os.replace", fail_replace)

    with pytest.raises(AtomicWriteError, match="simulated replace failure"):
        files.atomic_write_text(destination, "incomplete\n")

    assert destination.read_text() == "original\n"
    assert not list(tmp_path.glob("*.tmp"))


def test_symlink_write_is_refused_by_default(tmp_path: Path) -> None:
    files = FileManager()
    target = tmp_path / "target"
    link = tmp_path / "link"
    target.write_text("old")
    link.symlink_to(target)

    with pytest.raises(UnsafePathError):
        files.atomic_write_text(link, "new")

    assert link.is_symlink()
    assert target.read_text() == "old"


def test_follow_symlink_preserves_link(tmp_path: Path) -> None:
    files = FileManager()
    target = tmp_path / "target"
    link = tmp_path / "link"
    target.write_text("old")
    link.symlink_to(target)

    files.atomic_write_text(link, "new", follow_symlinks=True)

    assert link.is_symlink()
    assert os.readlink(link) == str(target)
    assert target.read_text() == "new"


def test_json_and_toml_round_trip(tmp_path: Path) -> None:
    files = FileManager()
    json_path = tmp_path / "value.json"
    toml_path = tmp_path / "value.toml"

    files.write_json(json_path, {"message": "Drarchy", "enabled": True})
    files.write_toml(toml_path, {"message": "Drarchy", "enabled": True})

    assert files.read_json(json_path)["enabled"] is True
    assert files.read_toml(toml_path)["message"] == "Drarchy"


def test_concurrent_writes_leave_one_complete_document(tmp_path: Path) -> None:
    destination = tmp_path / "settings.toml"
    first, second = "a" * 100_000, "b" * 100_000
    ready = Barrier(2, timeout=5)

    def write(value: str) -> None:
        ready.wait()
        FileManager().atomic_write_text(destination, value)

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(write, value) for value in (first, second)]
        for job in jobs:
            job.result(timeout=10)
    assert destination.read_text() in {first, second}
    assert not list(tmp_path.glob("*.tmp"))


def test_concurrent_copies_without_overwrite_publish_only_one_file(tmp_path: Path) -> None:
    sources = [tmp_path / "first", tmp_path / "second"]
    for source in sources:
        source.write_text(source.name)
    destination = tmp_path / "new"
    ready = Barrier(2, timeout=5)

    def copy(source: Path) -> str | None:
        ready.wait()
        try:
            FileManager().copy_file(source, destination)
        except FileOperationError:
            return None
        return source.name

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(copy, sources))
    assert results.count(None) == 1
    assert destination.read_text() in results


def test_copy_refuses_file_created_by_external_writer_during_copy(
    tmp_path: Path, monkeypatch
) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_text("source")
    link = os.link

    def create_before_publish(src: Path, dst: Path, **options) -> None:
        target.write_text("external")
        link(src, dst, **options)

    monkeypatch.setattr("drarchy_core.files.os.link", create_before_publish)
    with pytest.raises(FileOperationError, match="Could not copy"):
        FileManager().copy_file(source, target)
    assert target.read_text() == "external"


def test_broken_symlink_and_linked_directory_are_not_overwritten(tmp_path: Path) -> None:
    files = FileManager()
    target = tmp_path / "missing"
    link = tmp_path / "link"
    link.symlink_to(target)
    with pytest.raises(UnsafePathError):
        files.atomic_write_text(link, "new", follow_symlinks=True)
    with pytest.raises(FileReadError):
        files.read_text(link)
    copied = tmp_path / "copied"
    files.copy_file(link, copied, follow_symlinks=False)
    assert copied.is_symlink() and copied.readlink() == target
    with pytest.raises(UnsafePathError):
        files.copy_file(link, copied, overwrite=True)
    with pytest.raises(FileOperationError):
        files.copy_file(link, target)
    assert not target.exists()

    directory = tmp_path / "real"
    directory.mkdir()
    config = directory / "hyprland.lua"
    config.write_text("original")
    linked_directory = tmp_path / "linked-directory"
    linked_directory.symlink_to(directory, target_is_directory=True)
    with pytest.raises(UnsafePathError):
        files.atomic_write_text(linked_directory / config.name, "new")
    with pytest.raises(UnsafePathError):
        files.copy_file(config, linked_directory / config.name, overwrite=True)
    assert config.read_text() == "original"


def test_permissions_and_serialization_use_file_errors(tmp_path: Path, monkeypatch) -> None:
    files = FileManager()
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_text("source")

    def denied(*args, **kwargs) -> None:
        raise PermissionError("test permission failure")

    with monkeypatch.context() as patch:
        patch.setattr("drarchy_core.files.os.open", denied)
        with pytest.raises(AtomicWriteError, match="permission"):
            files.atomic_write_text(target, "new")
        with pytest.raises(FileOperationError, match="permission"):
            files.copy_file(source, target)
    with pytest.raises(FileReadError):
        files.read_text(target)
    with pytest.raises(FileOperationError, match="serialize JSON"):
        files.write_json(target, object())
    with pytest.raises(FileOperationError, match="serialize TOML"):
        files.write_toml(target, {"invalid": object()})
    assert not target.exists()


@pytest.mark.parametrize("operation", ["write", "copy"])
def test_post_publish_sync_error_reports_committed_path(
    tmp_path: Path, monkeypatch, operation: str
) -> None:
    files = FileManager()
    target, source = tmp_path / "target", tmp_path / "source"
    target.write_text("original")
    source.write_text("new")

    def fail_sync(_path: Path) -> None:
        raise OSError("directory sync failed")

    monkeypatch.setattr(files, "_sync_directory", fail_sync)
    with pytest.raises(FileCommitError) as caught:
        if operation == "write":
            files.atomic_write_text(target, "new")
        else:
            files.copy_file(source, target, overwrite=True)
    assert caught.value.path == target
    assert target.read_text() == "new"
    assert set(p.name for p in tmp_path.iterdir()) == {".target.lock", "source", "target"}

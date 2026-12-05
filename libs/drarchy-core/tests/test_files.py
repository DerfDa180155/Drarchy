"""Tests for safe file operations."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from drarchy_core.exceptions import AtomicWriteError, UnsafePathError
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

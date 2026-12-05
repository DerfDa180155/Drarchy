"""Shared, isolated fixtures for Drarchy Core tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from drarchy_core.paths import PathManager


@pytest.fixture
def repo_root() -> Path:
    """Return the Drarchy repository root."""

    return Path(__file__).resolve().parents[3]


@pytest.fixture
def paths(tmp_path: Path) -> PathManager:
    """Return a path manager that cannot touch real user or system paths."""

    return PathManager(
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
        state_dir=tmp_path / "state",
        cache_dir=tmp_path / "cache",
        system_data_dir=tmp_path / "system",
        development_root=tmp_path / "repository",
    )

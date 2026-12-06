"""Use Qt's offscreen backend and isolated Drarchy paths for the UI tests."""

import os
from pathlib import Path

import pytest
from drarchy_core import ConfigManager, PathManager, ThemeManager

from drarchy_ui import DrarchyApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _paths(root: Path) -> PathManager:
    return PathManager(
        config_dir=root / "config",
        data_dir=root / "data",
        state_dir=root / "state",
        cache_dir=root / "cache",
        system_data_dir=root / "system",
        development_root=root / "repository",
    )


@pytest.fixture(scope="session")
def qapp(tmp_path_factory: pytest.TempPathFactory) -> DrarchyApplication:
    paths = _paths(tmp_path_factory.mktemp("drarchy-ui"))
    return DrarchyApplication([], theme_manager=ThemeManager(paths, ConfigManager(paths)))


@pytest.fixture
def theme_paths(qapp, tmp_path, monkeypatch):
    """Provide fresh settings and theme directories for tests that edit fixtures."""
    paths = _paths(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(qapp.theme_manager, "paths", paths)
        patch.setattr(qapp.theme_manager, "config", ConfigManager(paths))
        qapp.reload_theme()
        yield paths
    qapp.reload_theme()

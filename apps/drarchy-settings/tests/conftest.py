import os
from pathlib import Path

import pytest
from drarchy_core import PathManager
from drarchy_ui import DrarchyApplication

from drarchy_settings.window import SettingsWindow

os.environ["QT_QPA_PLATFORM"] = "offscreen"


@pytest.fixture(scope="session")
def qapp(tmp_path_factory):
    root = tmp_path_factory.mktemp("drarchy-settings")
    checkout = Path(__file__).resolve().parents[3]
    paths = PathManager(
        config_dir=root / "config",
        data_dir=root / "data",
        state_dir=root / "state",
        cache_dir=root / "cache",
        system_data_dir=root / "system",
        development_root=checkout,
    )
    return DrarchyApplication([], paths=paths)


@pytest.fixture
def window(qapp, qtbot):
    qapp.apply_theme(qapp.theme_resolution.theme)
    window = SettingsWindow(qapp)
    qtbot.addWidget(window)
    window.show()
    return window

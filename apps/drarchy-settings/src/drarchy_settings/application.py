"""Command-line entry point for Drarchy Settings."""

import sys
from pathlib import Path

from drarchy_core import PathManager
from drarchy_ui import DrarchyApplication

from . import __version__
from .window import SettingsWindow


def main() -> int:
    source = Path(__file__).resolve()
    checkout = next(
        (parent for parent in source.parents if (parent / "libs/drarchy-core").is_dir()), None
    )
    app = DrarchyApplication(sys.argv, paths=PathManager(development_root=checkout))
    app.setApplicationName("Drarchy Settings")
    app.setApplicationVersion(__version__)
    window = SettingsWindow(app)
    window.show()
    return app.exec()

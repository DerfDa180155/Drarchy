"""Verify an installed wheel with Python isolated mode outside the checkout."""

import sys
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

import drarchy_core
from drarchy_core import ConfigManager, PathManager, ThemeManager, ThemeResolutionStage


def main() -> None:
    """Verify installed imports, package resources, theme resolution, and persistence."""
    assert Path(drarchy_core.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    assert not any(name.startswith("PySide6") for name in sys.modules)
    resource = files("drarchy_core").joinpath("resources", "drarchy-midnight", "theme.toml")
    assert resource.is_file()
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        paths = PathManager(
            config_dir=root / "config",
            data_dir=root / "data",
            state_dir=root / "state",
            cache_dir=root / "cache",
            system_data_dir=root / "system",
        )
        config = ConfigManager(paths)
        themes = ThemeManager(paths, config)
        assert themes.get_active_theme(strict=True).meta.name == "Drarchy Midnight"
        assert "drarchy-midnight" in themes.find_themes(include_bundled=True)
        config.set("appearance.overrides.ui.radius", 18, save=True)
        assert themes.get_active_theme().ui.radius == 18
        config.set("appearance.theme", "missing-theme", save=True)
        resolution = themes.resolve_active_theme()
        assert resolution.stage == ThemeResolutionStage.BUNDLED
        assert resolution.theme.ui.radius == 10
        assert resolution.theme.source_path == Path(str(resource))
    print("Installed wheel import, theme resource, overrides, and fallback passed.")


if __name__ == "__main__":
    main()

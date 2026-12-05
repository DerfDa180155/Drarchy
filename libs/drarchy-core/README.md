# Drarchy Core

`drarchy_core` is the GUI-independent foundation for Drarchy applications. It
provides XDG path discovery, typed settings and themes, safe file operations,
timestamped backups, and controlled subprocess execution. It does not import
PySide6, change a running desktop, call `sudo`, or configure logging globally.

## Requirements and installation

Drarchy Core requires Python 3.11 or newer and has two runtime dependencies:
`platformdirs` and `tomlkit`. On Arch Linux the corresponding packages are
`python-platformdirs` and `python-tomlkit`.

For an isolated development installation:

```bash
cd libs/drarchy-core
python -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
.venv/bin/ruff check .
```

The Hatchling build backend can produce a wheel and source archive with:

```bash
python -m build
```

An eventual Arch package should install the Python package normally and copy
repository themes to `/usr/share/drarchy/themes/`. In a repository checkout,
pass the repository root explicitly as `development_root`.

## Architecture

- `paths.py` resolves XDG and system paths. All user paths can be injected for
  development and tests.
- `files.py` reads JSON/TOML/text and performs same-directory atomic writes.
  Advisory locks serialize cooperating writers, existing permissions are
  retained, and symlink destinations are rejected unless explicitly followed.
- `backup.py` stores a payload plus versioned JSON metadata in the XDG state
  directory and restores files, directories, or symbolic links.
- `config.py` manages `settings.toml` with dotted keys, schema validation,
  default merging, backup support, and comment/unknown-key preservation.
- `theme.py` discovers and validates themes and selects the active theme.
- `commands.py` runs argument lists without a shell and captures output, status,
  duration, and timeout failures.
- `models/` contains immutable dataclasses for settings and theme data.

No module creates user directories or changes files merely by being imported.
Writes occur only through explicit API calls.

## Paths and development isolation

Normal use follows the XDG Base Directory Specification:

| Purpose | Default path |
| --- | --- |
| Settings | `~/.config/drarchy/settings.toml` |
| User data | `~/.local/share/drarchy/` |
| User themes | `~/.local/share/drarchy/themes/` |
| State | `~/.local/state/drarchy/` |
| Backups | `~/.local/state/drarchy/backups/` |
| Cache | `~/.cache/drarchy/` |
| System data | `/usr/share/drarchy/` |
| System themes | `/usr/share/drarchy/themes/` |

Use explicit paths in tests or tooling:

```python
from pathlib import Path
from drarchy_core import PathManager

root = Path("/tmp/drarchy-sandbox")
paths = PathManager(
    config_dir=root / "config",
    data_dir=root / "data",
    state_dir=root / "state",
    cache_dir=root / "cache",
    system_data_dir=root / "system",
    development_root=Path("/path/to/Drarchy"),
)
```

Theme lookup priority is deterministic: system themes are loaded first, user
themes override the same ID, and an explicitly configured development tree has
the highest priority.

## Settings

```python
from drarchy_core import ConfigManager, PathManager

paths = PathManager(development_root="/path/to/Drarchy")
config = ConfigManager(paths)

theme_id = config.get("appearance.theme")
config.set("input.mouse.sensitivity", -0.25)
config.set("applications.browser", "firefox")
config.save()  # backs up an existing settings file, then writes atomically

settings = config.as_settings()
print(settings.power.lock_timeout)
```

Missing known values are added in memory from the defaults verified against the
current Hyprland configuration. Unknown tables and values remain in the TOML
document. `reset()` creates a default-only document. Loading or saving settings
does not reload Hyprland or any other service.

## Themes

The repository theme at `themes/drarchy-midnight/theme.toml` is the canonical
Drarchy Midnight definition. The wallpaper entry is optional at runtime: the
theme remains valid when that file is absent.

```python
from drarchy_core import ConfigManager, PathManager, ThemeManager

paths = PathManager(development_root="/path/to/Drarchy")
config = ConfigManager(paths)
themes = ThemeManager(paths, config)

theme = themes.get_active_theme()
background = theme.colors.background
primary = theme.colors.primary
radius = theme.ui.radius
font = theme.fonts.ui

themes.set_active_theme("drarchy-midnight")
```

User theme overrides can be stored under `appearance.overrides`, for example:

```toml
[appearance.overrides.ui]
radius = 14

[appearance.overrides.colors]
primary = "#70DCFF"
```

Only theme-owned sections can be overridden. An explicitly stored
`desktop.animations` setting takes precedence over a theme's animation default.
The `ThemeGenerator` protocol defines how generators for Hyprland, Waybar, Wofi,
Wlogout, Kitty, and Hyprlock receive a theme and an output path.
`ThemeManager` stores the selected theme ID in `settings.toml`.

## Commands

```python
from drarchy_core import CommandRunner

result = CommandRunner().run(["hyprctl", "version"], timeout=5)
if result.succeeded:
    print(result.stdout)
else:
    print(result.stderr)
```

Passing a shell command string is rejected. Administrative commands and
automatic privilege escalation are intentionally outside this library.

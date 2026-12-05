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

Build a wheel and source archive with the `build` module in the development
environment.

```bash
.venv/bin/python -m build
```

The Hatchling build hook includes the repository's canonical theme as a Python
package resource in both artifacts. An installed wheel can load Midnight with
no checkout or system themes directory. Additional distribution themes can be
installed under `/usr/share/drarchy/themes/`. From a checkout, pass the
repository root as `development_root` to test theme discovery.

To check the installed artifact, install the wheel in a fresh virtual
environment and run the [wheel smoke test](tests/wheel_smoke.py) from a directory
outside the checkout. Use that environment's Python with `-I` and the absolute
path to the smoke test.

## Architecture

- `paths.py` resolves XDG and system paths. All user paths can be injected for
  development and tests.
- `files.py` reads JSON/TOML/text and performs same-directory atomic writes.
  Advisory locks serialize cooperating writers, existing permissions are
  retained, and symlink destinations are rejected unless explicitly followed.
- `backup.py` stores checksummed payloads and versioned metadata in the XDG
  state directory and restores files, directories, or symbolic links.
- `config.py` manages `settings.toml` with dotted keys, schema validation,
  transactional saves, and comment and unknown-key preservation.
- `theme.py` discovers, validates, previews, and resolves themes for applications.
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
config.save()
config.remove("input.mouse.sensitivity", save=True)

settings = config.as_settings()
print(settings.power.lock_timeout)
```

Defaults are resolved in memory. Saved TOML contains explicit settings and
unknown entries from disk. `set()` and `remove()` stage changes unless called
with `save=True`. `is_explicit()` reports values stored on disk or staged in the
current view. `set("desktop", {...})` replaces that explicit table. Omitted
children use their defaults. `remove("desktop")` removes the entire table.
`reload()` discards pending changes. `reset()` clears all explicit values,
including custom keys, and backs up the old file before saving by default.

`save()` locks the destination, rereads the current TOML, applies the staged
edits, validates it, and backs up the current file before replacing it.
Independent edits merge. The last successful save wins for the same key.
Replacing or removing a table affects its entire subtree. Changes written
before the lock is acquired are included, whether made by another application
or an external editor. An external edit detected before replacement raises
`ConfigConflictError` and keeps pending changes available for retry or reload.
Cooperating writers share the advisory lock. An editor that ignores it can
still race after the final check. Settings saves do not reload desktop services.

## Themes

The canonical definition is `themes/drarchy-midnight/theme.toml`. A missing
wallpaper file is allowed. UI font sizes use logical pixels. Colors use
`#RRGGBB` or `#RRGGBBAA`, with alpha last. For Qt, pass the four integer
channels from `parse_hex_color(color)` to `QColor`. Qt's eight-digit string
form uses alpha first.

```python
from drarchy_core import ConfigManager, PathManager, ThemeManager

paths = PathManager(development_root="/path/to/Drarchy")
config = ConfigManager(paths)
themes = ThemeManager(paths, config)

selection = themes.resolve_active_theme()
theme = selection.theme
background = theme.colors.background
primary = theme.colors.primary
radius = theme.ui.radius
font = theme.fonts.ui
margin = theme.spacing.md

available = themes.find_themes(include_bundled=True)
preview = themes.preview_theme("drarchy-midnight")
themes.set_active_theme("drarchy-midnight")
```

At startup `get_active_theme()` uses the same resolution as
`resolve_active_theme()`. The resolver tries the selected theme with
overrides, the same theme with its own defaults, canonical Midnight from the
system or explicit checkout, and the bundled Midnight resource. The two
fallback sources use their own defaults and ignore user themes with the same
ID. When the package resource is the only Midnight definition and Midnight
is selected, it is the ordinary selected theme. The result includes
`requested_id`, `stage`, `used_fallback`, and `warnings` for display in a UI.
Use `get_active_theme(strict=True)`, `load_theme()`, or `validate_theme()` to
surface validation errors. The preview loads another theme for local use and
uses the theme's original tokens by default.

Store user overrides under `appearance.overrides`.

```toml
[appearance.overrides.ui]
radius = 14

[appearance.overrides.colors]
primary = "#70DCFF"
```

Change an override with `config.set("appearance.overrides.ui.radius", 18)` and
remove it with `config.remove("appearance.overrides.ui.radius")`. Known token
values are validated before they are saved. Invalid overrides already on disk
are kept for inspection or repair. An explicit `desktop.animations` has
priority over both the theme and `appearance.overrides.effects.animations`.
`ThemeManager` stores the selected theme ID in `settings.toml`. The
`ThemeGenerator` protocol defines how a generator receives a theme and an
output path.

## Backups and file operations

Backup directories are private to the user. Each contains a payload and
metadata describing the original path, the UTC timestamp, the type, and an
integrity checksum. Legacy backups without checksums are still readable if
their metadata and payload type are valid. Invalid records are logged and
skipped. A symlink backup stores the link and its exact target text, including
relative or dangling targets. Back up the target file separately to preserve
its content.

Retention is opt-in. For example, `BackupManager(paths,
retention=BackupRetention(keep_last=5))` retains at most five backups per
source. `max_age` accepts a `datetime.timedelta`. The policy runs after backup
creation and can also be applied with `prune_backups()`.

Restores share the destination lock with file writes. An interrupted restore
can be recovered with `recover_restore(destination)` or by retrying the restore.
The journal retains the previous file while publication is in progress.
Cleanup errors after a successful restore are logged. If an external writer
creates a different destination during the restore, the journal retains the
previous data for manual recovery.

`FileManager` publishes text, JSON, and TOML with same-directory atomic
replacement. It refuses to write through destination symlinks by default.
`follow_symlinks=True` allows a text write to the link target. For
`copy_file()`, that option controls how the source link is copied, and an
existing destination symlink is refused. Copies with `overwrite=False` publish
only if the destination does not exist. A `FileCommitError`, `ConfigCommitError`,
or `BackupCommitError` indicates that the replacement succeeded and the
post-publication synchronization failed. Callers can read the destination to
inspect the result.

## Commands

```python
from drarchy_core import CommandRunner

result = CommandRunner().run(["hyprctl", "version"], timeout=5)
if result.succeeded:
    print(result.stdout)
else:
    print(result.stderr)
```

The runner accepts empty arguments after the program name. Output is decoded
as UTF-8. Invalid output raises `CommandDecodeError`. Logs record execution
status and timing failures. Argument values and output are available to the
caller in the command result.

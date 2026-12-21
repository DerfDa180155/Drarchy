"""Generate, inspect, and apply the desktop color files used by Drarchy."""

from __future__ import annotations

import os
import re
from contextlib import ExitStack, suppress
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path

from drarchy_core.commands import CommandRunner
from drarchy_core.exceptions import (
    CommandError,
    ConfigCommitError,
    ConfigError,
    DrarchyError,
    FileCommitError,
    ThemeError,
)
from drarchy_core.models.theme import Theme, parse_hex_color
from drarchy_core.theme import ThemeManager


@dataclass(frozen=True)
class ColorDeviation:
    """A color definition that differs from the active theme."""

    name: str
    expected: str | None
    actual: str | None


@dataclass(frozen=True)
class ColorFileStatus:
    """Read-only comparison of one desktop color file with the active theme."""

    service: str
    path: Path
    deviations: tuple[ColorDeviation, ...] = ()
    problem: str | None = None


@dataclass(frozen=True)
class _ColorFile:
    service: str
    relative_path: Path
    definition: re.Pattern[str]
    comment: re.Pattern[str]

    def values(self, content: str) -> dict[str, str]:
        values = {
            entry["name"]: entry["value"].strip()
            for entry in self.definition.finditer(self.comment.sub(" ", content))
        }
        if self == _HYPR_CONF and "border_inacive" in values:
            # The shipped hyprlang palette originally used this spelling.
            legacy = values["border_inacive"]
            if values.setdefault("border_inactive", legacy) == legacy:
                del values["border_inacive"]
        return values


_HYPR_LUA = _ColorFile(
    "Hyprland",
    Path("hypr/theme/colors.lua"),
    re.compile(r"(?m)(?:^|(?<=[{,]))[ \t]*(?P<name>\w+)\s*=\s*(?P<value>[^,}\n]+)"),
    re.compile(r"--\[\[.*?\]\]|--[^\n]*", re.DOTALL),
)
_HYPR_CONF = _ColorFile(
    "Hyprlock",
    Path("hypr/theme/colors.conf"),
    re.compile(r"(?m)^[ \t]*\$(?P<name>\w+)[ \t]*=[ \t]*(?P<value>[^\n]+)"),
    re.compile(r"#[^\n]*"),
)
_WAYBAR_CSS = _ColorFile(
    "Waybar",
    Path("waybar/styles/colors.css"),
    re.compile(r"@define-color\s+(?P<name>[\w-]+)\s+(?P<value>[^;]+);"),
    re.compile(r"/\*.*?\*/", re.DOTALL),
)
_COLOR_FILES = (_HYPR_LUA, _HYPR_CONF, _WAYBAR_CSS)


class HyprlandThemeGenerator:
    """Render the Lua palette for Hyprland and the hyprlang palette for Hyprlock."""

    @staticmethod
    def generate(theme: Theme) -> dict[Path, str]:
        colors = asdict(theme.colors)
        lua = [f'    {name} = "{value[1:]}",' for name, value in colors.items()]
        conf = []
        for name, value in colors.items():
            function = "rgb" if len(value) == 7 else "rgba"
            conf.append(f"${name} = {function}({value[1:]})")
            if name == "border_inactive":
                conf.append(f"$border_inacive = {function}({value[1:]})")
        return {
            _HYPR_LUA.relative_path: "\n".join(["return {", *lua, "}", ""]),
            _HYPR_CONF.relative_path: "\n".join([*conf, ""]),
        }


class WaybarThemeGenerator:
    """Render the GTK CSS palette imported by Drarchy's Waybar stylesheet."""

    @staticmethod
    def generate(theme: Theme) -> dict[Path, str]:
        definitions = []
        for name, value in asdict(theme.colors).items():
            if len(value) == 9:
                red, green, blue, alpha = parse_hex_color(value)
                value = f"rgba({red}, {green}, {blue}, {alpha / 255:.6f})"
            definitions.append(f"@define-color {name} {value};")
        definitions.extend(
            [
                "",
                "@define-color background_transparent alpha(@background, 0.90);",
                "@define-color surface_transparent alpha(@surface, 0.82);",
                "@define-color surface_alt_transparent alpha(@surface_alt, 0.84);",
            ]
        )
        return {_WAYBAR_CSS.relative_path: "\n".join([*definitions, ""])}


class DesktopThemeManager:
    """Coordinate desktop theme changes after an explicit Apply action."""

    def __init__(self, themes: ThemeManager, *, commands: CommandRunner | None = None) -> None:
        self.themes = themes
        self.config = themes.config
        self.files = self.config.files
        self.commands = commands or CommandRunner()
        self.config_dir = themes.paths.desktop_config_dir

    @staticmethod
    def _generate(theme: Theme) -> dict[Path, str]:
        return HyprlandThemeGenerator.generate(theme) | WaybarThemeGenerator.generate(theme)

    def color_status(self, theme: Theme) -> tuple[ColorFileStatus, ...]:
        """Find changed definitions without writing to disk."""

        generated = self._generate(theme)
        statuses = []
        for definition in _COLOR_FILES:
            path = self.config_dir / definition.relative_path
            try:
                path.stat()
                content = self.files.read_text(path)
            except FileNotFoundError:
                statuses.append(ColorFileStatus(definition.service, path, problem="File missing"))
                continue
            except (OSError, DrarchyError) as error:
                statuses.append(ColorFileStatus(definition.service, path, problem=str(error)))
                continue
            expected = definition.values(generated[definition.relative_path])
            actual = definition.values(content)
            deviations = tuple(
                ColorDeviation(name, expected.get(name), actual.get(name))
                for name in sorted(expected.keys() | actual.keys())
                if self._normalized(expected.get(name)) != self._normalized(actual.get(name))
            )
            statuses.append(ColorFileStatus(definition.service, path, deviations))
        return tuple(statuses)

    @staticmethod
    def _normalized(value: str | None) -> str | None:
        if value is None:
            return None
        value = re.sub(r"\s+", "", value)
        if re.fullmatch(r"""(["'])[\da-fA-F]+\1""", value):
            value = value[1:-1]
        return re.sub(r"(?<!\w)(?:#)?[\da-fA-F]{6,8}(?!\w)", lambda m: m[0].lower(), value)

    def apply(self, theme_id: str) -> tuple[str, ...]:
        """Save the theme and publish its palettes, then request desktop reloads.

        Return warnings for synchronization or reload failures after publication.
        """

        try:
            with ExitStack() as locks:
                destinations = self._lock_color_files(locks)
                self.config.reload()
                theme = self.themes.set_active_theme(theme_id, save=False)
                warnings = self._publish(destinations, self._generate(theme))
        except (OSError, DrarchyError) as error:
            with suppress(ConfigError):
                self.config.reload()
            raise ThemeError(f"Could not apply the desktop theme: {error}") from error
        return (*warnings, *self._reload_desktop())

    def _lock_color_files(self, locks: ExitStack) -> dict[Path, Path]:
        paths = {
            definition.relative_path: self.config_dir / definition.relative_path
            for definition in _COLOR_FILES
        }
        try:
            targets = {relative: path.resolve() for relative, path in paths.items()}
            settings = self.config.path.resolve()
        except RuntimeError as error:
            raise ThemeError(f"Could not resolve desktop color paths: {error}") from error
        if len(set(targets.values()) | {settings}) != len(targets) + 1:
            raise ThemeError("Desktop color files and settings must have separate destinations")
        for relative, target in sorted(targets.items(), key=lambda entry: entry[1]):
            locked = locks.enter_context(
                self.files._locked_destination(paths[relative], follow_symlinks=True)
            )
            if locked != target:
                raise ThemeError(f"Color file destination changed: {paths[relative]}")
        return targets

    def _read_existing(self, target: Path) -> str | None:
        if self.files._existing_mode(target) is None:
            return None
        return self.files.read_text(target)

    def _check_snapshot(self, target: Path, expected: str | None) -> None:
        if self._read_existing(target) != expected:
            raise ThemeError(f"Color file changed during Apply: {target}")

    def _publish(
        self, destinations: dict[Path, Path], generated: dict[Path, str]
    ) -> tuple[str, ...]:
        changes = {}
        for relative, target in destinations.items():
            original = self._read_existing(target)
            content = generated[relative]
            if original == content:
                continue
            if original is not None:
                backup = self.config.backups.create_backup(
                    target, label=f"{relative.parts[0]}-{target.name}"
                )
                if self.files.read_text(backup.path / "payload") != original:
                    raise ThemeError(f"Color file changed during backup: {target}")
            changes[target] = (original, content)

        published = []
        warnings = []
        try:
            for target, (original, content) in changes.items():
                try:
                    self.files._write_text_locked(
                        target,
                        content,
                        before_publish=partial(self._check_snapshot, target, original),
                    )
                except FileCommitError as error:
                    warnings.append(str(error))
                published.append(target)
            self.config.save()
        except ConfigCommitError as error:
            warnings.append(str(error))
        except (OSError, DrarchyError) as error:
            rollback_errors = []
            for target in reversed(published):
                original, content = changes[target]
                try:
                    self._check_snapshot(target, content)
                    if original is None:
                        target.unlink()
                        self.files._sync_publication(target)
                    else:
                        self.files._write_text_locked(
                            target,
                            original,
                            before_publish=partial(self._check_snapshot, target, content),
                        )
                except (OSError, DrarchyError) as rollback_error:
                    rollback_errors.append(str(rollback_error))
            if rollback_errors:
                details = "\n".join(rollback_errors)
                raise ThemeError(f"{error}\nRollback incomplete. {details}") from error
            raise
        return tuple(warnings)

    def _reload_desktop(self) -> tuple[str, ...]:
        warnings = []
        for service, command in (
            ("Hyprland", ("hyprctl", "reload")),
            ("Waybar", ("pkill", "-USR2", "-u", str(os.geteuid()), "-x", "waybar")),
        ):
            try:
                result = self.commands.run(command, timeout=2)
            except CommandError as error:
                warnings.append(f"Could not reload {service}. {error}")
                continue
            if not result.succeeded:
                detail = result.stderr.strip() or result.stdout.strip()
                warnings.append(
                    f"Could not reload {service}. {detail or f'Exit status {result.returncode}.'}"
                )
        return tuple(warnings)

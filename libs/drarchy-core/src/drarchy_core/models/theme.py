"""Typed, GUI-independent representations of Drarchy themes."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Protocol

from drarchy_core.exceptions import ThemeValidationError

_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?$")


def _table(data: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = data.get(key)
    if not isinstance(value, Mapping):
        raise ThemeValidationError(f"Theme section {key!r} is required and must be a table")
    return value


def _text(data: Mapping[str, Any], key: str, path: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ThemeValidationError(f"Theme value {path!r} must be a non-empty string")
    return value


def _bool(data: Mapping[str, Any], key: str, path: str) -> bool:
    value = data.get(key)
    if not isinstance(value, bool):
        raise ThemeValidationError(f"Theme value {path!r} must be a boolean")
    return value


def _int(data: Mapping[str, Any], key: str, path: str, *, minimum: int = 0) -> int:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ThemeValidationError(f"Theme value {path!r} must be an integer >= {minimum}")
    return value


def _number(data: Mapping[str, Any], key: str, path: str) -> float:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ThemeValidationError(f"Theme value {path!r} must be a number")
    return float(value)


@dataclass(frozen=True, slots=True)
class ThemeMetadata:
    """Human-readable and stable theme identity."""

    id: str
    name: str
    author: str
    variant: str


@dataclass(frozen=True, slots=True)
class ThemeColors:
    """Semantic colors shared by all Drarchy applications."""

    background: str
    surface: str
    surface_alt: str
    primary: str
    secondary: str
    text: str
    text_muted: str
    border_active: str
    border_inactive: str
    success: str
    warning: str
    error: str


@dataclass(frozen=True, slots=True)
class ThemeFonts:
    """Font families and common sizes in logical pixels."""

    ui: str
    mono: str
    ui_size: int
    small_size: int
    heading_size: int
    section_size: int


@dataclass(frozen=True, slots=True)
class ThemeUI:
    """Reusable widget dimensions."""

    radius: int
    border_width: int
    button_height: int
    input_height: int
    sidebar_width: int
    icon_size: int


@dataclass(frozen=True, slots=True)
class ThemeSpacing:
    """Named spacing scale."""

    xs: int
    sm: int
    md: int
    lg: int
    xl: int
    xxl: int


@dataclass(frozen=True, slots=True)
class ThemeWindow:
    """Window-manager appearance defaults supplied by a theme."""

    rounding: int
    border_width: int
    gaps_inner: int
    gaps_outer: int
    active_opacity: float
    inactive_opacity: float


@dataclass(frozen=True, slots=True)
class ThemeEffects:
    """Visual effect defaults supplied by a theme."""

    animations: bool
    blur: bool
    blur_size: int
    blur_passes: int
    shadow: bool


@dataclass(frozen=True, slots=True)
class ThemeWallpaper:
    """Optional wallpaper reference relative to the theme directory."""

    file: str | None


_TOKEN_MODELS = {
    "colors": ThemeColors,
    "fonts": ThemeFonts,
    "ui": ThemeUI,
    "spacing": ThemeSpacing,
    "window": ThemeWindow,
    "effects": ThemeEffects,
    "wallpaper": ThemeWallpaper,
}


def parse_hex_color(color: str) -> tuple[int, int, int, int]:
    """Return RGBA channels from #RRGGBB or #RRGGBBAA, with opaque RGB by default."""
    if not isinstance(color, str) or not _COLOR.fullmatch(color):
        raise ThemeValidationError("Color must use #RRGGBB or #RRGGBBAA")
    return (
        int(color[1:3], 16),
        int(color[3:5], 16),
        int(color[5:7], 16),
        int(color[7:9], 16) if len(color) == 9 else 255,
    )


def _token(section: str, data: Mapping[str, Any], key: str) -> Any:
    path = f"{section}.{key}"
    if section == "colors":
        value = _text(data, key, path)
        if not _COLOR.fullmatch(value):
            raise ThemeValidationError(f"Theme color {path!r} must use #RRGGBB or #RRGGBBAA")
        return value
    if section == "wallpaper" and data.get(key) is None:
        return None
    if section == "wallpaper" or (section == "fonts" and key in {"ui", "mono"}):
        return _text(data, key, path)
    if section == "effects" and key in {"animations", "blur", "shadow"}:
        return _bool(data, key, path)
    if section == "window" and key.endswith("_opacity"):
        opacity = _number(data, key, path)
        if not 0.0 <= opacity <= 1.0:
            raise ThemeValidationError(f"Theme value {path!r} must be between 0 and 1")
        return opacity
    positive = section == "fonts" or (section == "ui" and key not in {"radius", "border_width"})
    return _int(data, key, path, minimum=int(positive))


def _tokens(data: Mapping[str, Any], section: str) -> dict[str, Any]:
    table = _table(data, section)
    return {
        field.name: _token(section, table, field.name) for field in fields(_TOKEN_MODELS[section])
    }


def validate_override_changes(previous: object, current: object) -> None:
    """Validate newly supplied token values without disturbing existing overrides."""
    if type(previous) is type(current) and repr(previous) == repr(current):
        return
    if not isinstance(current, Mapping):
        raise ThemeValidationError("Setting 'appearance.overrides' must be a table")
    before = previous if isinstance(previous, Mapping) else {}
    for section, model in _TOKEN_MODELS.items():
        if section not in current:
            continue
        new = current[section]
        old = before.get(section)
        if type(old) is type(new) and repr(old) == repr(new):
            continue
        table = _table(current, section)
        old = old if isinstance(old, Mapping) else {}
        for field in fields(model):
            key = field.name
            if key in table and (key not in old or repr(old[key]) != repr(table[key])):
                _token(section, table, key)


@dataclass(frozen=True, slots=True)
class Theme:
    """A complete, validated Drarchy theme."""

    schema_version: int
    meta: ThemeMetadata
    colors: ThemeColors
    fonts: ThemeFonts
    ui: ThemeUI
    spacing: ThemeSpacing
    window: ThemeWindow
    effects: ThemeEffects
    wallpaper: ThemeWallpaper
    source_path: Path

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any], source_path: Path) -> Theme:
        """Validate a TOML-compatible mapping and construct a theme."""

        schema_version = data.get("schema_version")
        if type(schema_version) is not int or schema_version != 1:
            raise ThemeValidationError("Theme 'schema_version' must be integer 1")

        meta = _table(data, "meta")

        return cls(
            schema_version=1,
            meta=ThemeMetadata(
                id=_text(meta, "id", "meta.id"),
                name=_text(meta, "name", "meta.name"),
                author=_text(meta, "author", "meta.author"),
                variant=_text(meta, "variant", "meta.variant"),
            ),
            colors=ThemeColors(**_tokens(data, "colors")),
            fonts=ThemeFonts(**_tokens(data, "fonts")),
            ui=ThemeUI(**_tokens(data, "ui")),
            spacing=ThemeSpacing(**_tokens(data, "spacing")),
            window=ThemeWindow(**_tokens(data, "window")),
            effects=ThemeEffects(**_tokens(data, "effects")),
            wallpaper=ThemeWallpaper(**_tokens(data, "wallpaper")),
            source_path=source_path,
        )

    @property
    def wallpaper_path(self) -> Path | None:
        """Return the referenced path, whether or not the optional file exists."""

        if self.wallpaper.file is None:
            return None
        return self.source_path.parent / self.wallpaper.file

    @property
    def has_wallpaper(self) -> bool:
        """Return whether the optional wallpaper currently exists."""

        return self.wallpaper_path is not None and self.wallpaper_path.is_file()

    def to_mapping(self) -> dict[str, Any]:
        """Return theme data as a plain mapping, excluding its source path."""

        data = asdict(self)
        data.pop("source_path")
        return data


class ThemeGenerator(Protocol):
    """Define the interface for generating desktop configuration files from a theme."""

    name: str

    def generate(self, theme: Theme, destination: Path) -> list[Path]:
        """Write configuration files for the given theme and return their paths."""

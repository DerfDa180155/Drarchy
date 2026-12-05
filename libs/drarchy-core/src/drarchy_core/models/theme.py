"""Typed, GUI-independent representations of Drarchy themes."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass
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
    """Font families and common point sizes."""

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
        if isinstance(schema_version, bool) or schema_version != 1:
            raise ThemeValidationError("Theme 'schema_version' must be integer 1")

        meta = _table(data, "meta")
        colors = _table(data, "colors")
        fonts = _table(data, "fonts")
        ui = _table(data, "ui")
        spacing = _table(data, "spacing")
        window = _table(data, "window")
        effects = _table(data, "effects")
        wallpaper = _table(data, "wallpaper")

        color_values: dict[str, str] = {}
        for key in (
            "background",
            "surface",
            "surface_alt",
            "primary",
            "secondary",
            "text",
            "text_muted",
            "border_active",
            "border_inactive",
            "success",
            "warning",
            "error",
        ):
            value = _text(colors, key, f"colors.{key}")
            if not _COLOR.fullmatch(value):
                raise ThemeValidationError(
                    f"Theme color 'colors.{key}' must use #RRGGBB or #RRGGBBAA"
                )
            color_values[key] = value

        active_opacity = _number(window, "active_opacity", "window.active_opacity")
        inactive_opacity = _number(window, "inactive_opacity", "window.inactive_opacity")
        for path, value in (
            ("window.active_opacity", active_opacity),
            ("window.inactive_opacity", inactive_opacity),
        ):
            if not 0.0 <= value <= 1.0:
                raise ThemeValidationError(f"Theme value {path!r} must be between 0 and 1")

        wallpaper_file = wallpaper.get("file")
        if wallpaper_file is not None and (
            not isinstance(wallpaper_file, str) or not wallpaper_file.strip()
        ):
            raise ThemeValidationError("Theme value 'wallpaper.file' must be a non-empty string")

        return cls(
            schema_version=1,
            meta=ThemeMetadata(
                id=_text(meta, "id", "meta.id"),
                name=_text(meta, "name", "meta.name"),
                author=_text(meta, "author", "meta.author"),
                variant=_text(meta, "variant", "meta.variant"),
            ),
            colors=ThemeColors(**color_values),
            fonts=ThemeFonts(
                ui=_text(fonts, "ui", "fonts.ui"),
                mono=_text(fonts, "mono", "fonts.mono"),
                ui_size=_int(fonts, "ui_size", "fonts.ui_size", minimum=1),
                small_size=_int(fonts, "small_size", "fonts.small_size", minimum=1),
                heading_size=_int(fonts, "heading_size", "fonts.heading_size", minimum=1),
                section_size=_int(fonts, "section_size", "fonts.section_size", minimum=1),
            ),
            ui=ThemeUI(
                radius=_int(ui, "radius", "ui.radius"),
                border_width=_int(ui, "border_width", "ui.border_width"),
                button_height=_int(ui, "button_height", "ui.button_height", minimum=1),
                input_height=_int(ui, "input_height", "ui.input_height", minimum=1),
                sidebar_width=_int(ui, "sidebar_width", "ui.sidebar_width", minimum=1),
                icon_size=_int(ui, "icon_size", "ui.icon_size", minimum=1),
            ),
            spacing=ThemeSpacing(
                **{
                    key: _int(spacing, key, f"spacing.{key}")
                    for key in ("xs", "sm", "md", "lg", "xl", "xxl")
                }
            ),
            window=ThemeWindow(
                rounding=_int(window, "rounding", "window.rounding"),
                border_width=_int(window, "border_width", "window.border_width"),
                gaps_inner=_int(window, "gaps_inner", "window.gaps_inner"),
                gaps_outer=_int(window, "gaps_outer", "window.gaps_outer"),
                active_opacity=active_opacity,
                inactive_opacity=inactive_opacity,
            ),
            effects=ThemeEffects(
                animations=_bool(effects, "animations", "effects.animations"),
                blur=_bool(effects, "blur", "effects.blur"),
                blur_size=_int(effects, "blur_size", "effects.blur_size"),
                blur_passes=_int(effects, "blur_passes", "effects.blur_passes"),
                shadow=_bool(effects, "shadow", "effects.shadow"),
            ),
            wallpaper=ThemeWallpaper(file=wallpaper_file),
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

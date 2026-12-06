"""Adapt Drarchy Core theme tokens to Qt Widgets."""

from __future__ import annotations

from dataclasses import fields
from functools import lru_cache
from importlib.resources import files
from string import Template

from drarchy_core import Theme, parse_hex_color
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette


def to_qcolor(value: str) -> QColor:
    """Convert a Drarchy color from RGB or RGBA hex to QColor."""
    return QColor(*parse_hex_color(value))


def to_qss_color(color: QColor) -> str:
    """Serialize Qt colors with explicit alpha channel ordering."""
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {color.alpha()})"


def _blend(first: QColor, second: QColor, weight: float) -> QColor:
    return QColor.fromRgbF(
        *(a + (b - a) * weight for a, b in zip(first.getRgbF(), second.getRgbF(), strict=True))
    )


def _over(color: QColor, background: QColor) -> QColor:
    mixed = _blend(background, color, color.alphaF())
    mixed.setAlpha(255)
    return mixed


def _luminance(color: QColor) -> float:
    channels = (
        channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in color.getRgbF()[:3]
    )
    return sum(
        channel * weight for channel, weight in zip(channels, (0.2126, 0.7152, 0.0722), strict=True)
    )


def _contrast(first: QColor, second: QColor) -> float:
    low, high = sorted((_luminance(first), _luminance(second)))
    return (high + 0.05) / (low + 0.05)


@lru_cache(maxsize=1)
def _style_template() -> Template:
    return Template(files("drarchy_ui").joinpath("styles", "base.qss").read_text(encoding="utf-8"))


class QtTheme:
    """Provide a palette, stylesheet, fonts, and interaction colors for a Core theme."""

    def __init__(self, theme: Theme) -> None:
        self._theme = theme
        colors = {
            field.name: to_qcolor(getattr(theme.colors, field.name))
            for field in fields(theme.colors)
        }
        self._colors = colors
        surface = colors["surface"]
        text = colors["text"]
        colors.update(
            hover_surface=_blend(surface, colors["surface_alt"], 0.65),
            pressed_surface=_blend(colors["surface_alt"], text, 0.10),
            disabled_surface=_blend(surface, colors["background"], 0.55),
            disabled_border=_blend(colors["border_inactive"], surface, 0.40),
            disabled_text=_blend(text, surface, 0.50),
        )
        focus = colors["border_active"]
        colors["focus"] = (
            focus if _contrast(_over(focus, surface), surface) >= 3 else self.contrast_text(surface)
        )
        for name in ("primary", "error", "success"):
            fill = colors[name]
            foreground = self.contrast_text(fill)
            opposite = self.contrast_text(foreground)
            colors[f"on_{name}"] = foreground
            colors[f"{name}_hover"] = _blend(fill, opposite, 0.12)
            colors[f"{name}_pressed"] = _blend(fill, opposite, 0.23)

        self._ui_family = self._resolve_family(theme.fonts.ui, QFontDatabase.SystemFont.GeneralFont)
        self._mono_family = self._resolve_family(
            theme.fonts.mono, QFontDatabase.SystemFont.FixedFont
        )

    @property
    def theme(self) -> Theme:
        """Return the original validated theme and its layout tokens."""
        return self._theme

    def color(self, token: str) -> QColor:
        """Return a semantic or derived interaction color."""
        return QColor(self._colors[token])

    def contrast_text(self, background: QColor) -> QColor:
        """Choose the higher-contrast black or white over a fill on the theme surface."""
        surface = _over(self._colors["surface"], self._colors["background"])
        fill = _over(background, surface)
        return max(
            (QColor(Qt.GlobalColor.black), QColor(Qt.GlobalColor.white)),
            key=lambda color: _contrast(fill, color),
        )

    @staticmethod
    def _resolve_family(requested: str, fallback: QFontDatabase.SystemFont) -> str:
        if QFontDatabase.hasFamily(requested):
            return requested
        return QFontDatabase.systemFont(fallback).family()

    def font(self, *, monospace: bool = False, pixel_size: int | None = None) -> QFont:
        """Create a font in logical pixels for application or widget use."""
        font = QFont(self._mono_family if monospace else self._ui_family)
        font.setPixelSize(self.theme.fonts.ui_size if pixel_size is None else pixel_size)
        return font

    def palette(self) -> QPalette:
        """Build a palette for Drarchy and standard Qt widgets."""
        palette = QPalette()
        role = QPalette.ColorRole
        tokens = {
            role.Window: "background",
            role.WindowText: "text",
            role.Base: "surface",
            role.AlternateBase: "surface_alt",
            role.Text: "text",
            role.PlaceholderText: "text_muted",
            role.Button: "surface_alt",
            role.ButtonText: "text",
            role.Highlight: "primary",
            role.HighlightedText: "on_primary",
            role.Accent: "primary",
            role.Link: "primary",
            role.LinkVisited: "secondary",
            role.ToolTipBase: "surface",
            role.ToolTipText: "text",
            role.Light: "surface_alt",
            role.Midlight: "hover_surface",
            role.Mid: "border_inactive",
            role.Dark: "background",
            role.Shadow: "border_inactive",
            role.BrightText: "on_primary",
        }
        for color_role, token in tokens.items():
            palette.setColor(color_role, self._colors[token])
        disabled = QPalette.ColorGroup.Disabled
        for color_role in (role.WindowText, role.Text, role.ButtonText, role.PlaceholderText):
            palette.setColor(disabled, color_role, self._colors["disabled_text"])
        for color_role in (role.Button, role.Base, role.AlternateBase, role.Highlight):
            palette.setColor(disabled, color_role, self._colors["disabled_surface"])
        palette.setColor(disabled, role.HighlightedText, self._colors["disabled_text"])
        palette.setColor(disabled, role.Accent, self._colors["disabled_border"])
        return palette

    def stylesheet(self) -> str:
        """Render the packaged stylesheet using this theme's values."""
        ui, fonts, spacing = self.theme.ui, self.theme.fonts, self.theme.spacing
        control_border = max(1, ui.border_width)
        slider_border = ui.border_width + 1
        values = {name: to_qss_color(color) for name, color in self._colors.items()}
        values.update(
            radius=f"{ui.radius}px",
            border_width=f"{ui.border_width}px",
            control_border_width=f"{control_border}px",
            button_height=f"{max(0, ui.button_height - 2 * control_border)}px",
            input_height=f"{max(0, ui.input_height - 2 * control_border)}px",
            icon_size=f"{ui.icon_size}px",
            combo_padding=f"{ui.icon_size + spacing.md}px",
            indicator_size=f"{max(1, ui.icon_size - 2 * control_border)}px",
            indicator_radius=f"{min(ui.radius, spacing.xs)}px",
            slider_track=f"{max(2, spacing.xs)}px",
            slider_radius=f"{ui.icon_size // 2}px",
            slider_border_width=f"{slider_border}px",
            slider_handle=f"{max(1, ui.icon_size - 2 * slider_border)}px",
            slider_overlap=f"{max(0, (ui.icon_size - max(2, spacing.xs)) // 2)}px",
            space_xs=f"{spacing.xs}px",
            space_sm=f"{spacing.sm}px",
            space_md=f"{spacing.md}px",
            small_size=f"{fonts.small_size}px",
            heading_size=f"{fonts.heading_size}px",
            section_size=f"{fonts.section_size}px",
        )
        return _style_template().substitute(values)

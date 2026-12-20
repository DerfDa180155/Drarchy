from dataclasses import replace

from drarchy_ui import DrarchyApplication
from PySide6.QtGui import QFontDatabase

from ..state import SettingsState
from ..widgets.palette import PalettePreview
from .base import SettingsPage, options


class AppearancePage(SettingsPage):
    title = "Appearance"
    description = "Choose a theme, colors, typography, and window effects."
    icon = "palette"

    def __init__(self, app: DrarchyApplication, state: SettingsState) -> None:
        super().__init__(app, state)
        theme = app.theme
        themes = app.theme_manager.find_themes(include_bundled=True)
        themes[theme.meta.id] = theme
        self._themes = themes
        self._base_theme = theme

        visual = self.group("Theme & colors")
        state.set_value("appearance.theme", theme.meta.id)
        self._theme_choice = self.row(
            visual,
            "Theme",
            "Preview a Drarchy theme in this window.",
            self.combo(
                "appearance.theme",
                [
                    (item.meta.name, key)
                    for key, item in sorted(
                        themes.items(), key=lambda entry: entry[1].meta.name.casefold()
                    )
                ],
            ),
            icon="paintbrush",
        )
        self._accent_choice = self.row(
            visual,
            "Accent color",
            "Choose the highlight color for active controls.",
            self.combo(
                "appearance.accent",
                [
                    ("Theme accent", "primary"),
                    ("Secondary", "secondary"),
                    ("Green", "success"),
                    ("Amber", "warning"),
                    ("Red", "error"),
                ],
                default="primary",
            ),
            icon="highlighter",
        )
        visual.content_layout.addWidget(PalettePreview(app))

        personal = self.group("Wallpaper & typography")
        self.pending(
            personal, "Wallpaper", "Choose a background for the desktop.", icon="wallpaper"
        )
        theme_fonts = {item.fonts.ui for item in themes.values()}
        families = sorted(set(QFontDatabase.families()) | theme_fonts)
        self.row(
            personal,
            "Interface font",
            "Choose a typeface for application text.",
            self.combo("appearance.font", options(*families), default=theme.fonts.ui),
            icon="type",
        )
        self.row(
            personal,
            "Font size",
            "Set the size of interface text.",
            self.slider(
                "appearance.font_size",
                (8, max(28, theme.fonts.ui_size)),
                default=theme.fonts.ui_size,
                format_value=lambda n: f"{n} px",
            ),
            icon="a-large-small",
        )

        effects = self.group("Window effects")
        self.row(
            effects,
            "Corner rounding",
            "Set the radius of window corners.",
            self.slider(
                "appearance.rounding",
                (0, max(32, theme.window.rounding)),
                default=theme.window.rounding,
                format_value=lambda n: f"{n} px",
            ),
            icon="square",
        )
        self.row(
            effects,
            "Window opacity",
            "Set the opacity of active windows.",
            self.slider(
                "appearance.opacity",
                (0, 100),
                scale=100,
                default=theme.window.active_opacity,
                format_value=lambda n: f"{n}%",
            ),
            icon="contrast",
        )
        self.row(
            effects,
            "Background blur",
            "Soften the area behind translucent windows.",
            self.toggle("appearance.blur", default=theme.effects.blur),
            icon="image",
        )
        self.row(
            effects,
            "Window shadows",
            "Add depth around floating windows.",
            self.toggle("appearance.shadow", default=theme.effects.shadow),
            icon="layers",
        )
        self._theme_choice.currentIndexChanged.connect(self._select_theme)
        self._accent_choice.currentIndexChanged.connect(self._apply_preview)

    def _select_theme(self) -> None:
        self._base_theme = self._themes[self._theme_choice.currentData()]
        self._apply_preview()

    def _apply_preview(self) -> None:
        theme = self._base_theme
        accent = self._accent_choice.currentData()
        if accent != "primary":
            color = getattr(theme.colors, accent)
            theme = replace(theme, colors=replace(theme.colors, primary=color, border_active=color))
        self.app.apply_theme(theme)

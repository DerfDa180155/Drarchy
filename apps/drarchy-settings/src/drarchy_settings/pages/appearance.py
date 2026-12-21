from dataclasses import replace

from drarchy_core import DesktopThemeManager
from drarchy_core.exceptions import ThemeError
from drarchy_ui import DrarchyApplication, DrarchyLabel
from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QFontDatabase

from ..state import SettingsState
from ..widgets.palette import PalettePreview
from .base import SettingsPage, options


class AppearancePage(SettingsPage):
    title = "Appearance"
    description = "Choose a theme, colors, typography, and window effects."
    icon = "palette"
    theme_pending_changed = Signal(bool)

    def __init__(self, app: DrarchyApplication, state: SettingsState) -> None:
        super().__init__(app, state)
        theme = app.theme_resolution.theme
        themes = app.theme_manager.find_themes(include_bundled=True)
        themes[theme.meta.id] = theme
        self._themes = themes
        self._base_theme = theme
        self._desktop_themes = DesktopThemeManager(app.theme_manager)
        self._applied_theme = theme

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
        self._color_deviations = DrarchyLabel(variant="muted")
        self._color_deviations.setObjectName("appearance.color_deviations")
        self._apply_status = DrarchyLabel(variant="body")
        self._apply_status.setObjectName("appearance.apply_status")
        for label in (self._color_deviations, self._apply_status):
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.hide()
            visual.content_layout.addWidget(label)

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
        self._refresh_color_deviations()
        self._color_timer = QTimer(self, interval=1000)
        self._color_timer.timeout.connect(self._refresh_color_deviations)
        self._color_timer.start()

    def _select_theme(self) -> None:
        self._base_theme = self._themes[self._theme_choice.currentData()]
        self._show_apply_status("")
        self._apply_preview()
        pending = self._theme_choice.currentData() != self._applied_theme.meta.id
        self.theme_pending_changed.emit(pending)

    def discard_pending_theme(self) -> None:
        key = self._applied_theme.meta.id
        with QSignalBlocker(self._theme_choice), QSignalBlocker(self._accent_choice):
            self._theme_choice.setCurrentIndex(self._theme_choice.findData(key))
            self._accent_choice.setCurrentIndex(self._accent_choice.findData("primary"))
        self.state.set_value("appearance.theme", key)
        self.state.set_value("appearance.accent", "primary")
        self._select_theme()

    def apply_pending_theme(self) -> None:
        theme_id = self._theme_choice.currentData()
        if theme_id == self._applied_theme.meta.id:
            return
        try:
            warnings = self._desktop_themes.apply(theme_id)
        except ThemeError as error:
            self._show_apply_status(str(error))
        else:
            self._applied_theme = self.app.reload_theme(reload_config=False).theme
            self._themes[theme_id] = self._applied_theme
            self._base_theme = self._applied_theme
            if self._accent_choice.currentData() != "primary":
                self._apply_preview()
            self.theme_pending_changed.emit(False)
            self._show_apply_status("\n".join(warnings))
        self._refresh_color_deviations()

    def _show_apply_status(self, message: str) -> None:
        self._apply_status.setText(message)
        self._apply_status.setVisible(bool(message))

    def _refresh_color_deviations(self) -> None:
        details = []
        has_deviations = False
        for status in self._desktop_themes.color_status(self._applied_theme):
            name = f"{status.service} ({status.path.name})"
            if status.problem:
                details.append(f"{name} · {status.problem}")
            elif status.deviations:
                has_deviations = True
                details.append(f"{name} · Custom colors")
                details.extend(
                    f"{change.name}  {change.actual or 'Missing'}"
                    f"  (theme value {change.expected or 'undefined'})"
                    for change in status.deviations
                )
        if has_deviations:
            details.append("Applying a theme replaces custom colors after backing up the files.")
        message = "\n".join(details)
        if message != self._color_deviations.text():
            self._color_deviations.setText(message)
            self._color_deviations.setVisible(bool(message))

    def _apply_preview(self) -> None:
        theme = self._base_theme
        accent = self._accent_choice.currentData()
        if accent != "primary":
            color = getattr(theme.colors, accent)
            theme = replace(theme, colors=replace(theme.colors, primary=color, border_active=color))
        self.app.apply_theme(theme)

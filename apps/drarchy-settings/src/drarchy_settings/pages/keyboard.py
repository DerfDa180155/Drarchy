from drarchy_ui import DrarchyLabel
from PySide6.QtCore import QSignalBlocker

from .base import SettingsPage, setting_combo

LAYOUTS = [
    ("German", "de"),
    ("English (US)", "us"),
    ("English (UK)", "gb"),
    ("French", "fr"),
    ("Spanish", "es"),
]
VARIANTS = {
    "de": [("No dead keys", "nodeadkeys"), ("Neo 2", "neo")],
    "us": [("International", "intl"), ("Dvorak", "dvorak"), ("Colemak", "colemak")],
    "gb": [("International", "intl")],
    "fr": [("BÉPO", "bepo"), ("No dead keys", "nodeadkeys")],
    "es": [("No dead keys", "nodeadkeys")],
}


class KeyboardPage(SettingsPage):
    title = "Keyboard"
    description = "Set the keyboard layout, repeat behavior, and review shortcuts."
    icon = "keyboard"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        layout = self.group("Layout")
        self._layout_choice = self.row(
            layout,
            "Keyboard layout",
            "Choose the main key arrangement.",
            self.combo("input.keyboard.layout", LAYOUTS),
            icon="languages",
        )
        self._variant_choice = self.row(
            layout,
            "Keyboard variant",
            "Choose a variation of the selected layout.",
            setting_combo("input.keyboard.variant"),
            icon="list-filter",
        )
        self._layout_choice.currentIndexChanged.connect(self._show_variants)
        self._variant_choice.currentIndexChanged.connect(self._remember_variant)
        self._show_variants()

        repeat = self.group("Key repeat")
        self.pending(repeat, "Repeat rate", "How often a held key repeats.", icon="repeat")
        self.pending(
            repeat, "Repeat delay", "How long to hold a key before it repeats.", icon="timer"
        )
        shortcuts = self.group("Keyboard shortcuts")
        for title, description, keys, icon in (
            ("Open terminal", "Start the default terminal.", "Super + Q", "terminal"),
            ("Close window", "Close the focused window.", "Super + C", "x"),
            ("Lock screen", "Open the session lock screen.", "Super + L", "lock"),
            ("Open file manager", "Start the default file manager.", "Super + E", "folder-open"),
            (
                "Open app launcher",
                "Find and launch an application.",
                "Super + Space",
                "layout-grid",
            ),
            (
                "Toggle floating",
                "Change the focused window between tiled and floating.",
                "Super + V",
                "picture-in-picture",
            ),
            ("Move focus", "Focus the window in the indicated direction.", "Super + Arrow", "move"),
            ("Switch workspace", "Jump to a numbered workspace.", "Super + 1 to 0", "list-ordered"),
            (
                "Move window to workspace",
                "Send the active window to a numbered workspace.",
                "Super + Shift + 1 to 0",
                "arrow-left-right",
            ),
            ("Toggle scratchpad", "Show or hide the special workspace.", "Super + S", "eye"),
        ):
            self.row(
                shortcuts, title, description, DrarchyLabel(keys, variant="caption"), icon=icon
            )

    def _show_variants(self) -> None:
        layout = self._layout_choice.currentData()
        variant = self.state.value(f"input.keyboard.variants.{layout}", "")
        with QSignalBlocker(self._variant_choice):
            self._variant_choice.clear()
            for label, value in [("Default", ""), *VARIANTS[layout]]:
                self._variant_choice.addItem(label, value)
            self._variant_choice.setCurrentIndex(self._variant_choice.findData(variant))
        self._remember_variant()

    def _remember_variant(self) -> None:
        layout = self._layout_choice.currentData()
        self.state.set_value(
            f"input.keyboard.variants.{layout}", self._variant_choice.currentData()
        )

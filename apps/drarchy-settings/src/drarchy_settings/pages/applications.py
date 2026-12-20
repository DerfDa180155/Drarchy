from .base import SettingsPage


class ApplicationsPage(SettingsPage):
    title = "Default Applications"
    description = "Choose the applications used for common desktop tasks."
    icon = "app-window"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        web = self.group("Web")
        self.row(
            web,
            "Web browser",
            "Open web links with this browser.",
            self.combo(
                "applications.browser",
                [
                    ("Firefox", "firefox"),
                    ("Chromium", "chromium"),
                    ("Brave", "brave"),
                    ("Vivaldi", "vivaldi"),
                ],
            ),
            icon="globe",
        )
        desktop = self.group("Desktop tools")
        self.row(
            desktop,
            "Terminal",
            "Open a command-line terminal.",
            self.combo(
                "applications.terminal",
                [("Kitty", "kitty"), ("Alacritty", "alacritty"), ("Foot", "foot")],
            ),
            icon="terminal",
        )
        self.row(
            desktop,
            "File manager",
            "Open folders and browse files.",
            self.combo(
                "applications.file_manager",
                [("Dolphin", "dolphin"), ("Thunar", "thunar"), ("Nautilus", "nautilus")],
            ),
            icon="folder-open",
        )
        self.row(
            desktop,
            "Application launcher",
            "Find and open installed applications.",
            self.combo(
                "applications.launcher", [("Wofi", "wofi"), ("Fuzzel", "fuzzel"), ("Rofi", "rofi")]
            ),
            icon="layout-grid",
        )

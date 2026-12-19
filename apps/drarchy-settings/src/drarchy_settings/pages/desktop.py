from .base import SettingsPage, options


class DesktopPage(SettingsPage):
    title = "Desktop"
    description = "Arrange windows, control focus, and organize workspaces."
    icon = "settings"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        window = app.theme.window
        layout = self.group("Layout & spacing")
        self.row(
            layout,
            "Window layout",
            "Choose how tiled windows are arranged.",
            self.combo(
                "desktop.layout",
                [("Dwindle", "dwindle"), ("Master", "master"), ("Scrolling", "scrolling")],
            ),
        )
        for key, title, description, initial in (
            ("gaps_inner", "Inner gaps", "Space between tiled windows.", window.gaps_inner),
            (
                "gaps_outer",
                "Outer gaps",
                "Space between windows and screen edges.",
                window.gaps_outer,
            ),
            (
                "border_width",
                "Border width",
                "Thickness of the window outline.",
                window.border_width,
            ),
        ):
            self.row(
                layout,
                title,
                description,
                self.slider(
                    f"desktop.{key}",
                    (0, max(48, initial)),
                    default=initial,
                    format_value=lambda n: f"{n} px",
                ),
            )

        behavior = self.group("Window behavior")
        self.row(
            behavior,
            "Animations",
            "Animate window and workspace transitions.",
            self.toggle("desktop.animations"),
        )
        self.row(
            behavior,
            "Window focus",
            "Choose how focus moves between windows.",
            self.combo("desktop.focus", options("Follow pointer", "Click to focus")),
        )
        self.row(
            behavior,
            "Resize from border",
            "Drag a window border to resize it.",
            self.toggle("desktop.resize_on_border"),
        )

        workspaces = self.group("Workspaces")
        self.pending(workspaces, "Workspace count", "Choose how many workspaces are ready to use.")
        self.pending(
            workspaces,
            "Wrap workspace navigation",
            "Continue from the last workspace back to the first.",
        )

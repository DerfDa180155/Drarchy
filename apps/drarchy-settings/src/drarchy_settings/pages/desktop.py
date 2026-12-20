from .base import SettingsPage, options


class DesktopPage(SettingsPage):
    title = "Desktop"
    description = "Arrange windows, control focus, and organize workspaces."
    icon = "layout-dashboard"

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
            icon="layout-grid",
        )
        for key, title, description, initial, icon in (
            (
                "gaps_inner",
                "Inner gaps",
                "Space between tiled windows.",
                window.gaps_inner,
                "columns-2",
            ),
            (
                "gaps_outer",
                "Outer gaps",
                "Space between windows and screen edges.",
                window.gaps_outer,
                "minimize",
            ),
            (
                "border_width",
                "Border width",
                "Thickness of the window outline.",
                window.border_width,
                "square",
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
                icon=icon,
            )

        behavior = self.group("Window behavior")
        self.row(
            behavior,
            "Animations",
            "Animate window and workspace transitions.",
            self.toggle("desktop.animations"),
            icon="play",
        )
        self.row(
            behavior,
            "Window focus",
            "Choose how focus moves between windows.",
            self.combo("desktop.focus", options("Follow pointer", "Click to focus")),
            icon="mouse-pointer",
        )
        self.row(
            behavior,
            "Resize from border",
            "Drag a window border to resize it.",
            self.toggle("desktop.resize_on_border"),
            icon="maximize",
        )

        workspaces = self.group("Workspaces")
        self.pending(
            workspaces,
            "Workspace count",
            "Choose how many workspaces are ready to use.",
            icon="list-ordered",
        )
        self.pending(
            workspaces,
            "Wrap workspace navigation",
            "Continue from the last workspace back to the first.",
            icon="repeat",
        )

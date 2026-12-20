from .base import SettingsPage


class MouseTouchpadPage(SettingsPage):
    title = "Mouse & Touchpad"
    description = "Adjust pointer movement, scrolling, tapping, and gestures."
    icon = "mouse"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        mouse = self.group("Mouse")
        self.row(
            mouse,
            "Pointer speed",
            "Fine-tune the speed of the mouse pointer.",
            self.slider(
                "input.mouse.sensitivity",
                (-100, 100),
                scale=100,
                format_value=lambda n: f"{n:+d}%" if n else "0%",
            ),
            icon="mouse-pointer",
        )
        self.pending(
            mouse, "Scroll direction", "Set the direction of the mouse wheel.", icon="arrow-down-up"
        )
        self.pending(
            mouse, "Mouse acceleration", "Choose how movement affects pointer speed.", icon="gauge"
        )

        touchpad = self.group("Touchpad")
        self.pending(
            touchpad, "Enable touchpad", "Allow input from the built-in touchpad.", icon="touchpad"
        )
        self.row(
            touchpad,
            "Natural scrolling",
            "Move content with your fingers.",
            self.toggle("input.touchpad.natural_scroll"),
            icon="chevrons-up-down",
        )
        self.pending(
            touchpad,
            "Tap to click",
            "Tap the touchpad instead of pressing it.",
            icon="mouse-pointer-click",
        )
        self.row(
            touchpad,
            "Touchpad gestures",
            "Use a three-finger swipe to switch workspaces.",
            self.toggle("input.touchpad.gestures", default=True),
            icon="arrow-left-right",
        )

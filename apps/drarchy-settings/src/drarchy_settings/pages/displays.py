from ..widgets.displays import DisplayPreview
from .base import SettingsPage


class DisplaysPage(SettingsPage):
    title = "Displays"
    description = "Arrange monitors and configure display settings."
    icon = "monitor"

    def __init__(self, app, state) -> None:
        super().__init__(app, state)
        overview = self.group("Display arrangement")
        overview.content_layout.addWidget(DisplayPreview(app))

        configuration = self.group("Display configuration")
        for title, description in (
            ("Selected display", "Choose which display to configure."),
            ("Resolution", "Set the display's pixel dimensions."),
            ("Refresh rate", "Choose how often the screen refreshes."),
            ("Scale", "Change the size of text and other interface elements."),
            ("Orientation", "Rotate the image on this display."),
            ("Primary display", "Choose the main display."),
        ):
            self.pending(configuration, title, description)

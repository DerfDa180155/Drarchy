from drarchy_core import Theme
from drarchy_ui import DrarchyApplication, DrarchyLabel, get_icon
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class DisplayPreview(QWidget):
    """Show the availability of the display arrangement."""

    def __init__(self, app: DrarchyApplication) -> None:
        super().__init__()
        self.setAccessibleName("Display arrangement")
        self._layout = QVBoxLayout(self)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon = QLabel()
        self._icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._layout.addWidget(self._icon)
        self._layout.addWidget(DrarchyLabel("Coming soon", variant="muted"))
        app.theme_changed.connect(self._update_theme)
        self._update_theme(app.theme)

    def _update_theme(self, theme: Theme) -> None:
        self._layout.setContentsMargins(0, theme.spacing.lg, 0, theme.spacing.lg)
        self._layout.setSpacing(theme.spacing.sm)
        side = theme.ui.icon_size + theme.spacing.sm
        icon = get_icon("monitor", theme.colors.text_muted)
        self._icon.setPixmap(icon.pixmap(QSize(side, side), self.devicePixelRatioF()))

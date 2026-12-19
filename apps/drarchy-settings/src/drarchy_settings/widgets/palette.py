from drarchy_core import Theme
from drarchy_ui import DrarchyApplication, DrarchyLabel, to_qcolor, to_qss_color
from PySide6.QtWidgets import QFrame, QGridLayout, QWidget


class PalettePreview(QWidget):
    """Display the active theme's main color tokens."""

    def __init__(self, app: DrarchyApplication) -> None:
        super().__init__()
        self.setAccessibleName("Theme palette")
        self._layout = QGridLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._swatches: dict[str, QFrame] = {}
        self._labels: dict[str, DrarchyLabel] = {}
        for column, (token, title) in enumerate(
            (
                ("background", "Background"),
                ("surface", "Surface"),
                ("primary", "Accent"),
                ("secondary", "Secondary"),
                ("text", "Text"),
                ("border_inactive", "Border"),
            )
        ):
            swatch = QFrame()
            label = DrarchyLabel(title, variant="caption")
            label.setWordWrap(True)
            self._layout.addWidget(swatch, 0, column)
            self._layout.addWidget(label, 1, column)
            self._layout.setColumnStretch(column, 1)
            self._swatches[token] = swatch
            self._labels[token] = label
        app.theme_changed.connect(self._update_palette)
        self._update_palette(app.theme)

    def _update_palette(self, theme: Theme) -> None:
        self._layout.setHorizontalSpacing(theme.spacing.sm)
        self._layout.setVerticalSpacing(theme.spacing.xs)
        for token, swatch in self._swatches.items():
            color = getattr(theme.colors, token)
            swatch.setFixedHeight(theme.ui.input_height)
            swatch.setToolTip(color)
            label = self._labels[token]
            label.setAccessibleDescription(color)
            swatch.setStyleSheet(
                f"background: {to_qss_color(to_qcolor(color))};"
                f"border: {theme.ui.border_width}px solid "
                f"{to_qss_color(to_qcolor(theme.colors.border_inactive))};"
                f"border-radius: {theme.ui.radius}px;"
            )

from drarchy_core import Theme
from drarchy_ui import DrarchyApplication
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QWidget


class WaybarPreview(QWidget):
    """Draw the status bar and its three module zones inside a desktop preview."""

    def __init__(self, app: DrarchyApplication) -> None:
        super().__init__()
        self._app = app
        self._groups: tuple[list[str], ...] = ([], [], [])
        self._position = "Top"
        self.setAccessibleName("Waybar preview")
        app.theme_changed.connect(self._update_theme)
        self._update_theme(app.theme)

    def set_modules(self, position: str, groups: tuple[list[str], ...]) -> None:
        self._position = position
        self._groups = groups
        details = [
            f"{area} modules · {', '.join(group) if group else 'None enabled'}"
            for area, group in zip(("Left", "Center", "Right"), groups, strict=True)
        ]
        self.setAccessibleDescription(". ".join([f"{position} position", *details]))
        self.setToolTip("\n".join(details))
        self.update()

    def _update_theme(self, theme: Theme) -> None:
        self.setFixedHeight(theme.ui.button_height * 3)
        self.update()

    def paintEvent(self, event) -> None:
        qt_theme = self._app.qt_theme
        theme = qt_theme.theme
        border = theme.ui.border_width
        radius = theme.ui.radius
        spacing = theme.spacing
        bar_height = theme.ui.button_height
        desktop = QRectF(self.rect()).adjusted(border, border, -border, -border)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(qt_theme.color("border_inactive"), border))
            painter.setBrush(qt_theme.color("background"))
            painter.drawRoundedRect(desktop, radius, radius)

            window = QRectF(0, 0, desktop.width() / 3, bar_height)
            window.moveCenter(desktop.center())
            window.translate(0, bar_height / 2 if self._position == "Top" else -bar_height / 2)
            painter.setBrush(qt_theme.color("surface_alt"))
            painter.drawRoundedRect(window, radius, radius)
            title_bar = window.adjusted(spacing.sm, spacing.sm, -spacing.sm, 0)
            title_bar.setHeight(spacing.xs)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qt_theme.color("border_inactive"))
            painter.drawRoundedRect(title_bar, spacing.xs, spacing.xs)

            bar_top = desktop.top() if self._position == "Top" else desktop.bottom() - bar_height
            bar = QRectF(desktop.left(), bar_top, desktop.width(), bar_height)
            painter.setPen(QPen(qt_theme.color("border_inactive"), border))
            painter.setBrush(qt_theme.color("surface_alt"))
            painter.drawRoundedRect(bar, radius, radius)
            self._draw_modules(painter, bar)

    def _draw_modules(self, painter: QPainter, bar: QRectF) -> None:
        qt_theme = self._app.qt_theme
        theme = qt_theme.theme
        spacing = theme.spacing
        painter.setFont(qt_theme.font(pixel_size=theme.fonts.small_size))
        metrics = painter.fontMetrics()
        painter.setPen(qt_theme.color("text"))
        left, center, right = ("  ·  ".join(group) for group in self._groups)
        center_width = min(metrics.horizontalAdvance(center) + 2 * spacing.sm, bar.width() / 3)
        side_width = max(0, (bar.width() - center_width) / 2 - spacing.md)
        alignment = Qt.AlignmentFlag
        for text, rect, align, elide in (
            (
                left,
                QRectF(bar.left() + spacing.sm, bar.top(), side_width, bar.height()),
                alignment.AlignLeft,
                Qt.TextElideMode.ElideRight,
            ),
            (
                center,
                QRectF(bar.center().x() - center_width / 2, bar.top(), center_width, bar.height()),
                alignment.AlignHCenter,
                Qt.TextElideMode.ElideRight,
            ),
            (
                right,
                QRectF(bar.right() - side_width - spacing.sm, bar.top(), side_width, bar.height()),
                alignment.AlignRight,
                Qt.TextElideMode.ElideLeft,
            ),
        ):
            painter.drawText(
                rect,
                align | alignment.AlignVCenter,
                metrics.elidedText(text, elide, int(rect.width())),
            )

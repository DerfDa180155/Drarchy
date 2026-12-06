"""A checkable switch using standard QAbstractButton behavior."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPaintEvent, QPalette, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from ._style import active_qt_theme, bind_theme


class DrarchySwitch(QAbstractButton):
    """A compact toggle with mouse and keyboard interaction."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        checked: bool = False,
        accessible_name: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        if accessible_name is not None:
            self.setAccessibleName(accessible_name)
        bind_theme(self._update_theme)

    def _update_theme(self) -> None:
        self.updateGeometry()
        self.update()

    def _dimensions(self) -> tuple[int, int, int]:
        qt_theme = active_qt_theme()
        if qt_theme is None:
            height = self.fontMetrics().height()
            return height, max(2, height // 6), 1
        ui, spacing = qt_theme.theme.ui, qt_theme.theme.spacing
        height = max(ui.icon_size, ui.input_height - 2 * spacing.sm, 4)
        return height, max(1, min(height // 4, spacing.xs)), max(1, ui.border_width)

    def sizeHint(self) -> QSize:
        height, padding, stroke = self._dimensions()
        return QSize(2 * height - padding + 4 * stroke, height + 4 * stroke)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, event: QPaintEvent) -> None:
        height, padding, stroke = self._dimensions()
        track = QRectF(0, 0, 2 * height - padding, height)
        track.moveCenter(QRectF(self.rect()).center())
        qt_theme = active_qt_theme()
        checked = self.isChecked()
        enabled = self.isEnabled()
        colors = self.palette()
        role = QPalette.ColorRole
        if qt_theme is None:
            fill = colors.color(role.Highlight if checked else role.Mid)
            knob = colors.color(role.HighlightedText if checked else role.Base)
            focus = colors.color(role.Highlight)
        else:
            fill_token = "primary" if checked else "border_inactive"
            if not enabled:
                fill_token = "disabled_border"
            elif checked and self.isDown():
                fill_token = "primary_pressed"
            elif checked and self.underMouse():
                fill_token = "primary_hover"
            elif not checked and self.underMouse():
                fill_token = "text_muted"
            fill = qt_theme.color(fill_token)
            knob = qt_theme.contrast_text(fill) if enabled else qt_theme.color("disabled_text")
            focus = qt_theme.color("focus")

        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if self.hasFocus() and enabled:
                outline = track.adjusted(-stroke, -stroke, stroke, stroke)
                painter.setPen(QPen(focus, stroke))
                painter.drawRoundedRect(outline, height / 2 + stroke, height / 2 + stroke)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(track, height / 2, height / 2)
            diameter = height - 2 * padding
            on_right = checked != (self.layoutDirection() == Qt.LayoutDirection.RightToLeft)
            left = track.right() - padding - diameter if on_right else track.left() + padding
            painter.setBrush(knob)
            painter.drawEllipse(QRectF(left, track.top() + padding, diameter, diameter))

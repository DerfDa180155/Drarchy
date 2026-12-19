"""Drag handles and insertion feedback for Waybar modules."""

from drarchy_core import Theme
from drarchy_ui import DrarchyApplication, DrarchyCard, DrarchyIconButton, DrarchySettingsRow
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QFrame, QScrollArea


class ModuleDragHandle(DrarchyIconButton):
    drag_moved = Signal(QPoint)
    drag_finished = Signal(QPoint)
    drag_cancelled = Signal()
    step_requested = Signal(int)

    def __init__(self, app: DrarchyApplication, title: str) -> None:
        super().__init__(
            QIcon(),
            accessible_name=f"Reorder {title}",
            tooltip="Drag to reorder, or focus this handle and use the Up and Down keys.",
        )
        self._app = app
        self._origin: QPoint | None = None
        self._dragging = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        app.theme_changed.connect(self._update_icon)
        self._update_icon(app.theme)

    def _update_icon(self, theme: Theme) -> None:
        side = theme.ui.icon_size
        ratio = self.devicePixelRatioF()
        pixmap = QPixmap(round(side * ratio), round(side * ratio))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        with QPainter(pixmap) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self._app.qt_theme.color("text_muted"))
            radius = side / 13
            for column in (0.35, 0.65):
                for row in (0.25, 0.5, 0.75):
                    painter.drawEllipse(QPointF(side * column, side * row), radius, radius)
        self.setIcon(QIcon(pixmap))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.globalPosition().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._origin is None or not event.buttons() & Qt.MouseButton.LeftButton:
            super().mouseMoveEvent(event)
            return
        position = event.globalPosition().toPoint()
        if not self._dragging:
            if (position - self._origin).manhattanLength() < QApplication.startDragDistance():
                return
            self._dragging = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.drag_moved.emit(position)
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            dragging = self._dragging
            self._reset_drag()
            if dragging:
                self.drag_finished.emit(event.globalPosition().toPoint())
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.step_requested.emit(-1 if event.key() == Qt.Key.Key_Up else 1)
            event.accept()
        elif event.key() == Qt.Key.Key_Escape and self._dragging:
            self._cancel_drag()
            event.accept()
        else:
            super().keyPressEvent(event)

    def event(self, event) -> bool:
        if event.type() in (QEvent.Type.UngrabMouse, QEvent.Type.Hide) and self._dragging:
            self._cancel_drag()
        return super().event(event)

    def _cancel_drag(self) -> None:
        self._reset_drag()
        self.drag_cancelled.emit()

    def _reset_drag(self) -> None:
        self._origin = None
        if self._dragging:
            self._dragging = False
            self.setDown(False)
            self.setCursor(Qt.CursorShape.OpenHandCursor)


class ModuleDropIndicator(QFrame):
    """Mark the insertion point and scroll when a drag reaches a viewport edge."""

    def __init__(
        self, app: DrarchyApplication, page: QScrollArea, cards: dict[str, DrarchyCard]
    ) -> None:
        super().__init__(page.viewport())
        self._app = app
        self._page = page
        self._cards = cards
        self._position: QPoint | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAutoFillBackground(True)
        self.hide()
        self._timer = QTimer(self, interval=35)
        self._timer.timeout.connect(self._scroll_at_edge)
        app.theme_changed.connect(self._update_theme)
        self._update_theme(app.theme)

    def _update_theme(self, theme: Theme) -> None:
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, self._app.qt_theme.color("primary"))
        self.setPalette(palette)
        self.setFixedHeight(theme.ui.border_width + theme.spacing.xs // 2)

    def track(self, position: QPoint) -> None:
        self._position = position
        if not self._timer.isActive():
            self._timer.start()
        self._show_target(position)

    def finish(self, position: QPoint) -> tuple[str, int] | None:
        target = self._show_target(position)
        self.clear()
        return target

    def clear(self) -> None:
        self._position = None
        self._timer.stop()
        self.hide()

    def _show_target(self, position: QPoint) -> tuple[str, int] | None:
        viewport = self._page.viewport()
        if viewport.rect().contains(viewport.mapFromGlobal(position)):
            for group, card in self._cards.items():
                point = card.mapFromGlobal(position)
                if card.rect().contains(point):
                    return group, self._mark_insertion(card, point.y())
        self.hide()
        return None

    def _mark_insertion(self, card: DrarchyCard, y: int) -> int:
        layout = card.content_layout
        margins = layout.contentsMargins()
        rows = [
            widget.geometry()
            for index in range(layout.count())
            if isinstance(widget := layout.itemAt(index).widget(), DrarchySettingsRow)
        ]
        index = sum(rect.center().y() < y for rect in rows)
        before = rows[index - 1].bottom() if index else 0
        after = rows[index].top() if index < len(rows) else card.height()
        top = (before + after - self.height()) // 2 if rows else margins.top() // 2
        viewport = self._page.viewport()
        point = card.mapTo(viewport, QPoint(margins.left(), top))
        self.setGeometry(
            point.x(), point.y(), card.width() - margins.left() - margins.right(), self.height()
        )
        self.raise_()
        self.show()
        return index

    def _scroll_at_edge(self) -> None:
        if self._position is None:
            return
        viewport = self._page.viewport()
        point = viewport.mapFromGlobal(self._position)
        if not viewport.rect().contains(point):
            return
        spacing = self._app.theme.spacing
        edge = min(spacing.xxl, viewport.height() // 3)
        scrollbar = self._page.verticalScrollBar()
        previous = scrollbar.value()
        if point.y() < edge:
            scrollbar.setValue(previous - spacing.sm)
        elif point.y() >= viewport.height() - edge:
            scrollbar.setValue(previous + spacing.sm)
        if scrollbar.value() != previous:
            self._show_target(self._position)

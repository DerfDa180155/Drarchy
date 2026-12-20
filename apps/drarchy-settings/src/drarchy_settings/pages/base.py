"""Shared layout and state bindings for settings pages."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar

from drarchy_core import Theme
from drarchy_ui import (
    DrarchyApplication,
    DrarchyCard,
    DrarchyCheckbox,
    DrarchyComboBox,
    DrarchyLabel,
    DrarchySection,
    DrarchySettingsRow,
    DrarchySlider,
    DrarchySwitch,
    get_icon,
    to_qcolor,
    to_qss_color,
)
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from ..state import SettingsState

Control = TypeVar("Control", bound=QWidget)


@dataclass(frozen=True)
class SearchEntry:
    title: str
    description: str
    icon: str
    row: DrarchySettingsRow

    @property
    def group(self) -> str:
        return self.row.parentWidget().accessibleName()


class PageScrollArea(QScrollArea):
    """A scrollable content column with theme spacing."""

    def __init__(self, app: DrarchyApplication) -> None:
        super().__init__()
        self.app = app
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        self.content = QVBoxLayout(body)
        self.content.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setWidget(body)
        app.theme_changed.connect(self._update_spacing)
        self._update_spacing(app.theme)

    def _update_spacing(self, theme: Theme) -> None:
        spacing = theme.spacing
        self.content.setContentsMargins(spacing.xxl, spacing.xl, spacing.xxl, spacing.xxl)
        self.content.setSpacing(spacing.xl)


class SettingsPage(PageScrollArea):
    """Compose the standard Drarchy settings components into one page."""

    title: str
    description: str
    icon: str

    def __init__(self, app: DrarchyApplication, state: SettingsState) -> None:
        super().__init__(app)
        self.state = state
        self.entries: list[SearchEntry] = []
        self.setAccessibleName(self.title)
        header = QWidget()
        layout = QHBoxLayout(header)
        layout.setContentsMargins(0, 0, 0, 0)
        self._header_layout = layout
        self._heading_icon = QLabel()
        layout.addWidget(self._heading_icon)
        labels = QVBoxLayout()
        labels.setSpacing(0)
        labels.addWidget(DrarchyLabel(self.title, variant="heading"))
        description = DrarchyLabel(self.description, variant="muted")
        description.setWordWrap(True)
        labels.addWidget(description)
        layout.addLayout(labels, 1)
        self.content.addWidget(header)
        app.theme_changed.connect(self._update_heading)
        self._update_heading(app.theme)

    def _update_heading(self, theme: Theme) -> None:
        self._header_layout.setSpacing(theme.spacing.md)
        icon = get_icon(self.icon, theme.colors.primary)
        side = theme.ui.icon_size + theme.spacing.xs
        self._heading_icon.setPixmap(icon.pixmap(QSize(side, side), self.devicePixelRatioF()))
        tile = side + 2 * theme.spacing.sm
        self._heading_icon.setFixedSize(tile, tile)
        self._heading_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._heading_icon.setStyleSheet(
            f"background: {to_qss_color(to_qcolor(theme.colors.surface_alt))};"
            f"border-radius: {theme.ui.radius}px;"
        )

    def group(self, title: str) -> DrarchyCard:
        section = DrarchySection(title)
        card = DrarchyCard()
        card.setAccessibleName(title)
        section.content_layout.addWidget(card)
        self.content.addWidget(section)
        return card

    def row(
        self, card: DrarchyCard, title: str, description: str, control: Control, *, icon: str
    ) -> Control:
        target = control.focusProxy()
        if target is not None:
            target.setAccessibleName(title)
            target.setAccessibleDescription(description)
        row = DrarchySettingsRow(title, control, description=description, icon=icon)
        card.content_layout.addWidget(row)
        self.entries.append(SearchEntry(title, description, icon, row))
        return control

    def pending(self, card: DrarchyCard, title: str, description: str, *, icon: str) -> None:
        self.row(card, title, description, DrarchyLabel("Coming soon", variant="muted"), icon=icon)

    def combo(
        self, key: str, choices: Sequence[tuple[str, Any]], *, default: Any = None
    ) -> DrarchyComboBox:
        combo = setting_combo(key)
        for label, value in choices:
            combo.addItem(label, value)
        value = self.state.value(key, default)
        index = combo.findData(value)
        if index < 0 and value is not None:
            combo.addItem(str(value), value)
            index = combo.count() - 1
        combo.setCurrentIndex(index if index >= 0 else 0)
        self.state.set_value(key, combo.currentData())
        combo.currentIndexChanged.connect(
            lambda index: self.state.set_value(key, combo.itemData(index)) if index >= 0 else None
        )
        return combo

    def toggle(
        self, key: str, *, default: bool = False, checkbox: bool = False
    ) -> DrarchySwitch | DrarchyCheckbox:
        checked = self.state.value(key, default)
        control = DrarchyCheckbox(checked=checked) if checkbox else DrarchySwitch(checked=checked)
        control.setObjectName(key)
        self.state.set_value(key, checked)
        control.toggled.connect(lambda checked: self.state.set_value(key, checked))
        return control

    def slider(
        self,
        key: str,
        limits: tuple[int, int],
        *,
        default: int | float = 0,
        scale: int = 1,
        format_value: Callable[[int], str] = str,
    ) -> QWidget:
        return ValueSlider(self.app, self.state, key, limits, default, scale, format_value)


def setting_combo(name: str) -> DrarchyComboBox:
    combo = DrarchyComboBox()
    combo.setObjectName(name)
    combo.setSizeAdjustPolicy(combo.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(12)
    return combo


class ValueSlider(QWidget):
    """Pair a shared slider with its live value and expose the slider as the focus target."""

    def __init__(
        self,
        app: DrarchyApplication,
        state: SettingsState,
        key: str,
        limits: tuple[int, int],
        default: int | float,
        scale: int,
        format_value: Callable[[int], str],
    ) -> None:
        super().__init__()
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._slider = DrarchySlider()
        self._slider.setObjectName(key)
        self._slider.setRange(*limits)
        self._slider.setValue(round(state.value(key, default) * scale))
        self._label = DrarchyLabel(variant="caption")
        self._label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._layout.addWidget(self._slider, 1)
        self._layout.addWidget(self._label)
        self.setFocusProxy(self._slider)

        def display_value(value: int) -> None:
            state.set_value(key, value / scale if scale != 1 else value)
            self._label.setText(format_value(value))

        self._slider.valueChanged.connect(display_value)
        display_value(self._slider.value())
        app.theme_changed.connect(self._update_metrics)
        self._update_metrics(app.theme)

    def _update_metrics(self, theme: Theme) -> None:
        self._layout.setSpacing(theme.spacing.sm)
        self._slider.setMinimumWidth(theme.spacing.xxl * 3)


def options(*labels: str) -> list[tuple[str, str]]:
    return [(label, label) for label in labels]

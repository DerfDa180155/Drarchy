"""Explore Drarchy Widgets and preview themes within this process."""

from __future__ import annotations

import sys
from pathlib import Path

from drarchy_core import PathManager, Theme
from drarchy_core.exceptions import ThemeError
from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from drarchy_ui import (
    DrarchyApplication,
    DrarchyButton,
    DrarchyCard,
    DrarchyCheckbox,
    DrarchyComboBox,
    DrarchyIconButton,
    DrarchyInput,
    DrarchyLabel,
    DrarchySection,
    DrarchySettingsRow,
    DrarchySidebar,
    DrarchySlider,
    DrarchySwitch,
    DrarchyWindow,
    to_qcolor,
)
from drarchy_ui.widgets.button import ButtonVariant


class GalleryPage(QScrollArea):
    """Provide a scrollable page with consistent theme spacing."""

    def __init__(self, app: DrarchyApplication, title: str) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        self.content = QVBoxLayout(body)
        self.content.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.content.addWidget(DrarchyLabel(title, variant="heading"))
        self.setWidget(body)
        self._app = app
        app.theme_changed.connect(self._update_spacing)
        self._update_spacing()

    def _update_spacing(self) -> None:
        spacing = self._app.theme.spacing
        self.content.setContentsMargins(spacing.xxl, spacing.xl, spacing.xxl, spacing.xl)
        self.content.setSpacing(spacing.xl)


def buttons_page(app: DrarchyApplication) -> GalleryPage:
    page = GalleryPage(app, "Buttons")
    actions = DrarchySection("Button variants")
    grid = QGridLayout()
    status = DrarchyLabel("Choose an action to see its clicked signal.", variant="muted")
    examples: tuple[tuple[str, ButtonVariant], ...] = (
        ("Save changes", "primary"),
        ("Cancel", "secondary"),
        ("Details", "outline"),
        ("Skip", "ghost"),
        ("Delete", "danger"),
        ("Confirm", "success"),
    )
    for index, (text, variant) in enumerate(examples):
        icon = "check" if variant == "success" else None
        button = DrarchyButton(text, variant=variant, icon=icon)
        button.clicked.connect(lambda checked=False, name=text: status.setText(f"{name} clicked."))
        grid.addWidget(button, index // 3, index % 3)
    actions.content_layout.addLayout(grid)
    disabled = DrarchyButton("Unavailable", variant="primary")
    disabled.setEnabled(False)
    actions.content_layout.addWidget(disabled, alignment=Qt.AlignmentFlag.AlignLeft)
    page.content.addWidget(actions)

    tools = DrarchySection("Icon buttons")
    row = QHBoxLayout()
    for name, label in (("refresh-cw", "Refresh"), ("info", "Show information")):
        button = DrarchyIconButton(name, accessible_name=label, tooltip=label)
        button.clicked.connect(lambda checked=False, name=label: status.setText(f"{name} clicked."))
        row.addWidget(button)
    disabled_tool = DrarchyIconButton("settings", accessible_name="Settings", tooltip="Settings")
    disabled_tool.setEnabled(False)
    row.addWidget(disabled_tool)
    row.addStretch()
    tools.content_layout.addLayout(row)
    page.content.addWidget(tools)
    page.content.addWidget(status)
    return page


def inputs_page(app: DrarchyApplication) -> GalleryPage:
    page = GalleryPage(app, "Inputs")
    fields = DrarchySection("Text fields")
    form = QFormLayout()
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    search = DrarchyInput(placeholder="Search components")
    result = DrarchyLabel("Type a query and press Enter.", variant="muted")
    result.setTextFormat(Qt.TextFormat.PlainText)
    result.setWordWrap(True)
    search.returnPressed.connect(lambda: result.setText(f"Search submitted for {search.text()!r}."))
    form.addRow("&Search", search)
    password = DrarchyInput(placeholder="Enter a password")
    password.setEchoMode(DrarchyInput.EchoMode.Password)
    form.addRow("&Password", password)
    invalid = DrarchyInput(placeholder="Enter a profile name", error=True)
    invalid.textChanged.connect(lambda text: invalid.set_error(not text.strip()))
    invalid.setAccessibleDescription("A name is required.")
    form.addRow("Profile &name", invalid)
    locked = DrarchyInput("Unavailable profile")
    locked.setEnabled(False)
    form.addRow("Disabled input", locked)
    fields.content_layout.addLayout(form)
    page.content.addWidget(fields)
    page.content.addWidget(result)
    return page


def selection_page(app: DrarchyApplication) -> GalleryPage:
    page = GalleryPage(app, "Selection controls")
    toggles = DrarchySection("Toggles")
    checkbox = DrarchyCheckbox("Show status information", checked=True)
    disabled = DrarchyCheckbox("Unavailable preference", checked=True)
    disabled.setEnabled(False)
    toggles.content_layout.addWidget(checkbox)
    toggles.content_layout.addWidget(disabled)
    switch = DrarchySwitch(checked=True)
    label = DrarchyLabel("Enabled", variant="muted")
    switch.toggled.connect(lambda checked: label.setText("Enabled" if checked else "Disabled"))
    toggles.content_layout.addWidget(DrarchySettingsRow("Show previews", switch))
    toggles.content_layout.addWidget(label)
    unavailable = DrarchySwitch()
    unavailable.setEnabled(False)
    toggles.content_layout.addWidget(DrarchySettingsRow("Unavailable switch", unavailable))
    page.content.addWidget(toggles)

    ranges = DrarchySection("Sliders")
    row = QHBoxLayout()
    row.setAlignment(Qt.AlignmentFlag.AlignTop)
    for orientation in (Qt.Orientation.Horizontal, Qt.Orientation.Vertical):
        slider = DrarchySlider(orientation)
        slider.setRange(0, 100)
        slider.setValue(60)
        slider.setAccessibleName(f"{orientation.name} slider")
        value = DrarchyLabel("60", variant="caption")
        slider.valueChanged.connect(lambda position, label=value: label.setText(str(position)))
        if orientation == Qt.Orientation.Vertical:
            slider.setMinimumHeight(3 * app.theme.ui.input_height)
        stretch = int(orientation == Qt.Orientation.Horizontal)
        row.addWidget(slider, stretch, Qt.AlignmentFlag.AlignTop)
        row.addWidget(value, alignment=Qt.AlignmentFlag.AlignTop)
    ranges.content_layout.addLayout(row)
    page.content.addWidget(ranges)

    choices = DrarchySection("Dropdown")
    combo = DrarchyComboBox()
    combo.addItems(["Automatic", "Preferred", "Manual"])
    choices.content_layout.addWidget(DrarchySettingsRow("Display mode", combo, icon="monitor"))
    page.content.addWidget(choices)
    return page


def layouts_page(app: DrarchyApplication) -> GalleryPage:
    page = GalleryPage(app, "Layouts")
    section = DrarchySection("Preferences", description="A section groups related controls.")
    card = DrarchyCard()
    card.content_layout.addWidget(
        DrarchySettingsRow(
            "Project folder",
            DrarchyInput(placeholder="~/Projects"),
            description="A Qt control on the right can use the full standard Qt API.",
            icon="folder",
        )
    )
    card.content_layout.addWidget(
        DrarchySettingsRow(
            "Enable animations",
            DrarchySwitch(checked=True),
            description="This switch controls an example preference.",
        )
    )
    section.content_layout.addWidget(card)
    plain_card = DrarchyCard(bordered=False)
    sample = QLabel("This borderless card contains a standard QLabel.")
    sample.setWordWrap(True)
    plain_card.content_layout.addWidget(sample)
    section.content_layout.addWidget(plain_card)
    page.content.addWidget(section)
    return page


def typography_page(app: DrarchyApplication) -> GalleryPage:
    page = GalleryPage(app, "Typography")
    page.content.addWidget(DrarchyLabel("Desktop appearance", variant="heading"))
    page.content.addWidget(DrarchyLabel("Interface fonts", variant="section"))
    page.content.addWidget(DrarchyLabel("Body text for everyday content.", variant="body"))
    page.content.addWidget(DrarchyLabel("Supporting details", variant="muted"))
    page.content.addWidget(DrarchyLabel("Caption and metadata", variant="caption"))
    page.content.addWidget(DrarchyLabel("~/.config/drarchy/settings.toml", variant="monospace"))
    return page


class ThemePage(GalleryPage):
    """Show the applied Core tokens and preview themes in memory."""

    def __init__(self, app: DrarchyApplication) -> None:
        super().__init__(app, "Theme")
        preview = DrarchySection("Preview")
        self._choices = DrarchyComboBox()
        self._choices.addItem("Configured theme", None)
        available = app.theme_manager.find_themes(include_bundled=True)
        for theme_id, theme in available.items():
            self._choices.addItem(theme.meta.name, theme_id)
        if len(available) <= 1:
            self._choices.addItem("Accent swap", "")
        preview.content_layout.addWidget(DrarchySettingsRow("Theme", self._choices))
        self._status = DrarchyLabel(variant="muted")
        self._status.setTextFormat(Qt.TextFormat.PlainText)
        self._status.setWordWrap(True)
        preview.content_layout.addWidget(self._status)
        self.content.addWidget(preview)

        self._tokens = QGridLayout()
        self.content.addLayout(self._tokens)
        self._swatches: dict[str, QFrame] = {}
        self._values: dict[tuple[str, str], DrarchyLabel] = {}
        mapping = app.theme.to_mapping()
        for column, (key, title) in enumerate(
            (
                ("colors", "Colors"),
                ("fonts", "Fonts"),
                ("spacing", "Spacing"),
                ("ui", "Dimensions"),
            )
        ):
            section = DrarchySection(title)
            self._tokens.addWidget(section, 0, column, Qt.AlignmentFlag.AlignTop)
            for token in mapping[key]:
                row = QHBoxLayout()
                if key == "colors":
                    swatch = QFrame()
                    swatch.setAutoFillBackground(True)
                    row.addWidget(swatch)
                    self._swatches[token] = swatch
                label = DrarchyLabel(variant="monospace" if key == "colors" else "body")
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.setWordWrap(True)
                section.content_layout.addWidget(DrarchyLabel(token.replace("_", " ")))
                row.addWidget(label, 1)
                section.content_layout.addLayout(row)
                self._values[key, token] = label
        app.theme_changed.connect(self._show_tokens)
        self._choices.currentIndexChanged.connect(self._preview)
        self._show_tokens(app.theme)

    def _preview(self, index: int) -> None:
        theme_id = self._choices.itemData(index)
        app = self._app
        try:
            if theme_id is None:
                app.reload_theme()
            elif theme_id:
                app.apply_theme(app.theme_manager.preview_theme(theme_id))
            else:
                base = app.theme_resolution.theme
                data = base.to_mapping()
                colors = data["colors"]
                colors["primary"], colors["secondary"] = colors["secondary"], colors["primary"]
                colors["border_active"] = colors["primary"]
                data["meta"]["name"] = f"{base.meta.name} · Accent swap"
                app.apply_theme(Theme.from_mapping(data, base.source_path))
        except ThemeError as error:
            self._status.setText(str(error))

    def _show_tokens(self, theme: Theme) -> None:
        mapping = theme.to_mapping()
        self._tokens.setHorizontalSpacing(theme.spacing.lg)
        for (group, token), label in self._values.items():
            value = mapping[group][token]
            label.setText(f"{value} px" if isinstance(value, int) else value)
        for token, swatch in self._swatches.items():
            swatch.setFixedSize(theme.ui.icon_size, theme.ui.icon_size)
            palette = swatch.palette()
            palette.setColor(QPalette.ColorRole.Window, to_qcolor(mapping["colors"][token]))
            swatch.setPalette(palette)
        status = theme.meta.name
        resolution = self._app.theme_resolution
        if theme is resolution.theme and resolution.warnings:
            status += "\n" + "\n".join(resolution.warnings)
        self._status.setText(status)


def build_gallery(app: DrarchyApplication) -> DrarchyWindow:
    window = DrarchyWindow()
    window.setWindowTitle("Drarchy Component Gallery")
    central = QWidget()
    layout = QHBoxLayout(central)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    header = DrarchyLabel("Component gallery", variant="section")
    header.setWordWrap(True)
    sidebar = DrarchySidebar(header=header)
    sidebar.add_group("Components")
    stack = QStackedWidget()
    for name, icon, page in (
        ("Buttons", "check", buttons_page(app)),
        ("Inputs", "search", inputs_page(app)),
        ("Selection controls", "settings", selection_page(app)),
        ("Layouts", "folder", layouts_page(app)),
        ("Typography", None, typography_page(app)),
        ("Theme", "palette", ThemePage(app)),
    ):
        stack.addWidget(page)
        sidebar.add_item(name, icon=icon)
    sidebar.current_index_changed.connect(stack.setCurrentIndex)
    layout.addWidget(sidebar)
    layout.addWidget(stack, 1)
    window.setCentralWidget(central)
    return window


def main() -> int:
    checkout = Path(__file__).resolve().parents[3]
    development_root = checkout if (checkout / "themes").is_dir() else None
    app = DrarchyApplication(sys.argv, paths=PathManager(development_root=development_root))
    window = build_gallery(app)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

# Drarchy UI

Drarchy UI provides the shared Qt 6 Widgets, application setup, and layout
components for Drarchy desktop applications. It requires Python 3.11 or newer,
PySide6 6.8 or newer, and Drarchy Core. The package uses Hatchling, and Drarchy
UI's code is MIT-licensed. Development tools include pytest, pytest-qt, Ruff,
and build.

`DrarchyApplication` obtains a validated theme and its resolution diagnostics
from Core. `QtTheme` converts that model to a palette, fonts, and a packaged QSS
template. The widgets use Qt properties for variants and keep their native
signals and methods. Layout components read spacing and dimensions from Core.
The application uses Qt's Fusion style and standard compositor-managed windows.

## Local development

Run these commands from the Drarchy repository root.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e './libs/drarchy-core[dev]' -e './libs/drarchy-ui[dev]'
python libs/drarchy-ui/examples/component_gallery.py
```

Editable installation makes both source trees available to the same application.
The Gallery discovers themes through Core, including the repository's theme when
launched from this checkout. Its **Theme** page displays the Core tokens and
offers installed themes as local previews. When only the bundled theme is
available, **Accent swap** previews a validated, in-memory color variation.

## Application and widgets

```python
import sys

from PySide6.QtWidgets import QVBoxLayout, QWidget

from drarchy_ui import (
    DrarchyApplication,
    DrarchyButton,
    DrarchyInput,
    DrarchySection,
    DrarchySettingsRow,
    DrarchySwitch,
    DrarchyWindow,
)

app = DrarchyApplication(sys.argv)
window = DrarchyWindow(initial_size=(1100, 750), minimum_size=(900, 600))
window.setWindowTitle("Appearance")
central = QWidget()
layout = QVBoxLayout(central)
section = DrarchySection("Display", description="Adjust the preview.")
name = DrarchyInput(placeholder="Display name")
toggle = DrarchySwitch(checked=True)
section.content_layout.addWidget(DrarchySettingsRow("Name", name))
section.content_layout.addWidget(DrarchySettingsRow("Enable animations", toggle, icon="monitor"))
save = DrarchyButton("Apply", variant="primary", icon="check")
save.clicked.connect(lambda: print(name.text(), toggle.isChecked()))
section.content_layout.addWidget(save)
layout.addWidget(section)
layout.addStretch()
window.setCentralWidget(central)
window.show()
sys.exit(app.exec())
```

| Component | Usage |
| --- | --- |
| `DrarchyButton` | Supports `primary`, `secondary`, `outline`, `ghost`, `danger`, and `success`. Accepts an SVG name or `QIcon`. Use `set_variant()` to change appearance. |
| `DrarchyIconButton` | Supply an icon and `accessible_name`. Set `tooltip` for hover text. |
| `DrarchyLabel` | Use `heading`, `section`, `body`, `muted`, `caption`, or `monospace`. Use `set_variant()` to change the role. |
| `DrarchyInput` | Optional `placeholder` and `error`. Use `set_error()` and `has_error()` for validation and Qt's `setEchoMode()` for passwords. |
| `DrarchySwitch`, `DrarchyCheckbox` | Set `checked` on construction or use Qt's `setChecked()` and `toggled` |
| `DrarchySlider`, `DrarchyComboBox` | Use Qt's range, orientation, item, selection, and signal APIs |
| `DrarchyCard` | Add widgets and layouts to `content_layout`. Configure `bordered` and `padding` or call `set_bordered()` and `set_padding()`. |
| `DrarchySection` | A heading, optional description, and vertical `content_layout` |
| `DrarchySettingsRow` | A title, optional description and icon, and any Qt widget passed as `control` |
| `DrarchySidebar`, `DrarchySidebarItem` | Add groups with `add_group()` and entries with `add_item()`. Connect `current_index_changed` to `QStackedWidget.setCurrentIndex`. Use `current_index` and `set_current_index()` for programmatic selection. The constructor accepts header and footer widgets. |

`get_icon("info")` returns a scalable `QIcon` tinted with the current
palette. Supply a `QColor` or Core hex string for a specific tint and use Qt's
`setIconSize()` or `QIcon.pixmap()` to choose a size. An unknown name
returns an empty icon. Drarchy buttons and navigation items automatically refresh
named icons and their default sizes on theme changes.

## Themes and custom widgets

Inject `paths=`, `config=`, or `theme_manager=` into
`DrarchyApplication` to share Core services or isolate an application's
configuration. Use `app.theme` for the displayed Core model and
`app.theme_resolution` for the last configured theme's stage and warnings.
When both a manager and its dependencies are supplied, pass the same instances.

```python
from drarchy_core import Theme
from drarchy_ui import DrarchyApplication

app = DrarchyApplication([])


def show_preview(theme_id: str) -> None:
    preview = app.theme_manager.preview_theme(theme_id)
    app.apply_theme(preview)


def update_view(theme: Theme) -> None:
    print(theme.meta.name, theme.spacing.lg)


app.theme_changed.connect(update_view)
# Resolve the configured theme again when the user ends a preview.
resolution = app.reload_theme()
```

`apply_theme()` and the Core preview operate in memory. `reload_theme()`
re-reads settings from disk and resolves them through Core. Use
`reload_theme(reload_config=False)` to retain settings currently staged in the
injected `ConfigManager`.

Standard Qt widgets inherit the application's palette and font. Custom widgets
that paint their own controls can use `app.qt_theme.color("primary")`,
`app.qt_theme.font()`, and `app.theme.ui` or `app.theme.spacing`. Connect a
bound method to `theme_changed` to refresh paint resources and layout metrics.
For explicitly tinted icons, rebuild the icon in that method. Use
`to_qcolor()` for Core `#RRGGBB` and `#RRGGBBAA` values and
`to_qss_color()` when substituting a Qt color into QSS. Qt 6 interprets theme
dimensions as logical pixels and scales them for the display. Qt system fonts
provide a fallback for unavailable theme font families.

When adding a component, start with the closest Qt widget and preserve its
signals, setters, and keyboard behavior. Put shared style rules in
`styles/base.qss` and use dynamic properties for semantic variants. Derive
interaction colors and metrics through `QtTheme`. Export public components
from `drarchy_ui` and add a Gallery example for interaction and focus checks.

## Verification

```sh
QT_QPA_PLATFORM=offscreen python -m pytest libs/drarchy-ui/tests
python -m pytest libs/drarchy-core/tests
ruff check libs/drarchy-core libs/drarchy-ui
python -m build libs/drarchy-ui
```

The wheel includes the QSS template, SVG icons, icon licenses, and typing marker.
For a wheel smoke test, build Core from its checkout as well, install both
wheels into a virtual environment, then launch the Gallery with that
environment's interpreter. Run with `QT_QPA_PLATFORM=wayland` during a Hyprland
session to review compositor placement, resizing and decorations. Check tab
order and focus visibility, hover and disabled contrast, dropdown popup and
tooltip placement, font rendering, and icon sharpness on fractional or
mixed-scale displays. Offscreen tests cover Qt interaction and resource loading.

## Icons

Drarchy UI bundles a selection of Lucide 0.468.0 SVGs for Linux desktop
applications, including system settings, software stores, file managers, and
common navigation and editing actions. Both the wheel and source distribution
include the SVGs under their original filenames for offline use. Pass the
filename stem to `get_icon()`, for example `get_icon("wifi")`,
`get_icon("volume-2")`, or `get_icon("battery-charging")`.

To add another icon, copy its original SVG from the same release into the
[icon directory](src/drarchy_ui/assets/icons/).
[Lucide 0.468.0 release](https://github.com/lucide-icons/lucide/releases/tag/0.468.0)

Both distributions ship the original license texts in
`src/drarchy_ui/assets/icons/` (`drarchy_ui/assets/icons/` in the wheel).

- `LICENSE-Lucide` contains Lucide's ISC license and its Feather attribution.
  [Lucide 0.468.0 license](https://github.com/lucide-icons/lucide/blob/0.468.0/LICENSE)
- `LICENSE-Feather` contains the MIT license for the Feather-derived icons.
  [Feather license](https://github.com/feathericons/feather/blob/v4.29.2/LICENSE)

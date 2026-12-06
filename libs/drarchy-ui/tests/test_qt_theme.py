"""Test Core integration, Qt resources, and live theme changes."""

from importlib.resources import files

import tomlkit
from drarchy_core import DEFAULT_THEME_ID, ThemeResolutionStage
from PySide6.QtCore import QSize
from PySide6.QtGui import QFontDatabase, QIcon, QPalette

from drarchy_ui import (
    DrarchyApplication,
    DrarchyButton,
    DrarchyCard,
    DrarchySidebar,
    DrarchyWindow,
    get_icon,
    to_qcolor,
    to_qss_color,
)


def test_application_defaults_are_read_only(qapp):
    assert isinstance(qapp, DrarchyApplication)
    assert qapp.theme.meta.id == DEFAULT_THEME_ID
    assert qapp.theme is qapp.theme_resolution.theme
    assert qapp.theme_resolution.stage is ThemeResolutionStage.SELECTED
    assert qapp.font().pixelSize() == qapp.theme.fonts.ui_size
    assert qapp.palette().color(QPalette.ColorRole.Window) == to_qcolor(
        qapp.theme.colors.background
    )
    paths = qapp.theme_manager.paths
    assert not paths.config_dir.exists()
    assert not paths.state_dir.exists()
    assert not paths.user_themes_dir.exists()


def test_window_sizes(qtbot):
    defaults = DrarchyWindow()
    qtbot.addWidget(defaults)
    assert defaults.size() == QSize(1100, 750)
    assert defaults.minimumSize() == QSize(900, 600)
    custom = DrarchyWindow(initial_size=(650, 400), minimum_size=(400, 300))
    qtbot.addWidget(custom)
    assert custom.size() == QSize(650, 400)
    assert custom.minimumSize() == QSize(400, 300)


def test_qss_and_svg_resources(qapp):
    package = files("drarchy_ui")
    assert "DrarchyComboBox" in package.joinpath("styles", "base.qss").read_text(encoding="utf-8")
    assert to_qss_color(to_qcolor(qapp.theme.colors.primary)) in qapp.styleSheet()
    assert get_icon("missing").isNull()
    assert get_icon("../check").isNull()
    icon = get_icon("check", "#12345680", disabled_color="#ABCDEF")
    assert not icon.isNull()
    normal = icon.pixmap(QSize(20, 20), 2)
    disabled = icon.pixmap(QSize(20, 20), 2, QIcon.Mode.Disabled)
    assert normal.size() == QSize(40, 40)
    assert normal.devicePixelRatio() == 2
    assert normal.toImage() != disabled.toImage()
    image = normal.toImage()
    alpha = max(image.pixelColor(x, y).alpha() for x in range(40) for y in range(40))
    assert abs(alpha - 128) <= 1


def test_rgba_conversion():
    color = to_qcolor("#12345678")
    assert color.getRgb() == (18, 52, 86, 120)
    assert to_qss_color(color) == "rgba(18, 52, 86, 120)"


def test_reload_resolves_missing_and_malformed_settings(qapp, theme_paths, qtbot):
    settings = theme_paths.settings_file
    settings.parent.mkdir()
    invalid_themes = (b'[appearance]\ntheme = "missing"\n', b"[appearance\n")
    for data in invalid_themes:
        settings.write_bytes(data)
        with qtbot.waitSignal(qapp.theme_changed) as result:
            resolution = qapp.reload_theme()
        assert result.args == [resolution.theme]
        assert resolution.stage is ThemeResolutionStage.BUNDLED
        assert resolution.warnings
        assert resolution.used_fallback
        assert qapp.theme.meta.id == DEFAULT_THEME_ID
        assert settings.read_bytes() == data


def test_preview_is_local_and_updates_existing_widgets(qapp, theme_paths, qtbot):
    original = qapp.theme
    settings = theme_paths.settings_file
    settings.parent.mkdir()
    settings.write_text(f'[appearance]\ntheme = "{original.meta.id}"\n', encoding="utf-8")
    expected_settings = settings.read_bytes()
    resolution = qapp.reload_theme()
    data = original.to_mapping()
    data["meta"].update(id="preview", name="Preview", variant="light")
    data["colors"].update(background="#F5F6F7", surface="#FFFFFF", primary="#262178")
    data["fonts"].update(ui="Drarchy Test Missing Font", ui_size=16)
    data["ui"].update(sidebar_width=275, icon_size=24)
    data["spacing"]["lg"] = 20
    theme_file = theme_paths.user_themes_dir / "preview" / "theme.toml"
    theme_file.parent.mkdir(parents=True)
    theme_file.write_text(tomlkit.dumps(data), encoding="utf-8")
    expected_theme = theme_file.read_bytes()

    sidebar = DrarchySidebar()
    card = DrarchyCard()
    button = DrarchyButton("Confirm", icon="check")
    for widget in (sidebar, card, button):
        qtbot.addWidget(widget)
    button.show()
    old_icon = button.icon().cacheKey()
    preview = qapp.theme_manager.preview_theme("preview")
    with qtbot.waitSignal(qapp.theme_changed) as result:
        qapp.apply_theme(preview)

    assert result.args == [preview]
    assert qapp.theme is preview
    assert qapp.theme_resolution is resolution
    assert qapp.font().family() == QFontDatabase.systemFont(QFontDatabase.GeneralFont).family()
    assert qapp.font().pixelSize() == 16
    assert qapp.palette().color(QPalette.ColorRole.Window) == to_qcolor("#F5F6F7")
    assert sidebar.width() == 275
    assert card.content_layout.contentsMargins().left() == 20
    assert button.iconSize() == QSize(24, 24)
    assert button.icon().cacheKey() != old_icon
    assert qapp.theme_manager.config.get("appearance.theme") == original.meta.id
    assert settings.read_bytes() == expected_settings
    assert theme_file.read_bytes() == expected_theme
    assert not theme_paths.backups_dir.exists()

    qapp.reload_theme()
    assert qapp.theme == original
    assert sidebar.width() == original.ui.sidebar_width


def test_reload_can_apply_external_settings_changes(qapp, theme_paths):
    settings = theme_paths.settings_file
    settings.parent.mkdir()
    settings.write_text('[appearance.overrides.colors]\nprimary = "#12345680"\n', encoding="utf-8")
    resolution = qapp.reload_theme()
    assert resolution.stage is ThemeResolutionStage.SELECTED
    assert qapp.theme.colors.primary == "#12345680"
    assert qapp.palette().color(QPalette.ColorRole.Highlight).getRgb() == (18, 52, 86, 128)

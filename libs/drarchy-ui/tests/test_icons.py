"""Verify the bundled Lucide SVGs and their rendering through Qt."""

from importlib.resources import files

from drarchy_core import Theme
from PySide6.QtCore import QByteArray, QSize
from PySide6.QtGui import QIcon
from PySide6.QtSvg import QSvgRenderer

from drarchy_ui import DrarchyButton, get_icon, to_qcolor


def test_all_bundled_lucide_icons_render(qapp):
    icons = files("drarchy_ui").joinpath("assets", "icons")
    svgs = sorted(
        (svg for svg in icons.iterdir() if svg.name.endswith(".svg")), key=lambda svg: svg.name
    )
    names = {svg.name.removesuffix(".svg") for svg in svgs}
    assert {
        "app-window",
        "battery-charging",
        "bluetooth",
        "folder-open",
        "keyboard",
        "monitor",
        "package",
        "settings",
        "shield-check",
        "store",
        "terminal",
        "volume-2",
        "wifi",
    } <= names

    size = QSize(24, 24)
    for svg in svgs:
        data = svg.read_bytes()
        assert b"currentColor" in data, svg.name
        assert QSvgRenderer(QByteArray(data)).isValid(), svg.name

        icon = get_icon(svg.name.removesuffix(".svg"))
        assert not icon.isNull(), svg.name
        image = icon.pixmap(size).toImage()
        assert any(
            image.pixelColor(x, y).alpha()
            for y in range(image.height())
            for x in range(image.width())
        ), svg.name


def test_lucide_icon_colors_follow_light_and_dark_themes(qapp, theme_paths, qtbot):
    button = DrarchyButton("Network", icon="wifi")
    qtbot.addWidget(button)
    original = qapp.theme
    size = QSize(24, 24)

    for variant, background, surface, text in (
        ("light", "#FAFAFA", "#FFFFFF", "#142536"),
        ("dark", "#121212", "#202020", "#E0F1FF"),
    ):
        data = original.to_mapping()
        data["meta"]["variant"] = variant
        data["colors"].update(background=background, surface=surface, text=text)
        qapp.apply_theme(Theme.from_mapping(data, original.source_path))
        normal = to_qcolor(text).getRgb()
        disabled = qapp.qt_theme.color("disabled_text").getRgb()

        for icon in (get_icon("wifi"), button.icon()):
            for mode, expected in ((QIcon.Mode.Normal, normal), (QIcon.Mode.Disabled, disabled)):
                pixmap = icon.pixmap(size, 2.0, mode)
                assert pixmap.size() == size * 2
                assert pixmap.devicePixelRatio() == 2.0
                image = pixmap.toImage()
                assert any(
                    image.pixelColor(x, y).getRgb() == expected
                    for y in range(image.height())
                    for x in range(image.width())
                ), (variant, mode)

from pathlib import Path
from shutil import copytree

from drarchy_core import CommandResult, CommandRunner, ConfigManager, PathManager, ThemeManager
from drarchy_ui import DrarchyButton, DrarchyComboBox, DrarchyLabel, DrarchyUnsavedChangesBar
from PySide6.QtCore import Qt

from drarchy_settings.window import SettingsWindow


def test_theme_preview_discard_apply_and_external_color_changes(qapp, qtbot, tmp_path, monkeypatch):
    checkout = Path(__file__).resolve().parents[3]
    root = tmp_path / "config"
    for service in ("hypr", "waybar"):
        copytree(checkout / "config" / service, root / service)
    paths = PathManager(
        config_dir=root / "drarchy",
        data_dir=tmp_path / "data",
        state_dir=tmp_path / "state",
        cache_dir=tmp_path / "cache",
        system_data_dir=tmp_path / "system",
        development_root=checkout,
    )
    manager = ThemeManager(paths, ConfigManager(paths))
    css = root / "waybar/styles/colors.css"
    custom = css.read_text().replace("#61D6FF", "#123456")
    css.write_text(custom)
    commands = []

    def run(_runner, args, *, timeout):
        commands.append(args[0])
        return CommandResult(tuple(args), 0, "", "", 0)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(qapp, "_theme_manager", manager)
            patch.setattr(CommandRunner, "run", run)
            qapp.reload_theme()
            window = SettingsWindow(qapp)
            qtbot.addWidget(window)
            window.show()
            window.sidebar.set_current_index(0)
            choice = window.findChild(DrarchyComboBox, "appearance.theme")
            footer = window.findChild(DrarchyUnsavedChangesBar)
            details = window.findChild(DrarchyLabel, "appearance.color_deviations")
            buttons = {button.text(): button for button in footer.findChildren(DrarchyButton)}
            assert details.isVisible()
            assert "primary  #123456  (theme value #61D6FF)" in details.text()
            assert not footer.isVisible()

            choice.setCurrentIndex(choice.findData("drarchy-light"))
            assert footer.isVisible()
            assert footer.geometry().bottom() == window.centralWidget().rect().bottom()
            assert qapp.theme.meta.id == "drarchy-light"
            assert qapp.theme_resolution.theme.meta.id == "drarchy-midnight"
            assert "#123456" in details.text()
            window.sidebar.set_current_index(1)
            assert footer.isVisible()
            qtbot.mouseClick(buttons["Discard"], Qt.MouseButton.LeftButton)
            assert choice.currentData() == qapp.theme.meta.id == "drarchy-midnight"
            assert not footer.isVisible()
            assert css.read_text() == custom
            assert not paths.settings_file.exists()
            assert not paths.backups_dir.exists()
            assert not commands

            window.sidebar.set_current_index(0)
            choice.setCurrentIndex(choice.findData("drarchy-light"))
            qtbot.mouseClick(buttons["Apply"], Qt.MouseButton.LeftButton)
            assert not footer.isVisible()
            assert not details.isVisible()
            assert qapp.theme_resolution.theme.meta.id == "drarchy-light"
            assert ConfigManager(paths).get("appearance.theme") == "drarchy-light"
            assert commands == ["hyprctl", "pkill"]

            generated = css.read_text()
            replacement = css.with_suffix(".tmp")
            replacement.write_text(generated + "@define-color custom #654321;\n")
            replacement.replace(css)
            qtbot.waitUntil(lambda: "#654321" in details.text(), timeout=3000)
            assert details.isVisible()
            assert not footer.isVisible()
            assert "#654321" in css.read_text()

            css.unlink()
            qtbot.waitUntil(
                lambda: "Waybar (colors.css) · File missing" in details.text(), timeout=3000
            )
            assert not css.exists()
            css.write_text(generated)
            qtbot.waitUntil(lambda: not details.isVisible(), timeout=3000)
            assert commands == ["hyprctl", "pkill"]
            window.close()
    finally:
        qapp.reload_theme()

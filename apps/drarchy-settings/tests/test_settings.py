from drarchy_core.models.settings import Settings
from drarchy_ui import (
    DrarchyCheckbox,
    DrarchyComboBox,
    DrarchyLabel,
    DrarchySlider,
    DrarchySwitch,
)
from PySide6.QtCore import QPoint, Qt

from drarchy_settings.widgets.module_order import ModuleDragHandle, ModuleDropIndicator
from drarchy_settings.widgets.waybar import WaybarPreview


def test_controls_start_with_core_defaults_and_remain_local(window, qapp, qtbot):
    assert window.state.settings == Settings()
    theme_choice = window.findChild(DrarchyComboBox, "appearance.theme")
    theme_choice.setCurrentIndex(theme_choice.findData("drarchy-light"))
    assert qapp.theme.meta.variant == "light"
    accent = window.findChild(DrarchyComboBox, "appearance.accent")
    accent.setCurrentIndex(accent.findData("secondary"))
    assert qapp.theme.colors.primary == qapp.theme.colors.secondary
    assert qapp.theme_resolution.theme.meta.id == Settings().appearance.theme

    window.sidebar.set_current_index(1)
    animations = window.findChild(DrarchySwitch, "desktop.animations")
    qtbot.mouseClick(animations, Qt.MouseButton.LeftButton)
    layout = window.findChild(DrarchyComboBox, "desktop.layout")
    layout.setCurrentIndex(layout.findData("scrolling"))
    window.sidebar.set_current_index(4)
    slider = window.findChild(DrarchySlider, "input.mouse.sensitivity")
    qtbot.keyClick(slider, Qt.Key.Key_Right)

    settings = window.state.settings
    assert settings.appearance.theme == "drarchy-light"
    assert settings.desktop.layout == "scrolling"
    assert settings.desktop.animations != Settings().desktop.animations
    assert settings.input.mouse.sensitivity == 0.01
    window.sidebar.set_current_index(1)
    assert not animations.isChecked()
    assert layout.currentData() == "scrolling"

    paths = qapp.theme_manager.paths
    assert not any(
        path.exists()
        for path in (paths.config_dir, paths.data_dir, paths.state_dir, paths.cache_dir)
    )


def test_unavailable_fields_show_pending_state(window):
    expected = {
        "Appearance": {"Wallpaper"},
        "Desktop": {"Workspace count", "Wrap workspace navigation"},
        "Displays": {
            "Selected display",
            "Resolution",
            "Refresh rate",
            "Scale",
            "Orientation",
            "Primary display",
        },
        "Keyboard": {"Repeat rate", "Repeat delay"},
        "Mouse & Touchpad": {
            "Scroll direction",
            "Mouse acceleration",
            "Enable touchpad",
            "Tap to click",
        },
        "Network": {
            "Wi-Fi",
            "Ethernet",
            "Wi-Fi networks",
            "Wi-Fi network",
            "IPv4 address",
            "Wired link",
        },
        "Bluetooth": {"Bluetooth", "Device list", "Scan for devices"},
        "Sound": {
            "Output device",
            "Output volume",
            "Mute output",
            "Input device",
            "Microphone volume",
            "Mute microphone",
        },
        "Power": {"Power mode"},
        "Updates": {"Manual update check"},
    }
    for page in window.pages:
        pending = {
            entry.title
            for entry in page.entries
            if isinstance(entry.row.control, DrarchyLabel)
            and entry.row.control.text() == "Coming soon"
        }
        assert pending == expected.get(page.title, set())

    displays = next(page for page in window.pages if page.title == "Displays")
    overview = next(
        card
        for card in displays.findChildren(DrarchyLabel)
        if card.parentWidget().accessibleName() == "Display arrangement"
    )
    assert overview.text() == "Coming soon"


def test_waybar_checkbox_and_position_update_preview(window, qtbot):
    window.sidebar.set_current_index(10)
    page = window.stack.currentWidget()
    preview = page.findChild(WaybarPreview)
    assert "Left modules · Launcher, Workspaces, Active window" in preview.accessibleDescription()
    assert "Center modules · Clock" in preview.accessibleDescription()
    launcher = page.findChild(DrarchyCheckbox, "status_bar.modules.custom/launcher")
    qtbot.mouseClick(launcher, Qt.MouseButton.LeftButton)
    position = page.findChild(DrarchyComboBox, "status_bar.position")
    position.setCurrentIndex(position.findData("Bottom"))
    assert preview.accessibleDescription().startswith("Bottom position.")
    assert "Launcher" not in preview.accessibleDescription()


def test_waybar_modules_move_and_reorder_within_any_section(window, qtbot):
    window.sidebar.set_current_index(10)
    page = window.stack.currentWidget()
    preview = page.findChild(WaybarPreview)
    placement = page.findChild(DrarchyComboBox, "status_bar.placement.clock")
    handle = page.findChild(ModuleDragHandle, "status_bar.reorder.clock")
    entry = next(entry for entry in page.entries if entry.title == "Clock")
    qtbot.keyClick(handle, Qt.Key.Key_Up)
    assert window.state.value("status_bar.layout.Center") == ["clock"]

    qtbot.keyClick(placement, Qt.Key.Key_Home)
    assert entry.group == "Left modules"
    assert "Center modules · None enabled" in preview.accessibleDescription()
    assert (
        "Left modules · Launcher, Workspaces, Active window, Clock"
        in preview.accessibleDescription()
    )

    # The disabled Lock screen module also has an editable place in the order.
    for _ in range(3):
        qtbot.keyClick(handle, Qt.Key.Key_Up)
    assert (
        "Left modules · Launcher, Clock, Workspaces, Active window"
        in preview.accessibleDescription()
    )
    qtbot.keyClick(handle, Qt.Key.Key_Down)
    assert (
        "Left modules · Launcher, Workspaces, Clock, Active window"
        in preview.accessibleDescription()
    )
    assert entry.row.parentWidget().layout().itemAt(2).widget() is entry.row

    qtbot.keyClick(placement, Qt.Key.Key_End)
    assert entry.group == "Right modules"
    assert window.state.value("status_bar.layout.Right")[-1] == "clock"
    assert preview.accessibleDescription().endswith("Power menu, Clock")

    qtbot.keyClick(placement, Qt.Key.Key_Up)
    assert entry.group == "Center modules"
    assert window.state.value("status_bar.layout.Center") == ["clock"]
    assert "Center modules · Clock" in preview.accessibleDescription()

    checkbox = page.findChild(DrarchyCheckbox, "status_bar.modules.clock")
    qtbot.mouseClick(checkbox, Qt.MouseButton.LeftButton)
    assert "Center modules · None enabled" in preview.accessibleDescription()
    assert window.state.value("status_bar.layout.Center") == ["clock"]


def test_waybar_drag_handle_inserts_rows_and_updates_placement(window, qtbot):
    window.sidebar.set_current_index(10)
    page = window.stack.currentWidget()
    handle = page.findChild(ModuleDragHandle, "status_bar.reorder.hyprland/window")
    indicator = page.findChild(ModuleDropIndicator)
    preview = page.findChild(WaybarPreview)
    placement = page.findChild(DrarchyComboBox, "status_bar.placement.hyprland/window")
    entries = {entry.title: entry for entry in page.entries}
    row = entries["Active window"].row
    launcher = entries["Launcher"].row
    clock = entries["Clock"].row
    qtbot.waitUntil(lambda: row.y() > launcher.y())
    assert handle.parentWidget() is row
    assert handle.geometry().right() < row.title_label.geometry().left()

    def drag_above(target):
        point = target.mapToGlobal(QPoint(2, 1))
        qtbot.mousePress(handle, Qt.MouseButton.LeftButton)
        qtbot.mouseMove(handle, handle.mapFromGlobal(point))
        assert indicator.isVisible()
        qtbot.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=handle.mapFromGlobal(point))
        assert not indicator.isVisible()

    drag_above(launcher)
    assert window.state.value("status_bar.layout.Left")[0] == "hyprland/window"
    assert "Left modules · Active window, Launcher, Workspaces" in preview.accessibleDescription()

    page.ensureWidgetVisible(clock, 0, 20)
    qtbot.waitUntil(lambda: page.viewport().rect().contains(clock.mapTo(page.viewport(), QPoint())))
    drag_above(clock)
    assert entries["Active window"].group == "Center modules"
    assert placement.currentText() == "Center"
    assert window.state.value("status_bar.layout.Center") == ["hyprland/window", "clock"]
    assert "Center modules · Active window, Clock" in preview.accessibleDescription()


def test_waybar_drag_scrolls_at_edge_and_can_be_cancelled(window, qtbot):
    window.resize(720, 400)
    window.sidebar.set_current_index(10)
    page = window.stack.currentWidget()
    handle = page.findChild(ModuleDragHandle, "status_bar.reorder.custom/launcher")
    indicator = page.findChild(ModuleDropIndicator)
    viewport = page.viewport()
    scrollbar = page.verticalScrollBar()
    order = window.state.value("status_bar.layout.Left").copy()
    page.ensureWidgetVisible(handle, 0, 20)
    qtbot.waitUntil(
        lambda: viewport.rect().contains(handle.mapTo(viewport, handle.rect().center()))
    )

    start = scrollbar.value()
    edge = viewport.mapToGlobal(QPoint(viewport.width() // 2, viewport.height() - 3))
    qtbot.mousePress(handle, Qt.MouseButton.LeftButton)
    qtbot.mouseMove(handle, handle.mapFromGlobal(edge))
    qtbot.waitUntil(lambda: scrollbar.value() > start)
    qtbot.keyClick(handle, Qt.Key.Key_Escape)
    qtbot.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=handle.mapFromGlobal(edge))
    assert not indicator.isVisible()
    assert window.state.value("status_bar.layout.Left") == order


def test_search_can_open_unavailable_settings(window, qtbot):
    window.search.setText("IPv4 address")
    qtbot.keyClick(window.search, Qt.Key.Key_Return)
    assert window.stack.currentWidget().title == "Network"
    assert window.search.text() == ""

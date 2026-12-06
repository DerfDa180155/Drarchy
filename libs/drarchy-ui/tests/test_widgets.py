"""Exercise the controls through their normal Qt input and signal paths."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLineEdit

from drarchy_ui import (
    DrarchyButton,
    DrarchyCheckbox,
    DrarchyComboBox,
    DrarchyIconButton,
    DrarchyInput,
    DrarchyLabel,
    DrarchySettingsRow,
    DrarchySidebar,
    DrarchySlider,
    DrarchySwitch,
)


@pytest.mark.parametrize(
    "variant", ["primary", "secondary", "outline", "ghost", "danger", "success"]
)
def test_button_variants(qtbot, variant):
    button = DrarchyButton("Action", variant=variant, icon="check")
    qtbot.addWidget(button)
    assert button.variant == variant
    assert button.property("drarchyVariant") == variant
    assert not button.icon().isNull()
    button.set_variant("secondary")
    assert button.variant == "secondary"
    with pytest.raises(ValueError, match="Unknown button variant"):
        button.set_variant("unknown")


def test_buttons_emit_qt_clicks(qtbot):
    button = DrarchyButton("Apply")
    tools = DrarchyIconButton("info", accessible_name="About", tooltip="About this app")
    assert tools.accessibleName() == "About"
    assert tools.toolTip() == "About this app"
    for control in (button, tools):
        qtbot.addWidget(control)
        control.show()
        with qtbot.waitSignal(control.clicked):
            qtbot.mouseClick(control, Qt.MouseButton.LeftButton)
        control.setEnabled(False)
        with qtbot.assertNotEmitted(control.clicked):
            qtbot.mouseClick(control, Qt.MouseButton.LeftButton)


def test_switch_keeps_qt_button_semantics(qtbot):
    switch = DrarchySwitch(checked=True)
    qtbot.addWidget(switch)
    switch.show()
    assert switch.isChecked()
    assert switch.focusPolicy() == Qt.FocusPolicy.StrongFocus
    with qtbot.waitSignal(switch.toggled) as result:
        qtbot.keyClick(switch, Qt.Key.Key_Space)
    assert result.args == [False]
    assert not switch.isChecked()
    with qtbot.waitSignal(switch.toggled):
        qtbot.mouseClick(switch, Qt.MouseButton.LeftButton)
    assert switch.isChecked()
    switch.setEnabled(False)
    with qtbot.assertNotEmitted(switch.toggled):
        qtbot.keyClick(switch, Qt.Key.Key_Space)
    assert switch.isChecked()


def test_input_keeps_qt_editing_signals_and_password_mode(qtbot):
    field = DrarchyInput(placeholder="Enter a password")
    qtbot.addWidget(field)
    assert field.placeholderText() == "Enter a password"
    field.setEchoMode(QLineEdit.EchoMode.Password)
    with qtbot.waitSignal(field.textChanged) as result:
        qtbot.keyClicks(field, "x")
    assert result.args == ["x"]
    assert field.text() == "x"
    assert field.displayText() != field.text()
    field.set_error(True)
    assert field.has_error()
    field.set_error(False)
    assert not field.has_error()


@pytest.mark.parametrize(
    "orientation,key",
    [
        (Qt.Orientation.Horizontal, Qt.Key.Key_Right),
        (Qt.Orientation.Vertical, Qt.Key.Key_Up),
    ],
)
def test_slider_keeps_qt_range_and_keyboard_controls(qtbot, orientation, key):
    slider = DrarchySlider(orientation)
    qtbot.addWidget(slider)
    slider.setRange(0, 100)
    slider.setValue(50)
    with qtbot.waitSignal(slider.valueChanged) as result:
        qtbot.keyClick(slider, key)
    assert result.args == [51]
    slider.setValue(125)
    assert slider.value() == 100


@pytest.mark.parametrize("orientation", [Qt.Orientation.Horizontal, Qt.Orientation.Vertical])
def test_slider_fill_tracks_the_minimum_side(qtbot, qapp, orientation):
    slider = DrarchySlider(orientation)
    qtbot.addWidget(slider)
    horizontal = orientation == Qt.Orientation.Horizontal
    slider.resize(160, 30) if horizontal else slider.resize(30, 160)
    slider.setRange(0, 100)
    slider.setValue(50)
    slider.show()
    inactive = qapp.qt_theme.color("border_inactive")
    active = qapp.qt_theme.color("primary")
    for inverted in (False, True):
        slider.setInvertedAppearance(inverted)
        pixmap = slider.grab()
        image = pixmap.toImage()
        if horizontal:
            samples = [
                image.pixelColor(image.width() * i // 4, image.height() // 2) for i in (1, 3)
            ]
        else:
            samples = [
                image.pixelColor(image.width() // 2, image.height() * i // 4) for i in (1, 3)
            ]
        assert samples == ([active, inactive] if horizontal != inverted else [inactive, active])


def test_checkbox_and_combo_box_use_standard_qt_apis(qtbot):
    check = DrarchyCheckbox("Display", checked=True)
    combo = DrarchyComboBox()
    qtbot.addWidget(check)
    qtbot.addWidget(combo)
    check.setTristate(True)
    check.setCheckState(Qt.CheckState.PartiallyChecked)
    assert check.checkState() == Qt.CheckState.PartiallyChecked
    combo.addItems(["Automatic", "Manual"])
    with qtbot.waitSignal(combo.currentIndexChanged) as result:
        combo.setCurrentIndex(1)
    assert result.args == [1]
    assert combo.currentText() == "Manual"


def test_sidebar_selects_exactly_one_item(qtbot):
    sidebar = DrarchySidebar()
    qtbot.addWidget(sidebar)
    assert sidebar.current_index == -1
    sidebar.add_group("Views")
    with qtbot.waitSignal(sidebar.current_index_changed) as first_signal:
        first = sidebar.add_item("Appearance", icon="palette")
    assert first_signal.args == [0]
    second = sidebar.add_item("Display")
    disabled = sidebar.add_item("Unavailable", enabled=False)
    sidebar.show()
    with qtbot.waitSignal(sidebar.current_index_changed) as result:
        qtbot.mouseClick(second, Qt.MouseButton.LeftButton)
    assert result.args == [1]
    assert second.isChecked() and not first.isChecked()
    with qtbot.assertNotEmitted(sidebar.current_index_changed):
        qtbot.mouseClick(second, Qt.MouseButton.LeftButton)
        qtbot.mouseClick(disabled, Qt.MouseButton.LeftButton)
    assert sidebar.current_index == 1
    sidebar.set_current_index(0)
    assert first.isChecked() and not second.isChecked()
    with pytest.raises(IndexError):
        sidebar.set_current_index(99)


def test_settings_row_accepts_native_qt_control(qtbot):
    control = QLineEdit()
    row = DrarchySettingsRow(
        "Folder", control, description="Choose a project folder.", icon="folder"
    )
    qtbot.addWidget(row)
    assert row.control is control
    assert row.title_label.buddy() is control
    assert control.accessibleName() == "Folder"
    assert control.accessibleDescription() == "Choose a project folder."
    label = DrarchyLabel("More details", variant="caption")
    qtbot.addWidget(label)
    assert label.variant == "caption"

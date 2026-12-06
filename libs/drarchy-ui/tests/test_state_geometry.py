"""Verify that control states preserve layout and content geometry."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractButton,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSlider,
    QStyle,
    QStyleOptionButton,
    QStyleOptionComboBox,
    QStyleOptionFrame,
    QStyleOptionSlider,
    QStyleOptionToolButton,
    QToolButton,
    QWidget,
)

from drarchy_ui import (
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
)


def _content_rects(widget):
    """Measure the internal rectangles used by Qt to place text, icons, and controls."""
    style = widget.style()
    element = QStyle.SubElement
    complex_control = QStyle.ComplexControl
    subcontrol = QStyle.SubControl
    if isinstance(widget, (QPushButton, QCheckBox, QLineEdit)):
        if isinstance(widget, QLineEdit):
            option = QStyleOptionFrame()
            elements = (element.SE_LineEditContents,)
        elif isinstance(widget, QCheckBox):
            option = QStyleOptionButton()
            elements = (element.SE_CheckBoxContents, element.SE_CheckBoxIndicator)
        else:
            option = QStyleOptionButton()
            elements = (element.SE_PushButtonContents,)
        widget.initStyleOption(option)
        return tuple(style.subElementRect(item, option, widget) for item in elements)
    if isinstance(widget, (QComboBox, QToolButton, QSlider)):
        if isinstance(widget, QComboBox):
            option = QStyleOptionComboBox()
            control = complex_control.CC_ComboBox
            items = (subcontrol.SC_ComboBoxEditField, subcontrol.SC_ComboBoxArrow)
        elif isinstance(widget, QToolButton):
            option = QStyleOptionToolButton()
            control = complex_control.CC_ToolButton
            items = (subcontrol.SC_ToolButton,)
        else:
            option = QStyleOptionSlider()
            control = complex_control.CC_Slider
            items = (subcontrol.SC_SliderGroove,)
        widget.initStyleOption(option)
        return tuple(style.subControlRect(control, option, item, widget) for item in items)
    return ()


def _geometry(*widgets):
    return [
        (w.geometry(), w.sizeHint(), w.minimumSizeHint(), w.contentsRect(), _content_rects(w))
        for w in widgets
    ]


BUTTONS = [
    pytest.param(
        lambda variant=variant: DrarchyButton("Action", variant=variant, icon="check"), id=variant
    )
    for variant in ("primary", "secondary", "outline", "ghost", "danger", "success")
]


@pytest.mark.parametrize(
    "make_control",
    [
        *BUTTONS,
        pytest.param(lambda: DrarchyIconButton("info", accessible_name="About"), id="icon-button"),
        pytest.param(lambda: DrarchyInput("Profile"), id="input"),
        pytest.param(lambda: DrarchyInput("Profile", error=True), id="error-input"),
        pytest.param(lambda: DrarchyCheckbox("Enabled"), id="checkbox"),
        pytest.param(DrarchySwitch, id="switch"),
        pytest.param(DrarchySlider, id="horizontal-slider"),
        pytest.param(lambda: DrarchySlider(Qt.Orientation.Vertical), id="vertical-slider"),
        pytest.param(DrarchyComboBox, id="combobox"),
        pytest.param(lambda: QLineEdit("Native input"), id="qt-input"),
        pytest.param(lambda: QPushButton("Native button"), id="qt-button"),
        pytest.param(QToolButton, id="qt-toolbutton"),
        pytest.param(lambda: QCheckBox("Native checkbox"), id="qt-checkbox"),
        pytest.param(QComboBox, id="qt-combobox"),
        pytest.param(lambda: QSlider(Qt.Orientation.Horizontal), id="qt-slider"),
    ],
)
def test_geometry_is_stable_across_control_states(qtbot, qapp, make_control):
    window = DrarchyWindow(initial_size=(520, 300), minimum_size=(0, 0))
    qtbot.addWidget(window)
    central = QWidget()
    layout = QHBoxLayout(central)
    card = DrarchyCard()
    section = DrarchySection("Display")
    control = make_control()
    neighbor = QPushButton("Neighbor")
    if isinstance(control, QComboBox):
        control.addItems(["Automatic", "Manual"])
    if isinstance(control, QSlider):
        control.setRange(0, 100)
        control.setValue(50)
    row = DrarchySettingsRow("Option", control, icon="settings", description="Supporting text")
    section.content_layout.addWidget(row)
    section.content_layout.addWidget(neighbor)
    card.content_layout.addWidget(section)
    layout.addWidget(card)
    window.setCentralWidget(central)
    window.show()
    window.activateWindow()
    neighbor.setFocus()
    qtbot.waitUntil(neighbor.hasFocus)
    qtbot.mouseMove(neighbor, neighbor.rect().center())
    qapp.processEvents()

    watched = (card, section, row, row.title_label, control, neighbor)
    original = _geometry(*watched)

    def assert_geometry(state):
        qapp.processEvents()
        window.grab()
        assert _geometry(*watched) == original, state

    qtbot.mouseMove(control, control.rect().center())
    qtbot.waitUntil(control.underMouse, timeout=1000)
    assert_geometry("hover")
    control.setFocus()
    qtbot.waitUntil(control.hasFocus)
    assert_geometry("focus")

    qtbot.mousePress(control, Qt.MouseButton.LeftButton, pos=control.rect().center())
    if isinstance(control, QAbstractButton):
        assert control.isDown()
    assert_geometry("pressed")
    qtbot.mouseRelease(control, Qt.MouseButton.LeftButton, pos=control.rect().center())
    if isinstance(control, QComboBox):
        control.hidePopup()
        control.setCurrentIndex(1)
    assert_geometry("released and selected")

    if isinstance(control, DrarchyInput):
        control.set_error(not control.has_error())
        assert_geometry("error toggled")
    if isinstance(control, QCheckBox):
        control.setTristate(True)
        control.setCheckState(Qt.CheckState.PartiallyChecked)
        assert_geometry("partially checked")
    if isinstance(control, QAbstractButton) and control.isCheckable():
        control.setChecked(not control.isChecked())
        assert_geometry("checked toggled")
    if isinstance(control, QPushButton):
        control.setDefault(True)
        assert_geometry("default action")
        control.setDefault(False)
    control.setEnabled(False)
    assert_geometry("disabled")


def test_sidebar_selection_preserves_layout(qtbot, qapp):
    window = QWidget()
    qtbot.addWidget(window)
    layout = QHBoxLayout(window)
    sidebar = DrarchySidebar(header=DrarchyLabel("Settings", variant="heading"))
    sidebar.add_group("Views")
    first = sidebar.add_item("Appearance", icon="palette")
    second = sidebar.add_item("Display", icon="monitor")
    content = DrarchyLabel("Content")
    layout.addWidget(sidebar)
    layout.addWidget(content)
    window.show()
    window.activateWindow()
    first.setFocus()
    qtbot.waitUntil(first.hasFocus)
    watched = (sidebar, first, second, content)
    original = _geometry(*watched)

    qtbot.mouseClick(second, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert sidebar.current_index == 1
    assert _geometry(*watched) == original

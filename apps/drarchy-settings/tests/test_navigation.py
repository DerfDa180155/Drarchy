import pytest
from drarchy_ui import DrarchyComboBox, DrarchySidebarItem
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea

TITLES = [
    "Appearance",
    "Desktop",
    "Displays",
    "Keyboard",
    "Mouse & Touchpad",
    "Network",
    "Bluetooth",
    "Sound",
    "Power",
    "Default Applications",
    "Status Bar",
    "Updates",
    "System Information",
]


@pytest.mark.parametrize("theme_id", ["drarchy-midnight", "drarchy-light"])
@pytest.mark.parametrize("size", [(1100, 750), (850, 580), (720, 400)])
def test_all_pages_fit_and_are_reachable(window, qtbot, theme_id, size):
    combo = window.findChild(DrarchyComboBox, "appearance.theme")
    index = combo.findData(theme_id)
    assert index >= 0
    combo.setCurrentIndex(index)
    assert window.app.theme.meta.id == theme_id
    window.resize(*size)

    items = window.sidebar.findChildren(DrarchySidebarItem)
    area = window.findChild(QScrollArea, "category-scroll")
    assert [item.accessibleName() for item in items] == TITLES
    for index, item in enumerate(items):
        area.ensureWidgetVisible(item, 0, 0)
        qtbot.mouseClick(item, Qt.MouseButton.LeftButton)
        page = window.stack.currentWidget()
        assert page.title == TITLES[index]
        assert item.isChecked()
        qtbot.waitUntil(lambda page=page: page.widget().width() <= page.viewport().width())
        assert page.horizontalScrollBar().maximum() == 0
    assert (window.width(), window.height()) == size


def test_search_opens_a_matching_setting_and_recovers_from_no_results(window, qtbot):
    window.resize(720, 400)
    window.search.setFocus()
    window.search.setText("unmatched query")
    assert window.stack.currentWidget().verticalScrollBar().value() == 0
    assert window.stack.currentWidget() not in window.pages
    qtbot.keyClick(window.search, Qt.Key.Key_Escape)
    assert window.stack.currentWidget().title == "Appearance"

    window.search.setText("suspend timeout")
    qtbot.keyClick(window.search, Qt.Key.Key_Return)
    page = window.stack.currentWidget()
    assert page.title == "Power"
    assert window.search.text() == ""
    qtbot.waitUntil(lambda: page.verticalScrollBar().value() > 0)
    assert window.findChild(DrarchyComboBox, "power.suspend_timeout").hasFocus()

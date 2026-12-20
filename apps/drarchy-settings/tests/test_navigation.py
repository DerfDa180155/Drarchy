import pytest
from drarchy_ui import DrarchyButton, DrarchyComboBox, DrarchySidebarItem, get_icon
from PySide6.QtCore import QSize, Qt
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


def test_categories_and_settings_use_available_icons(window):
    category_icons = {page.icon for page in window.pages}
    assert len(category_icons) == len(window.pages)
    for page in window.pages:
        assert not get_icon(page.icon).isNull(), page.title
        for entry in page.entries:
            assert not get_icon(entry.icon).isNull(), (page.title, entry.title)


def test_search_opens_a_matching_setting_and_recovers_from_no_results(window, qtbot):
    window.resize(720, 400)
    window.search.setFocus()
    window.search.setText("unmatched query")
    assert window.stack.currentWidget().verticalScrollBar().value() == 0
    assert window.stack.currentWidget() not in window.pages
    qtbot.keyClick(window.search, Qt.Key.Key_Escape)
    assert window.stack.currentWidget().title == "Appearance"

    window.search.setText("suspend timeout")
    button = window.stack.currentWidget().findChild(DrarchyButton)
    assert button.text() == "Suspend timeout"
    size = QSize(24, 24)
    expected_icon = get_icon("moon", window.app.theme.colors.primary)
    assert button.icon().pixmap(size).toImage() == expected_icon.pixmap(size).toImage()

    qtbot.keyClick(window.search, Qt.Key.Key_Return)
    page = window.stack.currentWidget()
    assert page.title == "Power"
    assert window.search.text() == ""
    qtbot.waitUntil(lambda: page.verticalScrollBar().value() > 0)
    assert window.findChild(DrarchyComboBox, "power.suspend_timeout").hasFocus()

"""Verify navigation and theme preview in the Component Gallery."""

import runpy
from pathlib import Path

from PySide6.QtWidgets import QStackedWidget

from drarchy_ui import DrarchyComboBox, DrarchySidebar


def test_gallery_preview(qtbot, qapp, theme_paths):
    example = Path(__file__).resolve().parents[1] / "examples" / "component_gallery.py"
    build_gallery = runpy.run_path(str(example))["build_gallery"]
    window = build_gallery(qapp)
    qtbot.addWidget(window)
    window.show()
    sidebar = window.findChild(DrarchySidebar)
    stack = window.findChild(QStackedWidget)
    assert stack.count() == 6
    sidebar.set_current_index(5)
    assert stack.currentIndex() == 5
    combo = stack.currentWidget().findChild(DrarchyComboBox)
    configured = qapp.theme
    with qtbot.waitSignal(qapp.theme_changed):
        combo.setCurrentIndex(combo.findText("Accent swap"))
    assert qapp.theme.colors.primary == configured.colors.secondary
    assert not theme_paths.settings_file.exists()
    combo.setCurrentIndex(0)
    assert qapp.theme == configured

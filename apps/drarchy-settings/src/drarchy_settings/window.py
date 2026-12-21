"""Navigation and local state for the settings window."""

from drarchy_core import Theme
from drarchy_ui import (
    DrarchyApplication,
    DrarchyInput,
    DrarchyLabel,
    DrarchySidebar,
    DrarchyUnsavedChangesBar,
    DrarchyWindow,
    get_icon,
    to_qcolor,
    to_qss_color,
)
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .pages import PAGE_GROUPS
from .pages.appearance import AppearancePage
from .pages.base import SettingsPage
from .state import SettingsState
from .widgets.search import SearchResult, SearchResults


class SettingsWindow(DrarchyWindow):
    def __init__(self, app: DrarchyApplication) -> None:
        theme = app.theme
        super().__init__(
            initial_size=(1100, 750),
            minimum_size=(theme.ui.sidebar_width * 3, theme.ui.button_height * 10),
        )
        self.app = app
        self.state = SettingsState()
        self.setWindowTitle("Drarchy Settings")
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setCentralWidget(central)
        columns = QHBoxLayout()
        columns.setSpacing(0)
        layout.addLayout(columns, 1)
        self._unsaved_changes = DrarchyUnsavedChangesBar()
        self._unsaved_changes.hide()
        layout.addWidget(self._unsaved_changes)

        self._rail = QWidget()
        self._rail.setAutoFillBackground(True)
        rail_layout = QVBoxLayout(self._rail)
        rail_layout.setContentsMargins(0, 0, 0, 0)
        rail_layout.setSpacing(0)
        rail_layout.addWidget(self._make_header())

        self._navigation_scroll = QScrollArea()
        self._navigation_scroll.setObjectName("category-scroll")
        self._navigation_scroll.setWidgetResizable(True)
        self._navigation_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._navigation_scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._navigation_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sidebar = DrarchySidebar()
        self.sidebar.setAccessibleName("Settings categories")
        self._navigation_scroll.setWidget(self.sidebar)
        rail_layout.addWidget(self._navigation_scroll, 1)

        columns.addWidget(self._rail)
        self._divider = QFrame()
        self._divider.setAutoFillBackground(True)
        columns.addWidget(self._divider)
        self.stack = QStackedWidget()
        columns.addWidget(self.stack, 1)

        self.pages: list[SettingsPage] = []
        self._items = []
        for group, page_classes in PAGE_GROUPS:
            self.sidebar.add_group(group)
            for page_class in page_classes:
                page = page_class(app, self.state)
                if isinstance(page, AppearancePage):
                    page.theme_pending_changed.connect(self._unsaved_changes.setVisible)
                    self._unsaved_changes.apply_requested.connect(page.apply_pending_theme)
                    self._unsaved_changes.discard_requested.connect(page.discard_pending_theme)
                self.pages.append(page)
                index = self.stack.addWidget(page)
                item = self.sidebar.add_item(page.title.replace("&", "&&"), icon=page.icon)
                item.setAccessibleName(page.title)
                item.clicked.connect(lambda checked=False, index=index: self._show_page(index))
                self._items.append(item)
        self._search_results = SearchResults(app, self.pages)
        self.stack.addWidget(self._search_results)
        self.sidebar.current_index_changed.connect(self._show_page)
        self._search_results.activated.connect(self._open_result)
        self.search.textChanged.connect(self._search)
        self.search.returnPressed.connect(self._search_results.open_first)
        QShortcut(QKeySequence.StandardKey.Find, self, activated=self._focus_search)
        clear = QShortcut(QKeySequence("Escape"), self.search, activated=self.search.clear)
        clear.setContext(Qt.ShortcutContext.WidgetShortcut)
        app.theme_changed.connect(self._update_theme)
        self._update_theme(theme)

    def _make_header(self) -> QWidget:
        header = QWidget()
        self._header_layout = QVBoxLayout(header)
        brand = QHBoxLayout()
        self._brand_layout = brand
        self._brand_icon = QLabel()
        brand.addWidget(self._brand_icon)
        title = DrarchyLabel("Drarchy Settings", variant="section")
        title.setWordWrap(True)
        brand.addWidget(title, 1)
        self._header_layout.addLayout(brand)
        self.search = DrarchyInput(placeholder="Search settings")
        self.search.setAccessibleName("Search settings")
        self.search.setClearButtonEnabled(True)
        self.search.setStyleSheet("DrarchyInput QToolButton { min-height: 0; padding: 0; }")
        self._search_icon = self.search.addAction(QIcon(), QLineEdit.ActionPosition.LeadingPosition)
        self._header_layout.addWidget(self.search)
        return header

    def _update_theme(self, theme: Theme) -> None:
        spacing = theme.spacing
        margin = spacing.lg
        self._rail.setFixedWidth(theme.ui.sidebar_width)
        self.sidebar.setMinimumWidth(0)
        self.sidebar.setMaximumWidth(theme.ui.sidebar_width)
        self.sidebar.setStyleSheet(
            f"DrarchySidebarItem {{ min-height: {theme.ui.button_height - spacing.sm}px; }}"
        )
        self._header_layout.setContentsMargins(margin, spacing.xl, margin, spacing.xs)
        self._header_layout.setSpacing(spacing.lg)
        self._brand_layout.setSpacing(spacing.sm)
        side = theme.ui.icon_size
        brand_icon = get_icon("settings", theme.colors.primary)
        self._brand_icon.setPixmap(brand_icon.pixmap(QSize(side, side), self.devicePixelRatioF()))
        self.setWindowIcon(brand_icon)
        self._search_icon.setIcon(get_icon("search", theme.colors.text_muted))
        handle = to_qss_color(to_qcolor(theme.colors.border_inactive))
        hover = to_qss_color(to_qcolor(theme.colors.text_muted))
        self.setStyleSheet(f"""
            QScrollBar:vertical {{
                width: {spacing.sm}px;
                background: transparent;
                margin: {spacing.xs}px 0;
            }}
            QScrollBar::handle:vertical {{
                background: {handle};
                min-height: {theme.ui.button_height}px;
                border-radius: {spacing.xs}px;
            }}
            QScrollBar::handle:vertical:hover {{ background: {hover}; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
        """)
        surface = self._rail.palette()
        surface.setColor(QPalette.ColorRole.Window, to_qcolor(theme.colors.surface))
        self._rail.setPalette(surface)
        self._navigation_scroll.viewport().setBackgroundRole(QPalette.ColorRole.Window)
        self._divider.setFixedWidth(theme.ui.border_width)
        divider = self._divider.palette()
        divider.setColor(QPalette.ColorRole.Window, to_qcolor(theme.colors.border_inactive))
        self._divider.setPalette(divider)

    def _focus_search(self) -> None:
        self.search.setFocus()
        self.search.selectAll()

    def _show_page(self, index: int) -> None:
        self.search.clear()
        self.stack.setCurrentIndex(index)
        self._navigation_scroll.ensureWidgetVisible(self._items[index], 0, 0)

    def _search(self, text: str) -> None:
        query = text.strip()
        if query:
            self._search_results.update_query(query)
            self.stack.setCurrentWidget(self._search_results)
        else:
            self.stack.setCurrentIndex(self.sidebar.current_index)

    def _open_result(self, result: SearchResult) -> None:
        index = self.stack.indexOf(result.page)
        self.sidebar.set_current_index(index)
        self._show_page(index)
        if result.entry is None:
            result.page.verticalScrollBar().setValue(0)
        else:
            row = result.entry.row
            row.control.setFocus(Qt.FocusReason.OtherFocusReason)
            QTimer.singleShot(0, result.page, lambda: result.page.ensureWidgetVisible(row))

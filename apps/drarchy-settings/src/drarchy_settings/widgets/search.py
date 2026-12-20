from dataclasses import dataclass

from drarchy_ui import DrarchyApplication, DrarchyButton, DrarchyCard, DrarchyLabel
from PySide6.QtCore import Qt, Signal

from ..pages.base import PageScrollArea, SearchEntry, SettingsPage


@dataclass(frozen=True)
class SearchResult:
    page: SettingsPage
    entry: SearchEntry | None = None


class SearchResults(PageScrollArea):
    """Find pages and individual settings using their visible text."""

    activated = Signal(SearchResult)

    def __init__(self, app: DrarchyApplication, pages: list[SettingsPage]) -> None:
        super().__init__(app)
        self._pages = pages
        self._first: SearchResult | None = None
        self._cards: list[DrarchyCard] = []
        self.content.addWidget(DrarchyLabel("Search results", variant="heading"))
        self._summary = DrarchyLabel(variant="muted")
        self._summary.setTextFormat(Qt.TextFormat.PlainText)
        self._summary.setWordWrap(True)
        self.content.addWidget(self._summary)

    def update_query(self, query: str) -> None:
        for card in self._cards:
            self.content.removeWidget(card)
            card.hide()
            card.deleteLater()
        self._cards.clear()
        self._first = None
        words = query.casefold().split()
        matches: list[tuple[int, SearchResult]] = []
        for page in self._pages:
            if all(word in page.title.casefold() for word in words):
                matches.append((0, SearchResult(page)))
            for entry in page.entries:
                scope = f"{entry.title} {entry.description} {entry.group} {page.title}".casefold()
                if all(word in scope for word in words):
                    rank = 1 if all(word in entry.title.casefold() for word in words) else 2
                    matches.append((rank, SearchResult(page, entry)))
        matches.sort(key=lambda pair: pair[0])
        for _, result in matches:
            self._add_result(result)
        if matches:
            self._first = matches[0][1]
            count = len(matches)
            self._summary.setText("1 match" if count == 1 else f"{count} matches")
        else:
            self._summary.setText(f"No settings found for “{query}”.")
        self.verticalScrollBar().setValue(0)

    def _add_result(self, result: SearchResult) -> None:
        entry = result.entry
        title = entry.title if entry else result.page.title
        context = f"{result.page.title} / {entry.group}" if entry else result.page.description
        card = DrarchyCard()
        details = DrarchyLabel(context, variant="caption")
        details.setWordWrap(True)
        button = DrarchyButton(
            title, variant="outline", icon=entry.icon if entry else result.page.icon
        )
        button.clicked.connect(lambda: self.activated.emit(result))
        card.content_layout.addWidget(details)
        card.content_layout.addWidget(button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.content.addWidget(card)
        self._cards.append(card)

    def open_first(self) -> None:
        if self._first is not None:
            self.activated.emit(self._first)

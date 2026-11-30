"""The five layouts. Each is a view over the same engine and card widgets; none of them decides anything.

Every view has a scroll area holding its cards and a refresh() method.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCompleter, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea, QSizePolicy, QSlider, QVBoxLayout,
    QWidget,
)

from mutterquill.ui import presenter
from mutterquill.ui.widgets import CompactCard, SuggestionChip, button, label

FOCUS = "focus"
STACKED = "stacked"
GRID = "grid"
COMPACT = "compact"
TICKER = "ticker"
NAMES = {
    FOCUS: "Focus card + tabs", STACKED: "Stacked column", GRID: "Grid", COMPACT: "Compact overlay",
    TICKER: "Bottom ticker",
}
SMALL = (COMPACT, TICKER)
COMPACT_SUGGESTIONS = 3
TICKER_HEIGHT = 64
TICKER_OPEN_HEIGHT = 460
_EMPTY = "Cards appear here when Mutterquill hears a term."


def clear(layout, keep=0):
    while layout.count() > keep:
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()


def scroll_area(horizontal=False):
    made = QScrollArea()
    made.setWidgetResizable(True)
    if not horizontal:
        made.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return made


class TrayPanel(QFrame):
    """The side tray: suggestions, history and the sensitivity slider."""

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.setObjectName("tray")
        self.setFixedWidth(310)
        column = QVBoxLayout(self)
        column.setContentsMargins(16, 16, 16, 16)
        column.setSpacing(10)
        self.title = label("Suggestions", "heading")
        column.addWidget(self.title)
        column.addWidget(label("Heard, but not sure. Open one to see it.", "muted"))
        holder = QWidget()
        self.chips = QVBoxLayout(holder)
        self.chips.setContentsMargins(0, 0, 0, 0)
        self.chips.setSpacing(8)
        self.chips.addStretch()
        area = scroll_area()
        area.setWidget(holder)
        column.addWidget(area, 1)
        self.history_button = button("History", lambda: window.show_history(self.history_button))
        column.addWidget(self.history_button)
        column.addWidget(label("Sensitivity", "muted"))
        slider = QSlider(Qt.Horizontal)
        slider.setRange(0, 100)
        slider.setValue(round(window.engine.settings.sensitivity * 100))
        slider.valueChanged.connect(window.set_sensitivity)
        column.addWidget(slider)
        ends = QHBoxLayout()
        ends.addWidget(label("Fewer popups", "muted", wrap=False))
        ends.addStretch()
        ends.addWidget(label("More popups", "muted", wrap=False))
        column.addLayout(ends)

    def refresh(self):
        engine = self.window_.engine
        clear(self.chips, keep=1)
        self.title.setText(f"Suggestions ({len(engine.tray)})")
        for index, item in enumerate(engine.tray):
            kind = presenter.CATEGORY_NAMES[engine.cards[item.cards[0]]["category"]]
            self.chips.insertWidget(index, SuggestionChip(
                presenter.tab_title(engine.cards, item.cards),
                f"{kind} · {self.window_.reasons.get(item.cards, '')}",
                lambda ids=item.cards: self.window_.open_ids(ids),
                lambda ids=item.cards: self.window_.dismiss_ids(ids),
            ))
        self.history_button.setEnabled(bool(engine.history))


class FullView(QWidget):
    """Focus + tabs, stacked column or grid, with search and the side tray."""

    def __init__(self, window, kind):
        super().__init__()
        self.window_ = window
        self.kind = kind
        self._shown = None
        row = QHBoxLayout(self)
        row.setContentsMargins(20, 8, 20, 8)
        row.setSpacing(20)
        column = QVBoxLayout()
        column.setSpacing(10)
        row.addLayout(column, 1)

        top = QHBoxLayout()
        self.tabs = QHBoxLayout()
        self.tabs.setSpacing(6)
        top.addLayout(self.tabs)
        top.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search cards")
        self.search.setFixedWidth(220)
        self.search.returnPressed.connect(lambda: window.open_by_name(self.search.text()))
        completer = QCompleter(sorted({card["name"] for card in window.engine.cards.values()}), self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.activated.connect(window.open_by_name)
        self.search.setCompleter(completer)
        top.addWidget(self.search)
        column.addLayout(top)

        self.scroll = scroll_area()
        column.addWidget(self.scroll, 1)
        if kind == FOCUS:
            actions = QHBoxLayout()
            self.reason_line = label("", "muted")
            actions.addWidget(self.reason_line, 1)
            self.ignore_button = button("Ignore", window.ignore, tip="Never pop this card up again (undo in Settings)")
            self.pin_button = button("Pin", window.toggle_pin, tip="Keep this card (Ctrl+P)")
            self.dismiss_button = button("Dismiss", window.dismiss, tip="Close this card (Ctrl+D)")
            self.edit_button = button("Edit", lambda: window.edit_card(window.engine.focus.cards[0]))
            for made in (self.edit_button, self.ignore_button, self.pin_button, self.dismiss_button):
                actions.addWidget(made)
            column.addLayout(actions)
        self.tray = TrayPanel(window)
        row.addWidget(self.tray)

    def refresh(self):
        if self.kind == FOCUS:
            self._refresh_focus()
        else:
            self._refresh_many()
        self.tray.refresh()

    def _refresh_focus(self):
        window, engine = self.window_, self.window_.engine
        focus = engine.focus
        clear(self.tabs)
        for card in engine.open:
            title = presenter.tab_title(engine.cards, card.cards)
            title += (" · NEW" if card.flashing else "") + (" · pinned" if card.pinned else "")
            tab = button(title, lambda ids=card.cards: window.open_ids(ids), "tab")
            tab.setCheckable(True)
            tab.setChecked(card is focus)
            tab.setProperty("flashing", card.flashing)
            self.tabs.addWidget(tab)
        for made in (self.pin_button, self.dismiss_button, self.ignore_button, self.edit_button):
            made.setEnabled(focus is not None)
        self.edit_button.setText(window.edit_label(focus.cards[0]) if focus else "Edit")
        self.pin_button.setText("Unpin" if focus and focus.pinned else "Pin")
        self.reason_line.setText(window.reasons.get(focus.cards, "") if focus else "")
        wanted = (focus.cards if focus else None, window.view_state())
        if wanted == self._shown:
            return
        self._shown = wanted
        holder, column = self._holder()
        for identifier in focus.cards if focus else ():
            column.addWidget(window.card_widget(identifier))
        self._finish(holder, column, focus is None)

    def _refresh_many(self):
        window, engine = self.window_, self.window_.engine
        wanted = (
            tuple((card.cards, card.pinned, card.flashing, card is engine.focus) for card in engine.open),
            window.view_state(),
        )
        if wanted == self._shown:
            return
        self._shown = wanted
        newest_first = list(reversed(engine.open))
        if self.kind == STACKED:
            holder, column = self._holder()
            for card in newest_first:
                column.addWidget(self._entry(card, columns=3))
        else:
            holder = QWidget()
            column = QVBoxLayout(holder)
            column.setContentsMargins(0, 0, 6, 0)
            grid = QGridLayout()
            grid.setSpacing(12)
            for index, card in enumerate(newest_first):
                grid.addWidget(self._entry(card, columns=2), index // 2, index % 2, Qt.AlignTop)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
            column.addLayout(grid)
        self._finish(holder, column, not engine.open)

    def _entry(self, card, columns):
        """One popup with its own buttons, for the layouts that show several."""
        window = self.window_
        entry = QWidget()
        column = QVBoxLayout(entry)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        actions = QHBoxLayout()
        status = "NEW · " if card.flashing else ""
        actions.addWidget(label(status + window.reasons.get(card.cards, ""), "muted"), 1)
        if card is not window.engine.focus:
            actions.addWidget(button("Select", lambda ids=card.cards: window.open_ids(ids)))
        actions.addWidget(button(window.edit_label(card.cards[0]), lambda ids=card.cards: window.edit_card(ids[0])))
        pin = "Unpin" if card.pinned else "Pin"
        actions.addWidget(button(pin, lambda ids=card.cards: window.toggle_pin_ids(ids)))
        actions.addWidget(button("Dismiss", lambda ids=card.cards: window.dismiss_ids(ids)))
        column.addLayout(actions)
        for identifier in card.cards:
            made = window.card_widget(identifier, columns)
            made.setProperty("focused", card is window.engine.focus)
            column.addWidget(made)
        return entry

    def _holder(self):
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 6, 0)
        column.setSpacing(12)
        return holder, column

    def _finish(self, holder, column, empty):
        if empty:
            column.addWidget(label(_EMPTY, "muted"))
        column.addStretch()
        self.scroll.setWidget(holder)


class CompactView(QWidget):
    """A narrow window of small cards that sits on top of other programs."""

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 8, 8, 8)
        column.setSpacing(8)
        top = QHBoxLayout()
        self.controls = SmallControls(window)
        top.addWidget(self.controls.mode)
        top.addWidget(self.controls.audio)
        top.addStretch()
        top.addWidget(self.controls.mute)
        top.addWidget(self.controls.full)
        column.addLayout(top)
        self.scroll = scroll_area()
        column.addWidget(self.scroll, 1)
        self.chips = QVBoxLayout()
        self.chips.setSpacing(4)
        column.addLayout(self.chips)

    def refresh(self):
        window, engine = self.window_, self.window_.engine
        self.controls.refresh()
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 4, 0)
        for card in reversed(engine.open):
            for identifier in card.cards:
                model, note = window.card_content(identifier)
                column.addWidget(CompactCard(
                    model, note, card is engine.focus, card.pinned,
                    lambda ids=card.cards: window.expand(ids),
                    lambda ids=card.cards: window.toggle_pin_ids(ids),
                    lambda ids=card.cards: window.dismiss_ids(ids),
                ))
        if not engine.open:
            column.addWidget(label(_EMPTY, "muted"))
        column.addStretch()
        self.scroll.setWidget(holder)
        clear(self.chips)
        for item in engine.tray[:COMPACT_SUGGESTIONS]:
            self.chips.addWidget(_small_chip(window, item.cards))
        extra = len(engine.tray) - COMPACT_SUGGESTIONS
        if extra > 0:
            self.chips.addWidget(label(f"{extra} more suggestions in the full window", "muted"))


class TickerView(QWidget):
    """A thin strip of titles at the bottom of the screen. Clicking a title opens its card above the strip."""

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.opened = None
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 4, 8, 4)
        self.scroll = scroll_area()
        self.scroll.hide()
        column.addWidget(self.scroll, 1)
        strip = QHBoxLayout()
        self.controls = SmallControls(window)
        strip.addWidget(self.controls.mode)
        strip.addWidget(self.controls.audio)
        holder = QWidget()
        self.titles = QHBoxLayout(holder)
        self.titles.setContentsMargins(0, 0, 0, 0)
        self.titles.addStretch()
        area = scroll_area(horizontal=True)
        area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setFixedHeight(48)
        area.setWidget(holder)
        strip.addWidget(area, 1)
        strip.addWidget(self.controls.mute)
        strip.addWidget(self.controls.full)
        column.addLayout(strip)

    def toggle(self, ids):
        self.opened = None if ids == self.opened else ids
        if self.opened:
            self.window_.engine.tap(ids, self.window_.clock())
        self.window_.place_ticker(self.opened is not None)
        self.window_.refresh()

    def refresh(self):
        window, engine = self.window_, self.window_.engine
        self.controls.refresh()
        if self.opened and all(card.cards != self.opened for card in engine.open):
            self.opened = None
            window.place_ticker(False)
        clear(self.titles, keep=1)
        position = 0
        for card in reversed(engine.open):
            title = presenter.tab_title(engine.cards, card.cards) + (" · NEW" if card.flashing else "")
            tab = button(title, lambda ids=card.cards: self.toggle(ids), "tab")
            tab.setCheckable(True)
            tab.setChecked(card.cards == self.opened)
            tab.setProperty("flashing", card.flashing)
            self.titles.insertWidget(position, tab)
            position += 1
        if engine.tray:
            self.titles.insertWidget(position, label("Maybe:", "muted", wrap=False))
            for offset, item in enumerate(engine.tray, 1):
                self.titles.insertWidget(position + offset, _small_chip(window, item.cards))
        self.scroll.setVisible(self.opened is not None)
        if self.opened:
            holder = QWidget()
            column = QVBoxLayout(holder)
            row = QHBoxLayout()
            row.addStretch()
            row.addWidget(button("Dismiss", lambda: window.dismiss_ids(self.opened)))
            row.addWidget(button("Close", lambda: self.toggle(self.opened)))
            column.addLayout(row)
            for identifier in self.opened:
                column.addWidget(window.card_widget(identifier))
            column.addStretch()
            self.scroll.setWidget(holder)


class SmallControls:
    """What a small layout must still show: the mode badge, whether audio is on, mute and the way back."""

    def __init__(self, window):
        self.window_ = window
        self.mode = button("", window.switch_mode, "mode", "Switch between DM and player mode")
        self.audio = label("", "muted", wrap=False)
        self.mute = button("Mute", window.toggle_mute, tip="Stop reacting to speech (Ctrl+M)")
        self.mute.setCheckable(True)
        self.full = button("Full window", window.leave_small_layout, tip="Back to the full window")

    def refresh(self):
        settings = self.window_.engine.settings
        self.mode.setText("DM" if settings.mode == "dm" else "PLAYER")
        self.audio.setText("● Listening" if self.window_.listening() else "Audio off")
        self.mute.setChecked(settings.muted)
        self.mute.setText("Muted" if settings.muted else "Mute")


def _small_chip(window, ids):
    chip = QFrame()
    chip.setObjectName("suggestion")
    row = QHBoxLayout(chip)
    row.setContentsMargins(4, 2, 4, 2)
    title = presenter.tab_title(window.engine.cards, ids)
    row.addWidget(button(f"{title}?", lambda: window.suggestion_clicked(ids), "link"), 1)
    row.addWidget(button("×", lambda: window.dismiss_ids(ids), tip=f"Dismiss {title}"))
    if window.appearance.layout == TICKER:
        chip.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
    return chip


def make(window, kind):
    if kind == COMPACT:
        return CompactView(window)
    if kind == TICKER:
        return TickerView(window)
    return FullView(window, kind)

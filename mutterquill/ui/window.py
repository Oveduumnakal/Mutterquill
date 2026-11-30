"""The focus card + tabs screen with the always-visible suggestion tray."""

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QCompleter, QDialog, QFrame, QHBoxLayout, QLineEdit, QMainWindow, QMenu, QMessageBox,
    QScrollArea, QSlider, QVBoxLayout, QWidget,
)

from mutterquill import library, preferences, views
from mutterquill.matcher import Matcher
from mutterquill.speech import pipeline
from mutterquill.ui import presenter, theme
from mutterquill.ui.settings_dialog import SettingsDialog
from mutterquill.ui.widgets import AudioToggle, CardWidget, SuggestionChip, button, label

HEARD_SECONDS = 10
ATTRIBUTION = (
    "This work includes material taken from the System Reference Document 5.1 (“SRD 5.1”) by Wizards of the Coast "
    "LLC and available at https://dnd.wizards.com/resources/systems-reference-document. The SRD 5.1 is licensed "
    "under the Creative Commons Attribution 4.0 International License available at "
    "https://creativecommons.org/licenses/by/4.0/legalcode."
)
_MODE_TEXT = {
    views.DM: ("DM MODE", "Everything is shown"),
    views.PLAYER: ("PLAYER MODE", "DM details are hidden"),
}


class MainWindow(QMainWindow):
    """data is cards.json; layers are the personal cards and packs; audio is an AudioController or None."""

    def __init__(self, data, engine, layers=(), audio=None, type_box=False, clock=time.monotonic,
                 appearance=None, preferences_path=None, mute_command="", from_packs=()):
        super().__init__()
        self.data = data
        self.engine = engine
        self.layers = list(layers)
        self.audio = audio
        self.clock = clock
        self.appearance = appearance or preferences.Appearance()
        self.preferences_path = preferences_path
        self.mute_command = mute_command
        self.from_packs = set(from_packs)
        self._reasons = {}
        self._shown = None
        self.setWindowTitle("Mutterquill")
        self.resize(1200, 760)

        root = QWidget()
        column = QVBoxLayout(root)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self._header())
        middle = QHBoxLayout()
        middle.setContentsMargins(20, 8, 20, 16)
        middle.setSpacing(20)
        middle.addLayout(self._focus_column(type_box), 1)
        middle.addWidget(self._tray())
        column.addLayout(middle, 1)
        self.setCentralWidget(root)
        self._shortcuts()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._pulse)
        self._timer.start(100)
        self._heard_timer = QTimer(self)
        self._heard_timer.setSingleShot(True)
        self._heard_timer.timeout.connect(lambda: self.heard_line.setText(""))
        if audio:
            audio.heard.connect(self.on_words)
            audio.status.connect(self.say)
            audio.failed.connect(self._audio_failed)
        self.apply_appearance()
        self.refresh()

    def _header(self):
        frame = QFrame()
        frame.setObjectName("header")
        row = QHBoxLayout(frame)
        row.setContentsMargins(20, 10, 20, 10)
        row.setSpacing(10)
        row.addWidget(label("Mutterquill", "brand", wrap=False))
        self.mode_button = button("", self.switch_mode, "mode", "Switch between DM and player mode")
        self.mode_note = label("", "muted", wrap=False)
        row.addWidget(self.mode_button)
        row.addWidget(self.mode_note)
        row.addStretch()
        self.toggles = {}
        for source, name in ((pipeline.MICROPHONE, "Mic"), (pipeline.COMPUTER, "Discord audio")):
            toggle = AudioToggle(name)
            toggle.toggled.connect(lambda on, key=source: self._set_audio(key, on))
            self.toggles[source] = toggle
            row.addWidget(toggle)
        self.mute_button = button("Mute", self.toggle_mute, tip="Stop reacting to speech (Ctrl+M)")
        self.mute_button.setCheckable(True)
        row.addWidget(self.mute_button)
        row.addWidget(button("Settings", self.open_settings))
        row.addWidget(button("About", self._about))
        return frame

    def _focus_column(self, type_box):
        column = QVBoxLayout()
        column.setSpacing(10)
        top = QHBoxLayout()
        self.tabs = QHBoxLayout()
        self.tabs.setSpacing(6)
        top.addLayout(self.tabs)
        top.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search cards")
        self.search.setFixedWidth(220)
        self.search.returnPressed.connect(lambda: self.open_by_name(self.search.text()))
        names = sorted({card["name"] for card in self.engine.cards.values()})
        completer = QCompleter(names, self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.activated.connect(self.open_by_name)
        self.search.setCompleter(completer)
        top.addWidget(self.search)
        column.addLayout(top)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        column.addWidget(self.scroll, 1)

        actions = QHBoxLayout()
        self.reason_line = label("", "muted")
        actions.addWidget(self.reason_line, 1)
        self.pin_button = button("Pin", self.toggle_pin, tip="Keep this card (Ctrl+P)")
        self.dismiss_button = button("Dismiss", self.dismiss, tip="Close this card (Ctrl+D)")
        self.ignore_button = button("Ignore", self.ignore, tip="Never pop this card up again (undo in Settings)")
        actions.addWidget(self.ignore_button)
        actions.addWidget(self.pin_button)
        actions.addWidget(self.dismiss_button)
        column.addLayout(actions)

        self.heard_line = label("", "muted")
        column.addWidget(self.heard_line)
        if type_box:
            typed = QLineEdit()
            typed.setPlaceholderText("Testing: type what was said, then press Enter")
            typed.returnPressed.connect(lambda: (self.hear(typed.text()), typed.clear()))
            column.addWidget(typed)
        return column

    def _tray(self):
        frame = QFrame()
        frame.setObjectName("tray")
        frame.setFixedWidth(310)
        column = QVBoxLayout(frame)
        column.setContentsMargins(16, 16, 16, 16)
        column.setSpacing(10)
        self.tray_title = label("Suggestions", "heading")
        column.addWidget(self.tray_title)
        column.addWidget(label("Heard, but not sure. Open one to see it.", "muted"))
        holder = QWidget()
        self.chips = QVBoxLayout(holder)
        self.chips.setContentsMargins(0, 0, 0, 0)
        self.chips.setSpacing(8)
        self.chips.addStretch()
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setWidget(holder)
        column.addWidget(area, 1)
        self.history_button = button("History", self._show_history)
        column.addWidget(self.history_button)
        column.addWidget(label("Sensitivity", "muted"))
        slider = QSlider(Qt.Horizontal)
        slider.setRange(0, 100)
        slider.setValue(int(self.engine.settings.sensitivity * 100))
        slider.valueChanged.connect(lambda value: setattr(self.engine.settings, "sensitivity", value / 100))
        column.addWidget(slider)
        ends = QHBoxLayout()
        ends.addWidget(label("Fewer popups", "muted", wrap=False))
        ends.addStretch()
        ends.addWidget(label("More popups", "muted", wrap=False))
        column.addLayout(ends)
        return frame

    def _shortcuts(self):
        for keys, action in (
            ("Ctrl+P", self.toggle_pin), ("Ctrl+D", self.dismiss), ("Ctrl+M", self.toggle_mute),
            ("Ctrl+Tab", self.next_tab), ("Ctrl+F", lambda: self.search.setFocus()),
        ):
            QShortcut(QKeySequence(keys), self, activated=action)

    def hear(self, text, certainties=None):
        if self.engine.settings.muted:
            return
        for item in self.engine.hear(text, self.clock(), certainties):
            self._reasons[item.cards] = presenter.reason(item)
        self.heard_line.setText(f"Just heard: “{text}”")
        self._heard_timer.start(HEARD_SECONDS * 1000)
        self.refresh()

    def on_words(self, words):
        text = " ".join(word.text for word in words)
        self.hear(text, [word.probability for word in words for _ in word.text.split()])

    def say(self, message):
        self.statusBar().showMessage(message, 8000)

    def toggle_mute(self):
        muted = not self.engine.settings.muted
        self.engine.settings.muted = muted
        self.mute_button.setChecked(muted)
        self.mute_button.setText("Muted" if muted else "Mute")
        if muted:
            self.heard_line.setText("")
        self.say("Muted: speech is ignored." if muted else "Listening to speech again.")

    def toggle_pin(self):
        card = self.engine.focus
        if card:
            self.engine.pin(card.cards, not card.pinned)
            self.refresh()

    def dismiss(self):
        if self.engine.focus:
            self.engine.dismiss(self.engine.focus.cards, self.clock())
            self.refresh()

    def ignore(self):
        focus = self.engine.focus
        if focus:
            self.engine.settings.ignored.update(focus.cards)
            self.engine.dismiss(focus.cards, self.clock())
            self.save()
            self.refresh()

    def open_settings(self):
        dialog = self.settings_dialog()
        if dialog.exec() == QDialog.Accepted:
            self.apply_settings(dialog)

    def settings_dialog(self):
        return SettingsDialog(self.engine.settings, self.appearance, self.engine.cards, self.mute_command, self)

    def apply_settings(self, dialog):
        dialog.apply()
        self.engine.trim()
        self.apply_appearance()
        self._shown = None
        self.save()
        self.refresh()

    def apply_appearance(self):
        QApplication.instance().setStyleSheet(theme.style_sheet(self.appearance.theme, self.appearance.text_scale))
        if bool(self.windowFlags() & Qt.WindowStaysOnTopHint) != self.appearance.on_top:
            visible = self.isVisible()
            self.setWindowFlag(Qt.WindowStaysOnTopHint, self.appearance.on_top)
            if visible:
                self.show()

    def save(self):
        if self.preferences_path:
            preferences.save(self.preferences_path, self.engine.settings, self.appearance, self.from_packs)

    def next_tab(self):
        self.engine.next_tab(self.clock())
        self.refresh()

    def open_ids(self, ids):
        self.engine.tap(ids, self.clock())
        self.refresh()

    def open_by_name(self, name):
        wanted = name.strip().lower()
        ids = tuple(
            card["id"] for card in self.engine.cards.values()
            if card["name"].lower() == wanted and views.visible_to(card, self.engine.settings.mode)
        )
        if ids:
            self.open_ids(ids)
            self.search.clear()

    def switch_mode(self):
        settings = self.engine.settings
        settings.mode = views.PLAYER if settings.mode == views.DM else views.DM
        cards = library.combine(self.data["cards"], self.layers, settings.mode)
        self.engine.reload(cards, Matcher.from_data(self.data, cards), self.clock())
        self._reasons = {}
        self._shown = None
        self.heard_line.setText("")
        self.save()
        self.refresh()

    def _set_audio(self, source, on):
        if self.audio:
            self.audio.start(source) if on else self.audio.stop(source)

    def _audio_failed(self, source, message):
        self.toggles[source].button.setChecked(False)
        self.say(message)

    def _pulse(self):
        if self.audio:
            for source, toggle in self.toggles.items():
                toggle.set_level(self.audio.level(source))
        before = [card.cards for card in self.engine.open]
        self.engine.tick(self.clock())
        if before != [card.cards for card in self.engine.open]:
            self.refresh()

    def refresh(self):
        badge, note = _MODE_TEXT[self.engine.settings.mode]
        self.mode_button.setText(badge)
        self.mode_note.setText(note)
        self._refresh_tabs()
        self._refresh_card()
        self._refresh_tray()

    def _clear(self, layout, keep=0):
        while layout.count() > keep:
            widget = layout.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()

    def _refresh_tabs(self):
        self._clear(self.tabs)
        for card in self.engine.open:
            title = presenter.tab_title(self.engine.cards, card.cards)
            title += (" · NEW" if card.flashing else "") + (" · pinned" if card.pinned else "")
            tab = button(title, lambda ids=card.cards: self.open_ids(ids), "tab")
            tab.setCheckable(True)
            tab.setChecked(card is self.engine.focus)
            tab.setProperty("flashing", card.flashing)
            self.tabs.addWidget(tab)

    def _refresh_card(self):
        focus = self.engine.focus
        self.pin_button.setEnabled(focus is not None)
        self.dismiss_button.setEnabled(focus is not None)
        self.ignore_button.setEnabled(focus is not None)
        self.pin_button.setText("Unpin" if focus and focus.pinned else "Pin")
        self.reason_line.setText(self._reasons.get(focus.cards, "") if focus else "")
        wanted = (focus.cards if focus else None, self.engine.settings.mode, len(self.engine.settings.identified))
        if wanted == self._shown:
            return
        self._shown = wanted
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 6, 0)
        column.setSpacing(12)
        for identifier in focus.cards if focus else ():
            column.addWidget(self._card_widget(identifier))
        if not focus:
            column.addWidget(label("Cards appear here when Mutterquill hears a term.", "muted"))
        column.addStretch()
        self.scroll.setWidget(holder)

    def _card_widget(self, identifier):
        card = self.engine.cards[identifier]
        shown = self.engine.show(identifier)
        links = [
            (link, self.engine.cards[link]["name"]) for link in shown["see_also"]
            if link in self.engine.cards and views.visible_to(self.engine.cards[link], self.engine.settings.mode)
        ]
        return CardWidget(
            presenter.card_model(shown, card.get("custom", False)),
            presenter.hidden_note(card, shown, self.engine.settings.mode),
            links,
            lambda target: self.open_ids((target,)),
            self._identify_action(card),
        )

    def _identify_action(self, card):
        """A player can mark a magic item identified on their own copy."""
        settings = self.engine.settings
        if settings.mode != views.PLAYER or card["category"] != "magic_item" or card["id"] in settings.identified:
            return None
        return "Mark identified", lambda: self.identify(card["id"])

    def identify(self, identifier):
        self.engine.settings.identified.add(identifier)
        self.save()
        self.refresh()

    def _refresh_tray(self):
        self._clear(self.chips, keep=1)
        suggestions = self.engine.tray
        self.tray_title.setText(f"Suggestions ({len(suggestions)})")
        for index, item in enumerate(suggestions):
            kind = presenter.CATEGORY_NAMES[self.engine.cards[item.cards[0]]["category"]]
            chip = SuggestionChip(
                presenter.tab_title(self.engine.cards, item.cards),
                f"{kind} · {self._reasons.get(item.cards, '')}",
                lambda ids=item.cards: self.open_ids(ids),
                lambda ids=item.cards: (self.engine.dismiss(ids, self.clock()), self.refresh()),
            )
            self.chips.insertWidget(index, chip)
        self.history_button.setEnabled(bool(self.engine.history))

    def _show_history(self):
        menu = QMenu(self)
        for ids in self.engine.history[:15]:
            title = presenter.tab_title(self.engine.cards, ids)
            menu.addAction(title, lambda ids=ids: self.open_ids(ids))
        menu.exec(self.history_button.mapToGlobal(self.history_button.rect().topLeft()))

    def _about(self):
        QMessageBox.about(self, "About Mutterquill", f"Mutterquill · GPL-3.0-or-later\n\n{ATTRIBUTION}")

    def closeEvent(self, event):
        self.save()
        if self.audio:
            self.audio.close()
        super().closeEvent(event)

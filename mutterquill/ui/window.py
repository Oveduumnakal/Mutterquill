"""The main window: header, the chosen layout, and everything the buttons do."""

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QLineEdit, QMainWindow, QMenu, QMessageBox, QVBoxLayout, QWidget,
)

from mutterquill import editing, library, paths, preferences, views
from mutterquill.assemble import assemble
from mutterquill.speech import pipeline
from mutterquill.speech.setup_checks import SpeechSetup
from mutterquill.ui import images, layouts, presenter, theme
from mutterquill.ui.editor import DELETE, EditorDialog
from mutterquill.ui.first_run import FirstRunDialog
from mutterquill.ui.packs_dialog import PacksDialog
from mutterquill.ui.party_dialog import PartyDialog
from mutterquill.ui.settings_dialog import SettingsDialog
from mutterquill.ui.updater import Updater
from mutterquill.ui.widgets import AudioToggle, CardWidget, button, label

HEARD_SECONDS = 10
ONE_ROW_TEXT_SCALE = 110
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
                 appearance=None, preferences_path=None, mute_command="", own_identified=None, user_data=None,
                 holders=None):
        super().__init__()
        self.data = data
        self.engine = engine
        self.layers = list(layers)
        self.audio = audio
        self.clock = clock
        self.appearance = appearance or preferences.Appearance()
        self.preferences_path = preferences_path
        self.mute_command = mute_command
        self.own_identified = set(engine.settings.identified if own_identified is None else own_identified)
        self.user_data = user_data
        self.holders = holders or {}
        self.updater = Updater(parent=self)
        self._update = None
        if audio:
            audio.model = self.appearance.speech_model
        self._pictures = {}
        self.reasons = {}
        self.expanded = set()
        self.view = None
        self._full_layout = layouts.FOCUS
        self._full_size = None
        self.setWindowTitle("Mutterquill")
        self.resize(1200, 760)

        root = QWidget()
        column = QVBoxLayout(root)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.header = self._header()
        column.addWidget(self.header)
        self._body = QVBoxLayout()
        column.addLayout(self._body, 1)
        self.heard_line = label("", "muted")
        self.heard_line.setContentsMargins(20, 0, 20, 4)
        column.addWidget(self.heard_line)
        self.type_box = None
        if type_box:
            self.type_box = QLineEdit()
            self.type_box.setPlaceholderText("Testing: type what was said, then press Enter")
            self.type_box.returnPressed.connect(lambda: (self.hear(self.type_box.text()), self.type_box.clear()))
            column.addWidget(self.type_box)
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

    @property
    def scroll(self):
        return self.view.scroll

    def _header(self):
        frame = QFrame()
        frame.setObjectName("header")
        rows = QVBoxLayout(frame)
        rows.setContentsMargins(20, 10, 20, 10)
        rows.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        rows.addLayout(row)
        self._header_row = row
        self._menu_row = QHBoxLayout()
        self._menu_row.setSpacing(8)
        self._menu_row.addStretch()
        rows.addLayout(self._menu_row)
        row.addWidget(label("Mutterquill", "brand", wrap=False))
        self.mode_button = button("", self.switch_mode, "mode", "Switch between DM and player mode")
        row.addWidget(self.mode_button)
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
        self.layout_button = button("Layout", self._choose_layout)
        self._menu_buttons = [
            button("New card", self.new_card), button("Packs", self.open_packs), button("Party", self.open_party),
            self.layout_button, button("Settings", self.open_settings), button("About", self._about),
        ]
        self.update_button = button("Update available", self._offer_update, "mode")
        self.update_button.hide()
        row.addWidget(self.update_button)
        self._arrange_header(100)
        self.connect_updater(self.updater)
        return frame

    def connect_updater(self, updater):
        self.updater = updater
        updater.status.connect(self.say)
        updater.found.connect(self._update_found)
        updater.installed.connect(lambda: self.update_button.hide())

    def _update_found(self, update):
        self._update = update
        self.update_button.setText(f"Update to {update.version}")
        self.update_button.show()

    def _offer_update(self):
        if not self._update:
            return
        question = f"Download and install version {self._update.version}? It takes effect after a restart."
        if QMessageBox.question(self, "Update", question) == QMessageBox.Yes:
            self.updater.fetch(self._update)

    def _arrange_header(self, text_scale):
        """At large text sizes the menu buttons get a row of their own, so the window still fits small screens."""
        target = self._menu_row if text_scale > ONE_ROW_TEXT_SCALE else self._header_row
        for made in self._menu_buttons:
            self._header_row.removeWidget(made)
            self._menu_row.removeWidget(made)
            target.addWidget(made)

    def _shortcuts(self):
        for keys, action in (
            ("Ctrl+P", self.toggle_pin), ("Ctrl+D", self.dismiss), ("Ctrl+M", self.toggle_mute),
            ("Ctrl+Tab", self.next_tab), ("Ctrl+F", self._focus_search),
        ):
            QShortcut(QKeySequence(keys), self, activated=action)

    def _focus_search(self):
        if hasattr(self.view, "search"):
            self.view.search.setFocus()

    def set_layout(self, kind):
        if self.view and self.view.__class__ is layouts.FullView and self.isVisible():
            self._full_size = self.size()
        self.appearance.layout = kind
        if kind not in layouts.SMALL:
            self._full_layout = kind
        if self.view:
            self._body.removeWidget(self.view)
            self.view.hide()
            self.view.deleteLater()
        self.view = None
        small = kind in layouts.SMALL
        self.header.setVisible(not small)
        self.heard_line.setVisible(not small)
        if self.type_box:
            self.type_box.setVisible(kind != layouts.TICKER)
        self.view = layouts.make(self, kind)
        self._body.addWidget(self.view)
        self.statusBar().setVisible(not small)
        self.refresh()
        reopen = self._apply_on_top()
        self._place(kind)
        if reopen:
            self.show()
            self._place(kind)

    def _recalculate_size_limits(self):
        """Qt updates minimum sizes later; do it now so a smaller size is not refused."""
        self.view.layout().activate()
        self.centralWidget().layout().activate()
        self.layout().activate()

    def _place(self, kind):
        self._recalculate_size_limits()
        screen = QApplication.primaryScreen().availableGeometry()
        if kind == layouts.COMPACT:
            width, height = 380, min(560, screen.height() - 60)
            self.resize(width, height)
            self.move(screen.right() - width, screen.top() + 20)
        elif kind == layouts.TICKER:
            self.place_ticker(False)
        elif self._full_size:
            self.resize(self._full_size)
            self.move(screen.left() + 10, screen.top() + 10)

    def place_ticker(self, opened):
        """Dock the strip to the bottom. It stays just under screen width, because KWin treats a full-width window
        as maximized sideways and then keeps that width."""
        self.view.scroll.setVisible(opened)
        self._recalculate_size_limits()
        screen = QApplication.primaryScreen().availableGeometry()
        height = layouts.TICKER_OPEN_HEIGHT if opened else layouts.TICKER_HEIGHT
        self.setGeometry(screen.left() + 2, screen.bottom() - height + 1, screen.width() - 4, height)

    def leave_small_layout(self):
        self.set_layout(self._full_layout)
        self.save()

    def expand(self, ids):
        """Show a card from a small layout in the full window."""
        self.engine.tap(ids, self.clock())
        self.leave_small_layout()

    def suggestion_clicked(self, ids):
        if isinstance(self.view, layouts.TickerView):
            self.view.toggle(ids)
        else:
            self.open_ids(ids)

    def _choose_layout(self):
        menu = QMenu(self)
        for kind, name in layouts.NAMES.items():
            action = menu.addAction(name, lambda kind=kind: (self.set_layout(kind), self.save()))
            action.setCheckable(True)
            action.setChecked(kind == self.appearance.layout)
        menu.exec(self.layout_button.mapToGlobal(self.layout_button.rect().bottomLeft()))

    def hear(self, text, certainties=None):
        if self.engine.settings.muted:
            return
        for item in self.engine.hear(text, self.clock(), certainties):
            self.reasons[item.cards] = presenter.reason(item)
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
        if muted:
            self.heard_line.setText("")
        self.say("Muted: speech is ignored." if muted else "Listening to speech again.")
        self.refresh()

    def listening(self):
        return any(toggle.button.isChecked() for toggle in self.toggles.values())

    def set_sensitivity(self, value):
        self.engine.settings.sensitivity = value / 100

    def toggle_pin(self):
        if self.engine.focus:
            self.toggle_pin_ids(self.engine.focus.cards)

    def toggle_pin_ids(self, ids):
        card = next((item for item in self.engine.open if item.cards == ids), None)
        if card:
            self.engine.pin(ids, not card.pinned)
            self.refresh()

    def dismiss(self):
        if self.engine.focus:
            self.dismiss_ids(self.engine.focus.cards)

    def dismiss_ids(self, ids):
        self.engine.dismiss(ids, self.clock())
        self.refresh()

    def ignore(self):
        focus = self.engine.focus
        if focus:
            self.engine.settings.ignored.update(focus.cards)
            self.engine.dismiss(focus.cards, self.clock())
            self.save()
            self.refresh()

    def setup_dialog(self, setup=None):
        return FirstRunDialog(
            setup or SpeechSetup(paths.MODELS), self.engine.settings.mode, self.appearance.speech_model, self)

    def run_setup(self):
        for toggle in self.toggles.values():
            toggle.button.setChecked(False)
        dialog = self.setup_dialog()
        dialog.exec()
        self.finish_setup(dialog)
        dialog.deleteLater()

    def finish_setup(self, dialog):
        """Keep what was chosen, whether setup was finished or skipped."""
        self.appearance.speech_model = dialog.model_page.chosen()
        self.appearance.setup_done = True
        if self.audio:
            self.audio.model = self.appearance.speech_model
        if dialog.mode.currentData() != self.engine.settings.mode:
            self.switch_mode()
        self.save()

    def open_settings(self):
        dialog = self.settings_dialog()
        if dialog.exec() == QDialog.Accepted:
            self.apply_settings(dialog)
        dialog.deleteLater()

    def settings_dialog(self):
        dialog = SettingsDialog(self.engine.settings, self.appearance, self.engine.cards, self.mute_command, self)
        dialog.setup_requested.connect(self.run_setup)
        dialog.update_requested.connect(lambda: self.updater.look())
        return dialog

    def apply_settings(self, dialog):
        dialog.apply()
        self.engine.trim()
        self.apply_appearance()
        self.save()

    def apply_appearance(self):
        """Apply theme, text size and layout, rebuilding the layout."""
        QApplication.instance().setStyleSheet(theme.style_sheet(self.appearance.theme, self.appearance.text_scale))
        self._arrange_header(self.appearance.text_scale)
        self.set_layout(self.appearance.layout)

    def _apply_on_top(self):
        """Set the stay-on-top flag. Returns True if the window must be shown again.

        KWin only reads the flag when a window is created, so a visible window is destroyed and made anew.
        """
        wanted = self.appearance.on_top or self.appearance.layout in layouts.SMALL
        if bool(self.windowFlags() & Qt.WindowStaysOnTopHint) == wanted:
            return False
        visible = self.isVisible()
        if visible:
            self.hide()
            self.destroy()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, wanted)
        return visible

    def save(self):
        if self.preferences_path:
            granted = self.engine.settings.identified - self.own_identified
            preferences.save(self.preferences_path, self.engine.settings, self.appearance, granted)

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
            if hasattr(self.view, "search"):
                self.view.search.clear()

    def switch_mode(self):
        settings = self.engine.settings
        settings.mode = views.PLAYER if settings.mode == views.DM else views.DM
        self.expanded = set()
        self.heard_line.setText("")
        self.reload_cards()
        self.save()

    def view_state(self):
        """What, besides which cards are open, changes how a card is drawn."""
        return self.engine.settings.mode, len(self.engine.settings.identified)

    def card_content(self, identifier):
        card = self.engine.cards[identifier]
        shown = self.engine.show(identifier)
        model = presenter.card_model(shown, card.get("custom", False))
        model["party"] = self.holder_note(identifier)
        if card.get("stub"):
            model["footer"] = "From a character sheet"
        return model, presenter.hidden_note(card, shown, self.engine.settings.mode)

    def card_widget(self, identifier, columns=3):
        card = self.engine.cards[identifier]
        model, note = self.card_content(identifier)
        links = [
            (link, self.engine.cards[link]["name"]) for link in self.engine.show(identifier)["see_also"]
            if link in self.engine.cards and views.visible_to(self.engine.cards[link], self.engine.settings.mode)
        ]

        def remember(expanded):
            self.expanded.add(identifier) if expanded else self.expanded.discard(identifier)

        return CardWidget(
            model, note, links, lambda target: self.open_ids((target,)), self._identify_action(card), columns,
            identifier in self.expanded, remember, self.picture(identifier),
        )

    def picture(self, identifier):
        """The contents of a card's picture, or None."""
        name = self.engine.cards[identifier].get("image")
        if not name or not self.user_data or editing.layer_of(identifier) == "party":
            return None
        key = (editing.layer_of(identifier), name)
        if key not in self._pictures:
            self._pictures[key] = editing.image_bytes(self.user_data, *key)
        return self._pictures[key]

    def edit_label(self, identifier):
        return "Edit" if editing.layer_of(identifier) not in (None, "party") else "Duplicate and edit"

    def new_card(self):
        taken = editing.cards_in(self.user_data, library.PERSONAL)
        card = editing.blank("note", editing.new_uid("new card", taken))
        self.run_editor(card, library.PERSONAL, None)

    def edit_card(self, identifier):
        """Edit a custom card, or start a copy of an SRD card that overrides it."""
        layer = editing.layer_of(identifier)
        if layer and layer != "party":
            self.run_editor(editing.find(self.user_data, identifier), layer, identifier)
        else:
            self.run_editor(editing.copy_of(self.engine.show(identifier), self.user_data), library.PERSONAL, None)

    def editor_for(self, card, layer, existing):
        mode = self.engine.settings.mode
        names = {identifier: made["name"] for identifier, made in self.engine.cards.items()
                 if views.visible_to(made, mode)}
        if card.overrides and card.overrides not in names:
            names[card.overrides] = card.title
        return EditorDialog(
            editing.draft_for(card, mode), mode, names,
            lambda edited, sentence: editing.try_sentence(
                self.data, self.user_data, mode, layer, editing.merge_draft(card, edited, mode), sentence
            ),
            lambda path: images.import_image(path, self.user_data), existing, self,
        )

    def run_editor(self, card, layer, identifier):
        dialog = self.editor_for(card, layer, identifier is not None)
        result = dialog.exec()
        if result == DELETE:
            self.delete_card(layer, card.uid)
        elif result == QDialog.Accepted:
            self.save_card(card, dialog.card(), layer, identifier is not None, self.ask_clash)
        dialog.deleteLater()

    def save_card(self, before, edited, layer, existing, ask):
        """Save an edited card. ask(card, clashes) settles new trigger clashes and returns the card, or None to
        cancel."""
        mode = self.engine.settings.mode
        card = editing.merge_draft(before, edited, mode)
        found = editing.clashes(self.data["cards"], self.user_data, mode, layer, card)
        known = editing.clashes(self.data["cards"], self.user_data, mode, layer, before) if existing else []
        fresh = [clash for clash in found if clash not in known]
        if fresh:
            card = ask(card, fresh)
            if card is None:
                return None
        editing.save(self.user_data, layer, card)
        self.reload_cards()
        made = next((key for key in self.engine.cards if key.endswith(f":{layer}/{card.uid}")), None)
        if made:
            if mode == views.PLAYER and card.type == "item":
                self.own_identified.add(made)
                self.engine.settings.identified.add(made)
            self.open_ids((made,))
        return made

    def ask_clash(self, card, clashes):
        other_id, other_name = clashes[0]
        extra = f" and {len(clashes) - 1} more" if len(clashes) > 1 else ""
        box = QMessageBox(self)
        box.setWindowTitle("Trigger already in use")
        box.setText(f"“{other_name}”{extra} already answers to one of these words. Which should win?")
        mine = box.addButton("My card goes first", QMessageBox.AcceptRole)
        replace = box.addButton(f"Replace “{other_name}”", QMessageBox.ActionRole)
        theirs = box.addButton("The other goes first", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        chosen = box.clickedButton()
        box.deleteLater()
        if chosen is mine:
            return editing.settle(card, editing.FIRST)
        if chosen is theirs:
            return editing.settle(card, editing.BEHIND)
        if chosen is replace:
            return editing.settle(card, editing.OVERRIDE, other_id)
        return None

    def open_party(self):
        dialog = self.party_dialog()
        dialog.exec()
        dialog.deleteLater()

    def party_dialog(self):
        srd = [card for card in self.engine.cards.values() if not card.get("stub")]
        return PartyDialog(self.user_data, srd, self.reload_cards, self)

    def holder_note(self, identifier):
        """ "Kara has this prepared", for cards a character has."""
        names = self.holders.get(identifier)
        if not names:
            return ""
        who = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
        has = "has" if len(names) == 1 else "have"
        suffix = " prepared" if self.engine.cards[identifier]["category"] == "spell" else ""
        return f"{who} {has} this{suffix}"

    def open_packs(self):
        dialog = self.packs_dialog()
        dialog.exec()
        dialog.deleteLater()

    def packs_dialog(self):
        return PacksDialog(self.user_data, self.engine.settings.mode, self.reload_cards, self)

    def delete_card(self, layer, uid):
        editing.delete(self.user_data, layer, uid)
        self.reload_cards()

    def reload_cards(self):
        """Read the custom cards, packs and characters again and rebuild the matcher."""
        settings = self.engine.settings
        self.layers, cards, matcher, found = assemble(self.data, self.user_data, settings.mode)
        self.holders = found.holders
        settings.party = found.ids
        settings.identified = self.own_identified | found.identified
        self.engine.reload(cards, matcher, self.clock())
        self.reasons = {}
        self._pictures = {}
        self.set_layout(self.appearance.layout)

    def _identify_action(self, card):
        """A player can mark a magic item identified on their own copy."""
        settings = self.engine.settings
        if settings.mode != views.PLAYER or card["category"] != "magic_item" or card["id"] in settings.identified:
            return None
        return "Mark identified", lambda: self.identify(card["id"])

    def identify(self, identifier):
        """Marked by hand, so it is saved and stays when packs or characters change."""
        self.own_identified.add(identifier)
        self.engine.settings.identified.add(identifier)
        self.save()
        self.refresh()

    def _set_audio(self, source, on):
        if self.audio:
            self.audio.start(source) if on else self.audio.stop(source)
        if self.view:
            self.refresh()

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
        self.mode_button.setToolTip(f"{note}. Click to switch between DM and player mode.")
        muted = self.engine.settings.muted
        self.mute_button.setChecked(muted)
        self.mute_button.setText("Muted" if muted else "Mute")
        self.view.refresh()

    def show_history(self, anchor):
        menu = QMenu(self)
        for ids in self.engine.history[:15]:
            title = presenter.tab_title(self.engine.cards, ids)
            menu.addAction(title, lambda ids=ids: self.open_ids(ids))
        menu.exec(anchor.mapToGlobal(anchor.rect().topLeft()))

    def about_text(self):
        notices = paths.RESOURCES / "THIRD_PARTY_NOTICES.txt"
        where = f"Licenses of the included libraries: {notices}" if notices.is_file() else (
            "Licenses of the libraries are listed by the build; see packaging in the source code.")
        return (
            "Mutterquill · GPL-3.0-or-later\nSource: https://github.com/Oveduumnakal/Mutterquill\n"
            f"There is no warranty.\n\n{ATTRIBUTION}\n\n{where}")

    def _about(self):
        QMessageBox.about(self, "About Mutterquill", self.about_text())

    def closeEvent(self, event):
        self.save()
        if self.audio:
            self.audio.close()
        super().closeEvent(event)

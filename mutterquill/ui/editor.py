"""The card editor window. It edits a copy; the caller saves what card() returns."""

import dataclasses

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QCompleter, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)

from mutterquill import editing, views
from mutterquill.custom import CustomCard, CardError, FACT_TEMPLATES
from mutterquill.ui.markdown_edit import MarkdownEditor
from mutterquill.ui.settings_dialog import combo
from mutterquill.ui.widgets import button, label

TYPE_NAMES = {"spell": "Spell", "monster": "Monster", "item": "Item", "rule": "Rule", "npc": "NPC", "note": "Note"}
VISIBILITY_NAMES = {"everyone": "Everyone", "dm": "DM only", "private": "Private (stays on this machine)"}
DELETE = 2


def _split(text):
    return [part.strip() for part in text.split(",") if part.strip()]


class EditorDialog(QDialog):
    """names maps card id to name, for see-also links. try_sentence(card, text) fills the test box.
    attach(path) stores a picture and returns its name.
    """

    def __init__(self, card, mode, names, try_sentence, attach, existing=False, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit card" if existing else "New card")
        self.resize(1040, 700)
        self._card = card
        self._mode = mode
        self._names = names
        self._try = try_sentence
        self._attach = attach
        self._image = card.image
        self._overrides = card.overrides
        outer = QVBoxLayout(self)
        columns = QHBoxLayout()
        outer.addLayout(columns, 1)

        left = QWidget()
        form = QFormLayout(left)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(left)
        columns.addWidget(scroll, 2)

        self.title = QLineEdit(card.title)
        form.addRow("Title", self.title)
        self.type = combo(TYPE_NAMES, card.type)
        self.type.currentIndexChanged.connect(self._fill_facts)
        form.addRow("Card type", self.type)
        self.triggers = QLineEdit(", ".join(card.triggers))
        self.triggers.setPlaceholderText("Words that call this card, separated by commas")
        form.addRow("Triggers", self.triggers)
        names_allowed = dict(VISIBILITY_NAMES)
        if mode == views.PLAYER:
            names_allowed.pop("dm")
        self.visibility = combo(names_allowed, card.visibility)
        form.addRow("Who sees it", self.visibility)
        self.always_auto = QCheckBox("Always pop up when a trigger is heard")
        self.always_auto.setChecked(card.always_auto)
        form.addRow("", self.always_auto)

        self.suppress = QCheckBox("Hide the original completely")
        self.suppress.setChecked(card.suppress_base)
        self.override_label = label("", "muted")
        self.stop_override = button("Stop replacing it", self._clear_override)
        form.addRow("Replaces", self.override_label)
        form.addRow("", self.suppress)
        form.addRow("", self.stop_override)
        self._show_override()

        self._facts_holder = QWidget()
        self._facts_form = QFormLayout(self._facts_holder)
        self._facts_form.setContentsMargins(0, 0, 0, 0)
        self.facts = {}
        form.addRow(self._facts_holder)
        self._fill_facts()

        self.links = QListWidget()
        self.links.setMaximumHeight(80)
        for identifier in card.see_also:
            self._add_link_item(identifier)
        form.addRow("See also", self.links)
        self.link_search = QLineEdit()
        self.link_search.setPlaceholderText("Search a card to link")
        completer = QCompleter(sorted(set(names.values())), self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.activated.connect(self.add_link)
        self.link_search.setCompleter(completer)
        self.link_search.returnPressed.connect(lambda: self.add_link(self.link_search.text()))
        form.addRow("", self.link_search)
        form.addRow("", button("Remove the selected link", self.remove_link))

        self.image_label = label("", "muted")
        picture = QHBoxLayout()
        picture.addWidget(button("Attach…", self._choose_image))
        picture.addWidget(button("Remove", lambda: self.set_image("")))
        form.addRow("Picture", self.image_label)
        form.addRow("", picture)
        self.set_image(card.image)

        right = QVBoxLayout()
        columns.addLayout(right, 3)
        tabs = QTabWidget()
        self.body = MarkdownEditor(card.body)
        tabs.addTab(self.body, "Card text")
        self.dm_notes = MarkdownEditor(card.dm_notes)
        if mode == views.DM:
            tabs.addTab(self.dm_notes, "DM notes")
        right.addWidget(tabs, 1)
        test = QHBoxLayout()
        self.sentence = QLineEdit()
        self.sentence.setPlaceholderText("Test box: type a sentence to see which cards would fire")
        self.sentence.returnPressed.connect(self.run_test)
        test.addWidget(self.sentence, 1)
        test.addWidget(button("Test", self.run_test))
        right.addLayout(test)
        self.result = label("", "muted")
        right.addWidget(self.result)

        bottom = QHBoxLayout()
        if existing:
            bottom.addWidget(button("Delete card", self._confirm_delete))
        bottom.addStretch()
        bottom.addWidget(button("Cancel", self.reject))
        bottom.addWidget(button("Save", self._save))
        outer.addLayout(bottom)
        for made in self.findChildren(QPushButton):
            made.setAutoDefault(False)

    def _show_override(self):
        replacing = bool(self._overrides)
        self.override_label.setText(self._names.get(self._overrides, self._overrides) if replacing else "Nothing")
        self.suppress.setVisible(replacing)
        self.stop_override.setVisible(replacing)

    def _clear_override(self):
        self._overrides = ""
        self.suppress.setChecked(False)
        self._show_override()

    def _fill_facts(self):
        """Keep typed values, and offer the fields of the chosen type."""
        typed = {name: box.text() for name, box in self.facts.items()} or dict(self._card.facts)
        card_type = self.type.currentData()
        names = [name for name in FACT_TEMPLATES[card_type]] + [name for name, value in typed.items() if value]
        probe = dataclasses.replace(self._card, type=card_type, facts={name: "" for name in names})
        while self._facts_form.rowCount():
            self._facts_form.removeRow(0)
        self.facts = {}
        for name in editing.visible_facts(probe, self._mode):
            box = QLineEdit(typed.get(name, ""))
            self.facts[name] = box
            self._facts_form.addRow(name, box)

    def _add_link_item(self, identifier):
        item = QListWidgetItem(self._names.get(identifier, identifier))
        item.setData(Qt.UserRole, identifier)
        self.links.addItem(item)

    def add_link(self, name):
        wanted = name.strip().lower()
        present = {self.links.item(row).data(Qt.UserRole) for row in range(self.links.count())}
        for identifier, known in self._names.items():
            if known.lower() == wanted and identifier not in present:
                self._add_link_item(identifier)
                self.link_search.clear()
                return

    def remove_link(self):
        row = self.links.currentRow()
        if row >= 0:
            self.links.takeItem(row)

    def set_image(self, name):
        self._image = name
        self.image_label.setText("Attached. Check you may share it before sharing a pack." if name else "None")

    def _choose_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Attach a picture", "", "Pictures (*.png *.jpg *.jpeg *.webp)")
        if path:
            self.attach_file(path)

    def attach_file(self, path):
        try:
            self.set_image(self._attach(path))
        except (OSError, ValueError) as error:
            self.result.setText(str(error))

    def card(self):
        """The edited card. Raises CardError if something is not acceptable."""
        values = dataclasses.asdict(self._card)
        values.update(
            title=self.title.text().strip(),
            type=self.type.currentData(),
            triggers=_split(self.triggers.text()),
            visibility=self.visibility.currentData(),
            always_auto=self.always_auto.isChecked(),
            overrides=self._overrides,
            suppress_base=self.suppress.isChecked() and bool(self._overrides),
            facts={name: box.text().strip() for name, box in self.facts.items() if box.text().strip()},
            see_also=[self.links.item(row).data(Qt.UserRole) for row in range(self.links.count())],
            image=self._image,
            body=self.body.text(),
            dm_notes=self.dm_notes.text(),
        )
        return CustomCard(**values)

    def run_test(self):
        try:
            self.result.setText(self._try(self.card(), self.sentence.text()))
        except CardError as error:
            self.result.setText(str(error))

    def _save(self):
        try:
            self.card()
        except CardError as error:
            self.result.setText(str(error))
            return
        self.accept()

    def _confirm_delete(self):
        question = f"Delete “{self._card.title}”? This cannot be undone."
        if QMessageBox.question(self, "Delete card", question) == QMessageBox.Yes:
            self.done(DELETE)

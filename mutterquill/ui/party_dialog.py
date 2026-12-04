"""The party screen: add characters by hand, and share them as files."""

import dataclasses

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout,
)

from mutterquill import editing, party
from mutterquill.ui.settings_dialog import combo
from mutterquill.ui.widgets import button, label

REPLACE = "replace"
KEEP_BOTH = "keep_both"


def _lines(box):
    return [line.strip() for line in box.toPlainText().split("\n") if line.strip()]


class CharacterDialog(QDialog):
    """cards is used to point out names that are not in the SRD."""

    def __init__(self, character, cards, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Character")
        self.resize(720, 600)
        self._uid = character.uid if character else ""
        self._cards = cards
        column = QVBoxLayout(self)
        form = QFormLayout()
        column.addLayout(form)
        self.name = QLineEdit(character.name if character else "")
        self.class_name = QLineEdit(character.class_name if character else "")
        self.race = QLineEdit(character.race if character else "")
        self.level = combo({number: str(number) for number in range(1, 21)}, character.level if character else 1)
        form.addRow("Name", self.name)
        form.addRow("Class", self.class_name)
        form.addRow("Level", self.level)
        form.addRow("Race", self.race)
        row = QHBoxLayout()
        self.lists = {}
        for kind, title in (("spells", "Spells"), ("features", "Features and feats"), ("equipment", "Equipment")):
            inner = QVBoxLayout()
            inner.addWidget(label(f"{title}, one per line", "muted"))
            box = QPlainTextEdit("\n".join(getattr(character, kind) if character else []))
            box.textChanged.connect(self.check_names)
            inner.addWidget(box)
            row.addLayout(inner)
            self.lists[kind] = box
        column.addLayout(row, 1)
        self.unknown = label("", "muted")
        column.addWidget(self.unknown)
        self.mine = QCheckBox("This is my own character (its magic items count as identified)")
        self.mine.setChecked(bool(character and character.mine))
        column.addWidget(self.mine)
        self.error = label("", "muted")
        column.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        column.addWidget(buttons)
        self.check_names()

    def character(self, taken=()):
        """Raises party.CharacterError if something is not acceptable."""
        name = self.name.text().strip()
        return party.Character(
            uid=self._uid or editing.new_uid(name, set(taken)), name=name, class_name=self.class_name.text().strip(),
            level=self.level.currentData(), race=self.race.text().strip(), mine=self.mine.isChecked(),
            **{kind: _lines(box) for kind, box in self.lists.items()},
        )

    def check_names(self):
        if len(self.lists) < 3:
            return
        probe = party.Character(uid="probe", name="probe", **{k: _lines(box) for k, box in self.lists.items()})
        missing = party.resolve([probe], self._cards).unknown.get("probe", [])
        self.unknown.setText(
            f"Not in the SRD (spells and features still count, with no rules text): {', '.join(missing)}"
            if missing else "")

    def _save(self):
        try:
            self.character()
        except party.CharacterError as error:
            self.error.setText(str(error))
            return
        self.accept()


class PartyDialog(QDialog):
    """changed is called after anything that alters the party."""

    def __init__(self, user_data, cards, changed, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Party")
        self.resize(620, 460)
        self._user_data = user_data
        self._cards = cards
        self._changed = changed
        column = QVBoxLayout(self)
        column.addWidget(label("Spells and features your party has are matched more readily, and cards say who has them."))
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda *_: self._edit_selected())
        column.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addWidget(button("Add…", lambda: self._edit(None)))
        row.addWidget(button("Edit…", self._edit_selected))
        row.addWidget(button("Remove…", self._confirm_remove))
        row.addStretch()
        row.addWidget(button("Import…", self._choose_import))
        row.addWidget(button("Export…", self._export_selected))
        row.addWidget(button("Close", self.accept))
        column.addLayout(row)
        self.status = label("", "muted")
        column.addWidget(self.status)
        for made in self.findChildren(QPushButton):
            made.setAutoDefault(False)
        self.refresh()

    def refresh(self):
        self.list.clear()
        for character in party.load_all(self._user_data):
            about = " ".join(part for part in (character.race, character.class_name, str(character.level)) if part)
            item = QListWidgetItem(f"{character.name} · {about}" + (" · mine" if character.mine else ""))
            item.setData(Qt.UserRole, character.uid)
            self.list.addItem(item)

    def selected(self):
        item = self.list.currentItem()
        if not item:
            return None
        return next((c for c in party.load_all(self._user_data) if c.uid == item.data(Qt.UserRole)), None)

    def keep(self, character):
        party.save(self._user_data, character)
        self.refresh()
        self._changed()

    def remove_character(self, uid):
        party.remove(self._user_data, uid)
        self.refresh()
        self._changed()

    def import_path(self, path, ask=None):
        """ask(existing, incoming) settles a clash with a saved character: REPLACE, KEEP_BOTH or None to cancel."""
        try:
            character = party.import_file(path)
        except (OSError, party.CharacterError) as error:
            self.status.setText(str(error))
            return False
        saved = {c.uid: c for c in party.load_all(self._user_data)}
        existing = saved.get(character.uid)
        if existing:
            choice = (ask or self.ask_clash)(existing, character)
            if choice == REPLACE:
                character = dataclasses.replace(character, mine=existing.mine)
            elif choice == KEEP_BOTH:
                character = dataclasses.replace(character, uid=editing.new_uid(character.name, set(saved)))
            else:
                self.status.setText("Import cancelled.")
                return False
        self.keep(character)
        self.status.setText(f"{character.name} was imported.")
        return True

    def ask_clash(self, existing, incoming):
        box = QMessageBox(self)
        box.setWindowTitle("Import")
        box.setText(f"You already have {existing.name}. Replace it with the imported {incoming.name}?")
        replace = box.addButton("Replace", QMessageBox.DestructiveRole)
        both = box.addButton("Keep both", QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        return {replace: REPLACE, both: KEEP_BOTH}.get(box.clickedButton())

    def _edit_selected(self):
        if self.selected():
            self._edit(self.selected())

    def _edit(self, character):
        dialog = CharacterDialog(character, self._cards, self)
        if dialog.exec() == QDialog.Accepted:
            self.keep(dialog.character({c.uid for c in party.load_all(self._user_data)}))
        dialog.deleteLater()

    def _confirm_remove(self):
        character = self.selected()
        if character and QMessageBox.question(self, "Remove", f"Remove {character.name}?") == QMessageBox.Yes:
            self.remove_character(character.uid)

    def _choose_import(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import a character", "", "Character files (*.zip)")
        if path:
            self.import_path(path)

    def _export_selected(self):
        character = self.selected()
        if not character:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export a character", f"{character.uid}-character.zip", "Character files (*.zip)")
        if path:
            self.export_path(character, path)

    def export_path(self, character, path):
        try:
            party.export_file(character, path)
        except OSError as error:
            self.status.setText(f"Could not save {character.name}: {error}")
            return False
        self.status.setText(f"{character.name} was saved to {path}.")
        return True

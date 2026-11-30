"""Screens for installing, updating, ordering and exporting packs.

Each screen has plain methods that do the work, and button handlers that only ask the questions.
"""

import pathlib

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from mutterquill import editing, library, packs, sharing, views
from mutterquill.ui.settings_dialog import combo
from mutterquill.ui.widgets import button, label

KEEP_CHOICES = {packs.LOCAL: "Keep my version", packs.NEW: "Take the new version"}
HIDDEN = "A card hidden in player mode"


def summary_text(summary, installed_version=None):
    lines = [
        f"{summary['name']} (version {summary['version']})",
        f"By {summary['author'] or 'an unnamed author'}",
        f"{summary['cards']} cards",
        f"Contains DM-only material: {'yes' if summary['has_dm_only'] else 'no'}",
        f"Contains licensed book content: {'yes' if summary['has_licensed'] else 'no'}",
        f"Contains pictures: {'yes' if summary['has_images'] else 'no'}",
    ]
    if installed_version:
        lines.append(f"You have version {installed_version} installed. This will update it.")
    return "\n".join(lines)


def _buttons(dialog, column, ok="OK"):
    box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    box.button(QDialogButtonBox.Ok).setText(ok)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    column.addWidget(box)


def _scrolling_form(column):
    holder = QWidget()
    form = QFormLayout(holder)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(holder)
    column.addWidget(area, 1)
    return form


class UpdateDialog(QDialog):
    """One choice per card the user had edited. rows come from sharing.edited_cards()."""

    def __init__(self, rows, mode, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Update pack")
        self.resize(640, 480)
        column = QVBoxLayout(self)
        column.addWidget(label("You changed these cards, and the new version changes them too."))
        bulk = QHBoxLayout()
        bulk.addWidget(button("Override all", lambda: self.set_all(packs.NEW), tip="Take the new version of every card"))
        bulk.addWidget(button("Merge changes", lambda: self.set_all(packs.MERGE),
                              tip="Take new changes to anything you did not touch, keep your edits"))
        bulk.addStretch()
        column.addLayout(bulk)
        form = _scrolling_form(column)
        self.choices = {}
        for uid, title, can_merge, hidden in rows:
            names = dict(KEEP_CHOICES)
            if can_merge:
                names[packs.MERGE] = "Merge changes"
            box = combo(names, packs.LOCAL)
            self.choices[uid] = box
            form.addRow(HIDDEN if hidden and mode == views.PLAYER else title, box)
        _buttons(self, column, "Update")

    def set_all(self, choice):
        """Cards that cannot be merged keep their current selection."""
        for box in self.choices.values():
            index = box.findData(choice)
            if index >= 0:
                box.setCurrentIndex(index)

    def result_choices(self):
        return {uid: box.currentData() for uid, box in self.choices.items()}


class FieldDialog(QDialog):
    """Asked only for fields that both sides changed."""

    def __init__(self, conflicts, titles, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Both versions changed these")
        self.resize(600, 420)
        column = QVBoxLayout(self)
        form = _scrolling_form(column)
        self.choices = {}
        for uid, field in conflicts:
            box = combo(KEEP_CHOICES, packs.LOCAL)
            self.choices[(uid, field)] = box
            form.addRow(f"{titles.get(uid, uid)}: {field.replace('_', ' ')}", box)
        _buttons(self, column, "Update")

    def result_choices(self):
        return {key: box.currentData() for key, box in self.choices.items()}


class ExportDialog(QDialog):
    """Export either the user's own cards (pack None) or an installed pack.

    In player mode, DM-only cards are not listed and the full export is not offered.
    """

    def __init__(self, user_data, mode, pack=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export pack")
        self.resize(640, 600)
        self._user_data = user_data
        self._pack = pack
        self.report_text = ""
        column = QVBoxLayout(self)
        form = QFormLayout()
        column.addLayout(form)
        manifest = pack.manifest if pack else None
        self.name = QLineEdit(manifest.name if manifest else "My campaign")
        self.author = QLineEdit(manifest.author if manifest else "")
        self.version = QLineEdit(manifest.version if manifest else "1")
        form.addRow("Pack name", self.name)
        form.addRow("Author", self.author)
        form.addRow("Version", self.version)
        column.addWidget(label("Raise the version when you share a newer copy, so it updates the old one.", "muted"))

        cards = pack.cards if pack else {card.uid: card for card in library.load_cards(
            pathlib.Path(user_data) / "cards")}
        shown = {uid: card for uid, card in cards.items() if mode == views.DM or card.visibility != "dm"}
        self.cards = QListWidget()
        self.unlocks = QListWidget()
        for uid, card in sorted(shown.items(), key=lambda item: item[1].title.lower()):
            self._add(self.cards, uid, card.title, True)
            if card.type == "item":
                unlocked = bool(manifest and uid in manifest.identified)
                self._add(self.unlocks, uid, card.title, unlocked)
        column.addWidget(label("Cards to include"))
        column.addWidget(self.cards, 2)
        if self.unlocks.count():
            column.addWidget(label("Items players receive already identified"))
            column.addWidget(self.unlocks, 1)

        self.full = QCheckBox("Export full: include DM-only cards and DM notes (for backups or a co-DM)")
        self.full.setVisible(mode == views.DM)
        self.private = QCheckBox("Include private cards")
        self.licensed = QCheckBox("Include licensed book content")
        column.addWidget(self.full)
        column.addWidget(self.private)
        column.addWidget(self.licensed)
        self.private.setVisible(False)
        self.full.toggled.connect(lambda on: (self.private.setVisible(on), on or self.private.setChecked(False)))
        _buttons(self, column, "Export…")

    @staticmethod
    def _add(widget, uid, title, checked):
        item = QListWidgetItem(title)
        item.setData(Qt.UserRole, uid)
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
        item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        widget.addItem(item)

    @staticmethod
    def _checked(widget):
        return [
            widget.item(row).data(Qt.UserRole) for row in range(widget.count())
            if widget.item(row).checkState() == Qt.Checked
        ]

    def build(self):
        """(pack to write, report). Raises PackError if the details are not acceptable."""
        chosen = set(self._checked(self.cards))
        unlocks = [uid for uid in self._checked(self.unlocks) if uid in chosen]
        if not chosen:
            raise packs.PackError("Choose at least one card.")
        pack_id = self._pack.manifest.id if self._pack else editing.new_uid(self.name.text(), {library.PERSONAL})
        manifest = sharing.personal_manifest(
            pack_id, self.name.text(), self.author.text(), self.version.text(), unlocks)
        if self._pack:
            source = packs.Pack(manifest, {uid: card for uid, card in self._pack.cards.items() if uid in chosen},
                                self._pack.media)
        else:
            source = sharing.build_pack(self._user_data, manifest, chosen)
        return packs.export(
            source, full=self.full.isChecked(), confirm_private=self.private.isChecked(),
            confirm_licensed=self.licensed.isChecked(),
        )

    def write(self, path):
        pack, report = self.build()
        packs.write_pack(pack, path)
        lines = [f"Saved {len(pack.cards)} cards to {path}."]
        if report.left_out:
            reasons = list(report.left_out.values())
            lines.append("Left out: " + ", ".join(
                f"{reasons.count(reason)} {reason}" for reason in sorted(set(reasons))))
        self.report_text = "\n".join(lines + report.warnings)
        return pack


class PacksDialog(QDialog):
    """The pack list. changed is called after anything that alters the cards."""

    def __init__(self, user_data, mode, changed, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Packs")
        self.resize(720, 520)
        self._user_data = pathlib.Path(user_data)
        self._mode = mode
        self._changed = changed
        column = QVBoxLayout(self)
        column.addWidget(label("Your own cards win first, then packs from the top of this list down, then the SRD."))
        self.list = QListWidget()
        self.list.itemChanged.connect(self._toggled)
        column.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addWidget(button("Move up", lambda: self.move_selected(-1)))
        row.addWidget(button("Move down", lambda: self.move_selected(1)))
        row.addStretch()
        row.addWidget(button("Export this pack…", self._export_selected))
        row.addWidget(button("Remove…", self._confirm_remove))
        column.addLayout(row)
        bottom = QHBoxLayout()
        bottom.addWidget(button("Install or update…", self._choose_file))
        bottom.addWidget(button("Export my cards…", lambda: self._export(None)))
        bottom.addStretch()
        bottom.addWidget(button("Close", self.accept))
        column.addLayout(bottom)
        self.status = label("", "muted")
        column.addWidget(self.status)
        for made in self.findChildren(QPushButton):
            made.setAutoDefault(False)
        self.refresh()

    def refresh(self, keep=None):
        self.list.blockSignals(True)
        self.list.clear()
        for row in sharing.installed(self._user_data):
            text = f"{row['name']} · version {row['version']} · {row['cards']} cards"
            item = QListWidgetItem(text + (f" · by {row['author']}" if row["author"] else ""))
            item.setData(Qt.UserRole, row["id"])
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if row["enabled"] else Qt.Unchecked)
            self.list.addItem(item)
            if row["id"] == keep:
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)

    def selected(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _toggled(self, item):
        sharing.set_enabled(self._user_data, item.data(Qt.UserRole), item.checkState() == Qt.Checked)
        self._changed()

    def move_selected(self, step):
        pack_id = self.selected()
        if pack_id:
            sharing.move(self._user_data, pack_id, step)
            self.refresh(keep=pack_id)
            self._changed()

    def remove_pack(self, pack_id):
        sharing.remove(self._user_data, pack_id)
        self.refresh()
        self._changed()

    def _confirm_remove(self):
        pack_id = self.selected()
        question = "Remove this pack? Any changes you made to its cards are lost."
        if pack_id and QMessageBox.question(self, "Remove pack", question) == QMessageBox.Yes:
            self.remove_pack(pack_id)

    def _choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a pack", "", "Packs (*.zip)")
        if path:
            self.open_pack(path, self._confirm, self._ask_cards, self._ask_fields)

    def open_pack(self, path, confirm, ask_cards, ask_fields):
        """Install or update from a file. Each callback returns None or False to cancel.

        confirm(text) -> bool; ask_cards(rows) -> {uid: choice}; ask_fields(conflicts, titles) -> {key: choice}.
        """
        try:
            pack, have = sharing.inspect(self._user_data, path)
            if not confirm(summary_text(pack.summary(), have)):
                return False
            if have is None:
                sharing.install(self._user_data, pack)
            elif not self._update(pack, ask_cards, ask_fields):
                return False
        except (OSError, packs.PackError) as error:
            self.status.setText(str(error))
            return False
        self.refresh(keep=pack.manifest.id)
        self.status.setText(f"{pack.manifest.name} is ready.")
        self._changed()
        return True

    def _update(self, pack, ask_cards, ask_fields):
        rows = sharing.edited_cards(self._user_data, pack)
        choices = ask_cards(rows) if rows else {}
        if choices is None:
            return False
        field_choices = {}
        while True:
            try:
                sharing.update(self._user_data, pack, choices, field_choices)
                return True
            except packs.NeedsDecision as needed:
                fields = [conflict for conflict in needed.conflicts if conflict[1]]
                if not fields:
                    raise
                titles = {uid: title for uid, title, _, _ in rows}
                answers = ask_fields(fields, titles)
                if answers is None:
                    return False
                field_choices.update(answers)

    def _confirm(self, text):
        return QMessageBox.question(self, "Install this pack?", text) == QMessageBox.Yes

    def _ask_cards(self, rows):
        dialog = UpdateDialog(rows, self._mode, self)
        answer = dialog.result_choices() if dialog.exec() == QDialog.Accepted else None
        dialog.deleteLater()
        return answer

    def _ask_fields(self, conflicts, titles):
        dialog = FieldDialog(conflicts, titles, self)
        answer = dialog.result_choices() if dialog.exec() == QDialog.Accepted else None
        dialog.deleteLater()
        return answer

    def _export_selected(self):
        pack_id = self.selected()
        if pack_id:
            self._export(sharing.load_for_export(self._user_data, pack_id))

    def _export(self, pack):
        dialog = ExportDialog(self._user_data, self._mode, pack, self)
        self._run_export(dialog)
        dialog.deleteLater()

    def _run_export(self, dialog):
        while dialog.exec() == QDialog.Accepted:
            if dialog.licensed.isChecked():
                if QMessageBox.warning(self, "Copyright", packs.COPYRIGHT_WARNING,
                                       QMessageBox.Ok | QMessageBox.Cancel) != QMessageBox.Ok:
                    continue
            if dialog.private.isChecked():
                if QMessageBox.question(self, "Private cards", "Send your private cards in this file?") \
                        != QMessageBox.Yes:
                    continue
            suggested = f"{editing.new_uid(dialog.name.text(), set())}-{dialog.version.text()}.zip"
            path, _ = QFileDialog.getSaveFileName(self, "Save the pack", suggested, "Packs (*.zip)")
            if not path:
                return
            try:
                dialog.write(path)
            except (OSError, packs.PackError) as error:
                QMessageBox.warning(self, "Export failed", str(error))
                continue
            QMessageBox.information(self, "Pack saved", dialog.report_text)
            return

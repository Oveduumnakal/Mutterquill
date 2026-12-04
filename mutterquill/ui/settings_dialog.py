"""The settings window. Nothing changes until OK is pressed."""

import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout, QHBoxLayout, QLineEdit, QListWidget,
    QListWidgetItem, QSlider, QVBoxLayout, QWidget,
)

from mutterquill import engine
from mutterquill.matcher import CATEGORY_ORDER
from mutterquill.ui.presenter import CATEGORY_NAMES
from mutterquill.ui.widgets import button, label

THEME_NAMES = {"dark": "Dark", "light": "Light", "high_contrast": "High contrast", "colorblind": "Colorblind safe"}
FOCUS_NAMES = {
    engine.TAKE_AFTER_DELAY: "Take focus after 20 seconds",
    engine.TAKE_UNLESS_PINNED: "Take focus unless one is pinned",
    engine.FLASH: "Wait as a flashing tab",
}


def combo(names, current):
    made = QComboBox()
    for value, text in names.items():
        made.addItem(text, value)
    made.setCurrentIndex(made.findData(current))
    return made


def _number(current, choices, suffix=""):
    """A list of choices that also offers the current value, if it is not one of them."""
    values = sorted({*choices, int(current)})
    return combo({value: f"{value}{suffix}" for value in values}, int(current))


class SettingsDialog(QDialog):
    """cards maps id to card, for naming the ignored ones. mute_command is shown for a desktop shortcut."""

    setup_requested = Signal()
    update_requested = Signal()

    def __init__(self, settings, appearance, cards, mute_command="", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(640)
        self._settings = settings
        self._appearance = appearance
        column = QVBoxLayout(self)
        form = QFormLayout()
        column.addLayout(form)

        self.theme = combo(THEME_NAMES, appearance.theme)
        form.addRow("Theme", self.theme)
        self.text_scale = QSlider(Qt.Horizontal)
        self.text_scale.setRange(80, 160)
        self.text_scale.setValue(appearance.text_scale)
        size = label(f"{appearance.text_scale}%", wrap=False)
        self.text_scale.valueChanged.connect(lambda value: size.setText(f"{value}%"))
        row = QHBoxLayout()
        row.addWidget(self.text_scale)
        row.addWidget(size)
        form.addRow("Text size", row)
        self.on_top = QCheckBox("Keep the window above other windows")
        self.on_top.setChecked(appearance.on_top)
        form.addRow("", self.on_top)

        self.focus_rule = combo(FOCUS_NAMES, settings.focus_rule)
        form.addRow("New cards", self.focus_rule)
        self.max_open = _number(settings.max_open, range(1, 13))
        form.addRow("Cards open at once", self.max_open)
        self.tray_shown = _number(settings.tray_shown, (4, 6, 8, 12, 20, 30))
        form.addRow("Suggestions shown", self.tray_shown)
        self.cooldown = _number(settings.cooldown, (0, 30, 60, 120, 300, 600), " seconds")
        form.addRow("Wait before a card pops again", self.cooldown)

        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        self.categories = {}
        for index, category in enumerate(CATEGORY_ORDER):
            box = QCheckBox(CATEGORY_NAMES[category])
            box.setChecked(category in settings.categories)
            self.categories[category] = box
            grid.addWidget(box, index // 4, index % 4)
        form.addRow("Card types", holder)

        self.ignored = QListWidget()
        self.ignored.setMaximumHeight(90)
        for identifier in sorted(settings.ignored):
            card = cards.get(identifier)
            item = QListWidgetItem(card["name"] if card else identifier)
            item.setData(Qt.UserRole, identifier)
            self.ignored.addItem(item)
        form.addRow("Ignored cards", self.ignored)
        form.addRow("", button("Stop ignoring the selected card", self.restore_selected))

        if mute_command:
            command = QLineEdit(mute_command)
            command.setReadOnly(True)
            command.setCursorPosition(0)
            where = "Windows" if sys.platform == "win32" else "your desktop's keyboard settings"
            shortcut = QHBoxLayout()
            shortcut.addWidget(command)
            shortcut.addWidget(button("Copy", lambda: QApplication.clipboard().setText(mute_command)))
            form.addRow("Mute shortcut", shortcut)
            form.addRow("", label(f"To mute from any window, bind this command in {where}.", "muted"))

        form.addRow("Speech", button("Run setup again…", self._run_setup))
        self.check_updates = QCheckBox("Check for updates when Mutterquill starts")
        self.check_updates.setChecked(appearance.check_updates)
        form.addRow("Updates", self.check_updates)
        form.addRow("", button("Check now", self._check_now))

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        column.addWidget(buttons)

    def _run_setup(self):
        """Close without applying, then open setup."""
        self.reject()
        self.setup_requested.emit()

    def _check_now(self):
        """Keep the changes made so far, then check."""
        self.accept()
        self.update_requested.emit()

    def restore_selected(self):
        row = self.ignored.currentRow()
        if row >= 0:
            self.ignored.takeItem(row)

    def apply(self):
        """Copy the choices into the Settings and Appearance objects."""
        self._appearance.theme = self.theme.currentData()
        self._appearance.text_scale = self.text_scale.value()
        self._appearance.on_top = self.on_top.isChecked()
        self._appearance.check_updates = self.check_updates.isChecked()
        self._settings.focus_rule = self.focus_rule.currentData()
        self._settings.max_open = self.max_open.currentData()
        self._settings.tray_shown = self.tray_shown.currentData()
        self._settings.cooldown = self.cooldown.currentData()
        self._settings.categories = {name for name, box in self.categories.items() if box.isChecked()}
        self._settings.ignored = {
            self.ignored.item(row).data(Qt.UserRole) for row in range(self.ignored.count())
        }

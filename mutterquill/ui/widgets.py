"""The card, the suggestion chip and the audio toggle."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from mutterquill.ui.presenter import compact_content
from mutterquill.ui.theme import BADGE_KINDS

FACT_COLUMNS = 3
PREVIEW_CHARACTERS = 420


def label(text, name="", markdown=False, wrap=True):
    """A label that never treats plain card data as rich text."""
    made = QLabel()
    made.setTextFormat(Qt.MarkdownText if markdown else Qt.PlainText)
    made.setText(text)
    made.setWordWrap(wrap)
    made.setTextInteractionFlags(Qt.TextSelectableByMouse)
    if name:
        made.setObjectName(name)
    return made


def button(text, clicked, name="", tip=""):
    made = QPushButton(text.replace("&", "&&"))
    made.setCursor(Qt.PointingHandCursor)
    made.clicked.connect(lambda *_: clicked())
    if name:
        made.setObjectName(name)
    if tip:
        made.setToolTip(tip)
        made.setAccessibleName(tip)
    return made


def _facts(items, value_name, columns=FACT_COLUMNS):
    holder = QWidget()
    grid = QGridLayout(holder)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(18)
    for index, (name, value) in enumerate(items):
        cell = QVBoxLayout()
        cell.setSpacing(2)
        cell.addWidget(label(name.upper(), "factName"))
        cell.addWidget(label(value, value_name))
        cell.addStretch()
        grid.addLayout(cell, index // columns, index % columns)
    for column in range(columns):
        grid.setColumnStretch(column, 1)
    return holder


def _add_picture(column, data):
    pixmap = QPixmap()
    if not pixmap.loadFromData(data):
        return
    shown = QLabel()
    shown.setPixmap(pixmap.scaled(360, 240, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    shown.setAccessibleName("Card picture")
    column.addWidget(shown, alignment=Qt.AlignLeft)


class CardWidget(QFrame):
    """One card. links is [(id, name)]; follow(id) is called when one is clicked."""

    def __init__(self, model, note="", links=(), follow=None, action=None, columns=FACT_COLUMNS, expanded=False,
                 remember=None, picture=None):
        super().__init__()
        self.setObjectName("card")
        self._model = model
        self._remember = remember
        column = QVBoxLayout(self)
        column.setContentsMargins(24, 20, 24, 20)
        column.setSpacing(14)

        tag = label(model["badge"], wrap=False)
        tag.setProperty("badge", model["category"] if model["category"] in BADGE_KINDS else "other")
        column.addWidget(tag, alignment=Qt.AlignLeft)
        column.addWidget(label(model["name"], "title"))
        if model.get("party"):
            column.addWidget(label(model["party"], "heading"))
        if model["subtitle"]:
            column.addWidget(label(model["subtitle"], "muted"))
        if picture:
            _add_picture(column, picture)
        if model["facts"]:
            column.addWidget(_facts(model["facts"], "factValue", columns))
        if model["highlights"]:
            strip = QFrame()
            strip.setObjectName("highlights")
            inner = QVBoxLayout(strip)
            inner.addWidget(_facts(model["highlights"], "big", columns))
            column.addWidget(strip)

        self._body = QVBoxLayout()
        self._body.setSpacing(8)
        column.addLayout(self._body)
        text_length = sum(len(text) for _, text in model["body"])
        long_text = text_length > PREVIEW_CHARACTERS
        self._expanded = expanded or not long_text
        self._toggle = None
        if long_text:
            self._toggle = button("Show less" if self._expanded else "Show full text", self.toggle, "link")
            column.addWidget(self._toggle, alignment=Qt.AlignLeft)
        self._fill_body()
        if note:
            column.addWidget(label(note, "muted"))
        if action:
            column.addWidget(button(*action), alignment=Qt.AlignLeft)

        if links:
            row = QGridLayout()
            row.addWidget(label("See also", "muted", wrap=False), 0, 0)
            for index, (identifier, name) in enumerate(links[:8]):
                chip = button(name, lambda target=identifier: follow(target), "chip")
                row.addWidget(chip, index // columns, index % columns + 1)
            row.setColumnStretch(columns + 1, 1)
            column.addLayout(row)
        column.addWidget(label(model["footer"], "muted"))

    def toggle(self):
        self._expanded = not self._expanded
        self._toggle.setText("Show less" if self._expanded else "Show full text")
        if self._remember:
            self._remember(self._expanded)
        self._fill_body()

    def _fill_body(self):
        while self._body.count():
            self._body.takeAt(0).widget().deleteLater()
        parts = self._model["body"]
        if not self._expanded and parts:
            heading, text = parts[0]
            if len(text) > PREVIEW_CHARACTERS:
                text = text[:PREVIEW_CHARACTERS].rsplit(" ", 1)[0] + " …"
            parts = [(heading, text)]
        for heading, text in parts:
            if heading:
                self._body.addWidget(label(heading, "heading"))
            self._body.addWidget(label(text, "body", markdown=True))


class CompactCard(QFrame):
    """A small card for the overlay: the name and the few things needed at a glance."""

    def __init__(self, model, note, focused, pinned, open_full, pin, dismiss):
        super().__init__()
        self.setObjectName("card")
        self.setProperty("focused", focused)
        column = QVBoxLayout(self)
        column.setContentsMargins(12, 8, 12, 8)
        column.setSpacing(6)
        tag = label(model["badge"], wrap=False)
        tag.setProperty("badge", model["category"] if model["category"] in BADGE_KINDS else "other")
        column.addWidget(tag, alignment=Qt.AlignLeft)
        column.addWidget(label(model["name"], "big"))
        if model.get("party"):
            column.addWidget(label(model["party"], "muted"))
        facts, text = compact_content(model)
        if facts:
            column.addWidget(_facts(facts, "factValue", 2))
        if text:
            column.addWidget(label(text, "body", markdown=True))
        if note:
            column.addWidget(label(note, "muted"))
        row = QHBoxLayout()
        row.addWidget(button("Open", open_full, tip=f"Open {model['name']} in the full window"))
        row.addStretch()
        row.addWidget(button("Unpin" if pinned else "Pin", pin))
        row.addWidget(button("×", dismiss, tip=f"Dismiss {model['name']}"))
        column.addLayout(row)


class SuggestionChip(QFrame):
    """A term that was heard but not shown yet."""

    def __init__(self, title, detail, open_it, dismiss):
        super().__init__()
        self.setObjectName("suggestion")
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 8, 8)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(label(title, "heading"))
        words.addWidget(label(detail, "muted"))
        row.addLayout(words, 1)
        row.addWidget(button("Open", open_it))
        row.addWidget(button("×", dismiss, tip=f"Dismiss {title}"))


class AudioToggle(QWidget):
    """An on/off button for one audio source with a level meter under it."""

    toggled = Signal(bool)

    def __init__(self, name):
        super().__init__()
        self._name = name
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        self.button = QPushButton()
        self.button.setCheckable(True)
        self.button.toggled.connect(self._changed)
        self.meter = QProgressBar()
        self.meter.setRange(0, 100)
        self.meter.setTextVisible(False)
        column.addWidget(self.button)
        column.addWidget(self.meter)
        self._changed(False)

    def _changed(self, on):
        self.button.setText(f"{self._name}: {'On' if on else 'Off'}")
        if not on:
            self.meter.setValue(0)
        self.toggled.emit(on)

    def set_level(self, level):
        self.meter.setValue(min(100, int(level * 700)))

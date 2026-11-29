"""The card, the suggestion chip and the audio toggle."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from mutterquill.ui.theme import BADGES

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


def _facts(items, value_name):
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
        grid.addLayout(cell, index // FACT_COLUMNS, index % FACT_COLUMNS)
    for column in range(FACT_COLUMNS):
        grid.setColumnStretch(column, 1)
    return holder


class CardWidget(QFrame):
    """One card. links is [(id, name)]; follow(id) is called when one is clicked."""

    def __init__(self, model, note="", links=(), follow=None, action=None):
        super().__init__()
        self.setObjectName("card")
        self._model = model
        column = QVBoxLayout(self)
        column.setContentsMargins(24, 20, 24, 20)
        column.setSpacing(14)

        background, color = BADGES.get(model["category"], BADGES["other"])
        tag = label(model["badge"], wrap=False)
        tag.setStyleSheet(
            f"background: {background}; color: {color}; border-radius: 6px; padding: 3px 8px;"
            "font-size: 11px; font-weight: 700;"
        )
        column.addWidget(tag, alignment=Qt.AlignLeft)
        column.addWidget(label(model["name"], "title"))
        if model["subtitle"]:
            column.addWidget(label(model["subtitle"], "muted"))
        if model["facts"]:
            column.addWidget(_facts(model["facts"], "factValue"))
        if model["highlights"]:
            strip = QFrame()
            strip.setObjectName("highlights")
            inner = QVBoxLayout(strip)
            inner.addWidget(_facts(model["highlights"], "big"))
            column.addWidget(strip)

        self._body = QVBoxLayout()
        self._body.setSpacing(8)
        column.addLayout(self._body)
        text_length = sum(len(text) for _, text in model["body"])
        self._expanded = text_length <= PREVIEW_CHARACTERS
        self._toggle = None
        if not self._expanded:
            self._toggle = button("Show full text", self.toggle, "link")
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
                row.addWidget(chip, index // 4, index % 4 + 1)
            row.setColumnStretch(5, 1)
            column.addLayout(row)
        column.addWidget(label(model["footer"], "muted"))

    def toggle(self):
        self._expanded = not self._expanded
        self._toggle.setText("Show less" if self._expanded else "Show full text")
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

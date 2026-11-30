"""A text box with a formatted view and a Markdown view. The Markdown is what gets saved.

The saved text is only rewritten when the formatted view was actually changed, so looking at a card never
reflows it.
"""

from PySide6.QtGui import QFont, QTextCharFormat, QTextCursor, QTextListFormat
from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit, QStackedWidget, QTextEdit, QVBoxLayout, QWidget

from mutterquill.ui.widgets import button


class MarkdownEditor(QWidget):
    """Toolbar offers only what Markdown can express: bold, italic, lists and headings."""

    def __init__(self, text=""):
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        for name, action in (("Bold", self.bold), ("Italic", self.italic), ("List", self.bullet_list),
                             ("Heading", self.heading)):
            bar.addWidget(button(name, action))
        bar.addStretch()
        self.view_button = button("Markdown view", self.switch_view)
        bar.addWidget(self.view_button)
        column.addLayout(bar)
        self.rich = QTextEdit()
        self.rich.setAcceptRichText(False)
        self.plain = QPlainTextEdit()
        self.stack = QStackedWidget()
        self.stack.addWidget(self.rich)
        self.stack.addWidget(self.plain)
        column.addWidget(self.stack, 1)
        self.set_text(text)

    def set_text(self, text):
        self._source = text
        self.rich.setMarkdown(text)
        self.rich.document().setModified(False)
        self.plain.setPlainText(text)

    def in_markdown_view(self):
        return self.stack.currentWidget() is self.plain

    def text(self):
        if self.in_markdown_view():
            return self.plain.toPlainText().strip()
        if self.rich.document().isModified():
            return self.rich.toMarkdown().strip()
        return self._source.strip()

    def switch_view(self):
        text = self.text()
        showing_markdown = not self.in_markdown_view()
        self.set_text(text)
        self.stack.setCurrentWidget(self.plain if showing_markdown else self.rich)
        self.view_button.setText("Formatted view" if showing_markdown else "Markdown view")

    def _wrap(self, mark):
        cursor = self.plain.textCursor()
        cursor.insertText(f"{mark}{cursor.selectedText()}{mark}")

    def _line_start(self, mark):
        cursor = self.plain.textCursor()
        cursor.movePosition(QTextCursor.StartOfBlock)
        cursor.insertText(mark)

    def bold(self):
        if self.in_markdown_view():
            self._wrap("**")
            return
        look = QTextCharFormat()
        heavy = self.rich.fontWeight() < QFont.Bold
        look.setFontWeight(QFont.Bold if heavy else QFont.Normal)
        self.rich.mergeCurrentCharFormat(look)

    def italic(self):
        if self.in_markdown_view():
            self._wrap("*")
            return
        look = QTextCharFormat()
        look.setFontItalic(not self.rich.fontItalic())
        self.rich.mergeCurrentCharFormat(look)

    def bullet_list(self):
        if self.in_markdown_view():
            self._line_start("- ")
            return
        self.rich.textCursor().createList(QTextListFormat.ListDisc)

    def heading(self):
        if self.in_markdown_view():
            self._line_start("### ")
            return
        cursor = self.rich.textCursor()
        block = cursor.blockFormat()
        level = 0 if block.headingLevel() else 3
        block.setHeadingLevel(level)
        cursor.setBlockFormat(block)
        look = QTextCharFormat()
        look.setFontWeight(QFont.Bold if level else QFont.Normal)
        cursor.select(QTextCursor.BlockUnderCursor)
        cursor.mergeCharFormat(look)

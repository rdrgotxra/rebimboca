"""Edit Python and select complete top-level statements."""

import ast
from textwrap import dedent

from pygments.lexers.python import PythonLexer
from pygments.token import Comment, Keyword, Name, Number, String
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCursor
from PySide6.QtWidgets import QPlainTextEdit


class _PythonHighlighter(QSyntaxHighlighter):
    def __init__(self, document, dark):
        super().__init__(document)
        self.lexer = PythonLexer()
        self.colors = {
            Comment: QColor("#98a0a9" if dark else "#65716c"),
            Keyword: QColor("#c3a2ef" if dark else "#743b9b"),
            Name.Builtin: QColor("#87c8e7" if dark else "#166186"),
            Name.Function: QColor("#87c8e7" if dark else "#166186"),
            Number: QColor("#edaf80" if dark else "#9b4816"),
            String: QColor("#9ed2a3" if dark else "#286342"),
        }

    def highlightBlock(self, text):  # noqa: N802
        # QTextDocument indexes UTF-16 units, not Python code points.
        start = 0
        for _, kind, token in self.lexer.get_tokens_unprocessed(text):
            size = len(token.encode("utf-16-le")) // 2
            for category, color in self.colors.items():
                if kind in category:
                    self.setFormat(start, size, color)
                    break
            start += size


def _statement(source, line):
    """Find the inclusive lines of a statement, including decorators."""
    try:
        body = ast.parse(source).body
    except SyntaxError as error:
        # Ignore an unfinished draft after a complete statement.
        if not error.lineno or error.lineno <= line:
            return line, line
        prefix = source.split("\n")[: error.lineno - 1]
        try:
            body = ast.parse("\n".join(prefix)).body
        except SyntaxError:
            return line, line
    for node in body:
        decorators = getattr(node, "decorator_list", ())
        first = decorators[0].lineno if decorators else node.lineno
        if first <= line <= node.end_lineno:
            return first, node.end_lineno
    return line, line


class Editor(QPlainTextEdit):
    """A plain Python document with four-space indentation."""

    run_requested = Signal(bool)

    def __init__(self):
        super().__init__()
        self.setFrameShape(QPlainTextEdit.NoFrame)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.document().setDocumentMargin(14)
        dark = self.palette().base().color().lightness() < 128
        self._highlighter = _PythonHighlighter(self.document(), dark)

    def snippet(self):
        """Return selected code or a statement and its last line."""
        cursor = self.textCursor()
        doc = self.document()
        if cursor.hasSelection():
            first = doc.findBlock(cursor.selectionStart()).blockNumber() + 1
            last = doc.findBlock(cursor.selectionEnd() - 1).blockNumber() + 1
            code = dedent(cursor.selection().toPlainText())
        else:
            source = self.toPlainText()
            first, last = _statement(source, cursor.blockNumber() + 1)
            code = "\n".join(source.split("\n")[first - 1 : last])
        return "\n" * (first - 1) + code, last

    def advance(self, last):
        """Move past the executed lines, skipping empty separators."""
        block = self.document().findBlockByNumber(last)
        if not block.isValid():
            self.moveCursor(QTextCursor.End)
            return
        while not block.text().strip() and block.next().isValid():
            block = block.next()
        self.setTextCursor(QTextCursor(block))

    def keyPressEvent(self, event):  # noqa: N802
        cursor = self.textCursor()
        modifiers = event.modifiers() & ~Qt.KeypadModifier
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and modifiers in (
            Qt.ControlModifier,
            Qt.ShiftModifier,
        ):
            self.run_requested.emit(modifiers == Qt.ShiftModifier)
        elif event.key() == Qt.Key_Tab and not event.modifiers():
            self.insertPlainText(" " * (4 - cursor.positionInBlock() % 4))
        elif (
            event.key() in (Qt.Key_Return, Qt.Key_Enter)
            and not event.modifiers()
        ):
            cursor.movePosition(
                QTextCursor.StartOfBlock, QTextCursor.KeepAnchor
            )
            before = cursor.selectedText()
            indent = before[: len(before) - len(before.lstrip())]
            if before.rstrip().endswith((":", "(", "[", "{")):
                indent += "    "
            self.insertPlainText("\n" + indent)
        else:
            super().keyPressEvent(event)

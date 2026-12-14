"""Run editor code and interactive commands in one Python namespace."""

import ast
import sys
from code import InteractiveConsole
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import StringIO

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

import rebimboca as bim
from rebimboca._view import _viewport_factory


class _Input(QLineEdit):
    def __init__(self):
        super().__init__()
        self.setFrame(False)
        self.history = []
        self.index = 0
        self.draft = ""

    def take_command(self):
        command = self.text()
        if command.strip() and self.history[-1:] != [command]:
            self.history.append(command)
        self.index = len(self.history)
        self.clear()
        return command

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() not in (Qt.Key_Up, Qt.Key_Down):
            return super().keyPressEvent(event)
        end = len(self.history)
        if self.index == end:
            self.draft = self.text()
        step = -1 if event.key() == Qt.Key_Up else 1
        self.index = min(end, max(0, self.index + step))
        self.setText(
            self.history[self.index] if self.index < end else self.draft
        )


class Console(QWidget):
    """Pair a read-only transcript with an editable Python prompt."""

    def __init__(self, factory):
        super().__init__()
        self._factory = factory
        names = {key: getattr(bim.styles, key) for key in bim.styles.__all__}
        self.interpreter = InteractiveConsole(
            {"__name__": "__main__", "bim": bim, **names}
        )
        self.output = QPlainTextEdit(readOnly=True)
        self.output.setFrameShape(QPlainTextEdit.NoFrame)
        self.output.setMaximumBlockCount(5000)
        self.output.document().setDocumentMargin(0)
        self.output.setFocusPolicy(Qt.ClickFocus)
        self.output.document().documentLayout().documentSizeChanged.connect(
            self._fit_output
        )
        self.output.hide()
        self.prompt = QLabel(">>>")
        self.input = _Input()
        self.input.returnPressed.connect(self.submit)
        self.setFocusProxy(self.input)
        self.setAutoFillBackground(True)
        self.setBackgroundRole(QPalette.Base)
        self.prompt.setForegroundRole(QPalette.Text)
        row = QHBoxLayout()
        row.addWidget(self.prompt)
        row.addWidget(self.input)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(4)
        layout.addWidget(self.output, 1)
        layout.addLayout(row)
        layout.addStretch()

    def _fit_output(self, size):
        # QPlainTextDocumentLayout reports height in displayed lines.
        line_height = self.output.fontMetrics().height() + 1
        self.output.setMaximumHeight(int(line_height * size.height()) + 2)
        self.output.setVisible(not self.output.document().isEmpty())

    def _append(self, text):
        if not text:
            return
        self.output.appendPlainText(text.removesuffix("\n"))
        self._fit_output(self.output.document().size())

    @contextmanager
    def _execution(self):
        output = StringIO()
        with (
            _viewport_factory.set(self._factory),
            redirect_stdout(output),
            redirect_stderr(output),
        ):
            try:
                yield
            except SystemExit as error:
                print(f"SystemExit: {error}", file=sys.stderr)
                self.interpreter.resetbuffer()
            finally:
                self._append(output.getvalue())

    def submit(self):
        """Buffer incomplete statements across input lines."""
        line = self.input.take_command()
        self._append(f"{self.prompt.text()} {line}")
        with self._execution():
            self.interpreter.push(line)
        self.prompt.setText("..." if self.interpreter.buffer else ">>>")

    def execute(self, source, path, *, interactive=False):
        """Run editor code without losing unfinished REPL input."""
        filename = str(path) if path else "<studio>"
        if path:
            self.interpreter.locals["__file__"] = filename
        with self._execution():
            try:
                tree = ast.parse(source, filename)
                if interactive and len(tree.body) == 1:
                    tree = ast.Interactive(tree.body)
                    program = compile(tree, filename, "single")
                else:
                    program = compile(tree, filename, "exec")
            except SyntaxError, ValueError, OverflowError:
                self.interpreter.showsyntaxerror(filename, source=source)
            else:
                self.interpreter.runcode(program)

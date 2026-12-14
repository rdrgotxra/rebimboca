"""Arrange the editor, console and embedded rendering surface."""

from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, Qt
from PySide6.QtGui import QFontDatabase, QKeySequence, QShortcut
from PySide6.QtWidgets import QFileDialog, QMainWindow, QMessageBox, QSplitter
from rendercanvas.qt import QRenderWidget

from rebimboca._viewport import Surface

from ._console import Console
from ._editor import Editor

_EXAMPLE = """\
import rebimboca as bim

paper = bim.Style(background="ivory")
planta = bim.View(style=paper)
corte = bim.View(style=paper(background="#263648"))

planta.show()
"""


class _Stage(Surface):
    """Reuse the same widget and renderer across views."""

    def __init__(self, canvas):
        self._empty = {"background": canvas.palette().base().color().name()}
        self._on_close = None
        super().__init__(canvas, self._empty)
        self.show()

    def attach(self, effects, *, on_close):
        self.update(effects)
        if self._on_close is not None:
            self._on_close(self)
        self._on_close = on_close
        return self

    def close(self):
        if self._on_close is not None:
            self._on_close(self)
            self._on_close = None
            self.update(self._empty)


class Window(QMainWindow):
    """A single editable Python document, prompt and embedded canvas."""

    def __init__(self):
        super().__init__()
        self.resize(1240, 800)
        self.path = None
        self.canvas = QRenderWidget()
        self.stage = _Stage(self.canvas)
        self.editor = Editor()
        self.console = Console(self.stage.attach)
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        font.setPointSizeF(max(11, font.pointSizeF()))
        left = QSplitter(Qt.Vertical)
        left.setFont(font)
        left.addWidget(self.editor)
        left.addWidget(self.console)
        left.setSizes([520, 280])
        panes = QSplitter(Qt.Horizontal)
        panes.addWidget(left)
        panes.addWidget(self.canvas)
        panes.setSizes([500, 740])
        for splitter in (left, panes):
            splitter.setHandleWidth(2)
            splitter.handle(1).setStyleSheet("background: palette(dark);")
            splitter.setChildrenCollapsible(False)
        self.setCentralWidget(panes)
        self.editor.setPlainText(_EXAMPLE)
        self.editor.document().modificationChanged.connect(
            self.setWindowModified
        )
        self._title()
        self.editor.setFocus()

        for key, action in {
            "Ctrl+R": self._run_document,
            "Ctrl+S": self._save,
            "Ctrl+O": self._open,
            "Ctrl+L": self.console.output.clear,
            "F6": self._switch_focus,
        }.items():
            QShortcut(QKeySequence(key), self, action)
        self.editor.run_requested.connect(self._run_snippet)

    def _switch_focus(self):
        target = self.console if self.editor.hasFocus() else self.editor
        target.setFocus()

    def _run_document(self):
        self.console.execute(self.editor.toPlainText(), self.path)

    def _run_snippet(self, advance):
        source, last = self.editor.snippet()
        self.console.execute(source, self.path, interactive=True)
        if advance:
            self.editor.advance(last)

    def _title(self):
        name = self.path.name if self.path else "Untitled.py"
        self.setWindowTitle(f"{name}[*] — Rebimboca Studio")

    def _save(self):
        path = self.path
        if not path:
            dialog = QFileDialog(self, "Save", "", "Python (*.py)")
            dialog.setAcceptMode(QFileDialog.AcceptSave)
            dialog.setDefaultSuffix("py")
            if not dialog.exec():
                return False
            path = Path(dialog.selectedFiles()[0])
        data = self.editor.toPlainText().encode("utf-8")
        file = QSaveFile(str(path))
        if (
            not file.open(QIODevice.WriteOnly)
            or file.write(data) != len(data)
            or not file.commit()
        ):
            QMessageBox.warning(self, "Save", file.errorString())
            return False
        self.path = path
        self._title()
        self.editor.document().setModified(False)
        return True

    def _can_replace(self):
        if not self.editor.document().isModified():
            return True
        choice = QMessageBox.question(
            self,
            "Rebimboca Studio",
            "Save changes before continuing?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Save,
        )
        return choice == QMessageBox.Discard or (
            choice == QMessageBox.Save and self._save()
        )

    def _open(self):
        if not self._can_replace():
            return
        name, _ = QFileDialog.getOpenFileName(
            self, "Open", "", "Python (*.py)"
        )
        if not name:
            return
        path = Path(name)
        try:
            source = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as error:
            QMessageBox.warning(self, "Open", str(error))
            return
        self.path = path
        self._title()
        self.editor.setPlainText(source)
        self.editor.setFocus()

    def closeEvent(self, event):  # noqa: N802
        if not self._can_replace():
            event.ignore()
            return
        self.stage.close()
        self.canvas.close()
        event.accept()

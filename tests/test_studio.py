"""Exercise the optional Studio with real Qt widgets and no GPU."""

import sys
from types import SimpleNamespace

import pytest

import rebimboca as bim
from rebimboca._view import _viewport_factory

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from rebimboca.studio._window import Window


@pytest.fixture(scope="module")
def app():
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("QT_QPA_PLATFORM", "offscreen")
        yield QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, monkeypatch):
    monkeypatch.setattr(
        "pygfx.WgpuRenderer",
        lambda canvas: SimpleNamespace(render=lambda *args: None),
    )
    win = Window()
    win.show()
    app.processEvents()
    try:
        yield win
    finally:
        win.editor.document().setModified(False)
        win.close()
        app.processEvents()


def submit(window, line):
    prompt = window.console.input
    prompt.setText(line)
    QTest.keyClick(prompt, Qt.Key_Return)


def test_text_panes_use_fixed_pitch_and_focus_does_not_run_code(window):
    console = window.console
    for widget in (window.editor, console.input, console.output):
        width = widget.fontMetrics().horizontalAdvance
        assert width("iiii") == width("mmmm")
    window.editor.setPlainText("sentinel = 1")
    QTest.keyClick(window.editor, Qt.Key_F6)
    assert "sentinel" not in console.interpreter.locals


def test_editor_and_console_share_live_views_without_rebinding(window):
    editor, console = window.editor, window.console
    names = console.interpreter.locals
    assert names["ghost"] is bim.ghost
    assert "planta" not in names
    QTest.keyClick(editor, Qt.Key_R, Qt.ControlModifier)
    plan, section = names["planta"], names["corte"]
    paper = names["paper"]
    renderer = window.stage._renderer
    assert plan._viewport is window.stage and section._viewport is None
    assert set(paper._observers) == {plan}
    QTest.keyClick(editor, Qt.Key_F6)
    assert console.input.hasFocus()
    submit(window, "corte.show()")
    assert plan._viewport is None and section._viewport is window.stage
    assert set(paper._observers) == {section}
    submit(window, 'paper.background = "tomato"')
    submit(window, "planta.show()")
    assert window.stage._background.material.color_bottom_left == "tomato"
    assert window.stage._renderer is renderer
    submit(window, 'paper = bim.Style(background="black")')
    assert plan.style is paper and names["paper"] is not paper
    submit(window, "planta.close()")
    assert plan._viewport is None and not paper._observers
    assert not window.canvas.get_closed()
    submit(window, "corte.show()")
    assert _viewport_factory.get() is None
    window.close()
    assert section._viewport is None and not paper._observers


def test_select_statement_advance_and_execute_selection(window):
    editor = window.editor
    names = window.console.interpreter.locals
    text = "a = (\n    20 + 1\n)\n\nb = 2 * a\nb\nraise AssertionError"
    editor.setPlainText(text)
    editor.moveCursor(QTextCursor.Down)
    QTest.keyClick(editor, Qt.Key_Return, Qt.ShiftModifier)
    assert names["a"] == 21 and "b" not in names
    assert editor.textCursor().blockNumber() == 4
    QTest.keyClick(editor, Qt.Key_Return, Qt.ControlModifier)
    assert names["b"] == 42
    assert editor.textCursor().blockNumber() == 4
    editor.moveCursor(QTextCursor.Down)
    editor.moveCursor(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
    QTest.keyClick(editor, Qt.Key_Return, Qt.ControlModifier)
    assert window.console.output.toPlainText() == "42"
    assert editor.toPlainText() == text


def test_complete_function_before_unfinished_code(window):
    editor = window.editor
    editor.setPlainText(
        "@staticmethod\ndef example():\n    return 42\n\ndraft = ("
    )
    editor.moveCursor(QTextCursor.Down)
    source, last = editor.snippet()
    assert source == "@staticmethod\ndef example():\n    return 42"
    assert last == 3
    QTest.keyClick(editor, Qt.Key_Return, Qt.ControlModifier)
    assert window.console.interpreter.locals["example"]() == 42


def test_console_continuation_history_and_errors(window):
    console = window.console
    prompt = console.input
    prompt.setFocus()
    submit(window, "for i in range(2):")
    assert console.prompt.text() == "..."
    submit(window, "    print(i)")
    submit(window, "")
    assert console.prompt.text() == ">>>"
    assert console.output.toPlainText().endswith("0\n1")
    prompt.setText("draft")
    QTest.keyClick(prompt, Qt.Key_Up)
    assert prompt.text() == "    print(i)"
    QTest.keyClick(prompt, Qt.Key_Down)
    assert prompt.text() == "draft"
    QTest.keyClick(prompt, Qt.Key_L, Qt.ControlModifier)
    assert console.output.toPlainText() == ""
    streams = sys.stdout, sys.stderr
    submit(window, "1 / 0")
    console.execute("if :", None)
    submit(window, "raise SystemExit(2)")
    submit(window, "i + 1")
    output = console.output.toPlainText()
    assert "ZeroDivisionError" in output and "SyntaxError" in output
    assert "SystemExit: 2" in output and output.endswith("2")
    assert streams == (sys.stdout, sys.stderr)
    assert _viewport_factory.get() is None


def test_save_open_and_cancel_without_implicit_execution(
    window, tmp_path, monkeypatch
):
    path = tmp_path / "estudo.py"
    editor = window.editor
    names = window.console.interpreter.locals
    text = 'message = "pavimento térreo"'
    editor.setPlainText(text)
    monkeypatch.setattr(QFileDialog, "exec", lambda self: True)
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda self: [str(path)])
    QTest.keyClick(editor, Qt.Key_S, Qt.ControlModifier)
    assert path.read_text(encoding="utf-8") == text
    editor.appendPlainText("message = 2")
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args: QMessageBox.Cancel
    )
    assert not window.close()
    assert editor.document().isModified()
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args: QMessageBox.Discard
    )
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", lambda *args: (str(path), "")
    )
    QTest.keyClick(editor, Qt.Key_O, Qt.ControlModifier)
    assert editor.toPlainText() == text and not editor.document().isModified()
    assert "message" not in names
    QTest.keyClick(editor, Qt.Key_R, Qt.ControlModifier)
    assert names["message"] == "pavimento térreo"

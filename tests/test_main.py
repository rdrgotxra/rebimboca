"""Test how the interactive shell starts the asyncio console."""

import os
import runpy
import sys

import pytest

from rebimboca import __main__ as entry


def test_posix_main_replaces_process(monkeypatch):
    calls = []
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("PYTHONSTARTUP", raising=False)
    monkeypatch.setattr(
        entry.os, "execv", lambda exe, argv: calls.append((exe, argv))
    )

    entry.main()

    command = [sys.executable, "-q", "-m", "asyncio"]
    assert calls == [(sys.executable, command)]
    assert os.environ["PYTHONSTARTUP"] == os.path.abspath(entry.__file__)


def test_windows_main_waits_for_shell(monkeypatch):
    calls = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(
        entry.os, "execv", lambda *args: pytest.fail("unexpected execv")
    )
    monkeypatch.setattr(
        entry.subprocess,
        "call",
        lambda argv: calls.append(argv) or 7,
    )

    with pytest.raises(SystemExit) as exit_info:
        entry.main()

    assert exit_info.value.code == 7
    assert calls == [[sys.executable, "-q", "-m", "asyncio"]]


def test_console_startup_exposes_both_modules():
    namespace = runpy.run_path(entry.__file__, run_name="__main__")
    assert namespace["ifc"] is sys.modules["ifcopenshell"]
    assert namespace["bim"] is sys.modules["rebimboca"]

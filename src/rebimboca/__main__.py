"""Start Python's asyncio shell with Rebimboca ready to use."""

import os
import subprocess
import sys


def main():
    """Run the native console so GLFW can draw between commands."""
    os.environ["PYTHONSTARTUP"] = os.path.abspath(__file__)
    command = [sys.executable, "-q", "-m", "asyncio"]
    if sys.platform == "win32":
        # Windows os.execv spawns a detached process and exits this one.
        raise SystemExit(subprocess.call(command))
    os.execv(sys.executable, command)


if __name__ == "__main__":
    if __spec__ is None:  # Executed as PYTHONSTARTUP inside the console.
        import rebimboca as bim
        from rebimboca import (  # noqa: F401
            ActiveSelection,
            Selection,
            Style,
            View,
            presets,
            select,
            selection,
            update,
            users,
        )

        views = bim.views._in_console(globals())
        styles = bim.styles._in_console(globals())
    else:
        main()

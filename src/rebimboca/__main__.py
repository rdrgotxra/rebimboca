"""Start Python's asyncio shell with Rebimboca ready to use."""

import os
import sys


def main():
    """Launch Studio on request, otherwise start the asyncio console."""
    if sys.argv[1:] == ["studio"]:
        from .studio.__main__ import main as studio

        return studio()

    os.environ["PYTHONSTARTUP"] = os.path.abspath(__file__)
    os.execv(sys.executable, [sys.executable, "-q", "-m", "asyncio"])


if __name__ == "__main__":
    if __spec__ is None:  # Executed as PYTHONSTARTUP inside the console.
        import rebimboca as bim  # noqa: F401
        from rebimboca import ghost, hidden, visible  # noqa: F401
    else:
        main()

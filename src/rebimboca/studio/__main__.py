"""Start the optional desktop workspace."""

import sys


def main():
    """Run Studio with Qt in charge of the event loop."""
    try:
        from PySide6.QtWidgets import QApplication
        from rendercanvas.qt import loop

        from ._window import Window
    except ModuleNotFoundError as error:
        if error.name not in ("PySide6", "pygments"):
            raise
        raise SystemExit(
            "Install Rebimboca Studio with: poetry install -E studio"
        ) from None

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Rebimboca Studio")
    app.aboutToQuit.connect(loop.stop)
    window = Window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

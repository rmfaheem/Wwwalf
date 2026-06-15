"""Application entry point."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("EVTX Viewer")
    window = MainWindow()
    window.show()

    # Allow launching with a file path argument: evtx-viewer some.evtx
    if len(sys.argv) > 1:
        window.load_file(sys.argv[1])

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

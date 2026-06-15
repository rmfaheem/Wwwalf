"""Application entry point."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle

from .main_window import MainWindow


class _InstantTooltipStyle(QProxyStyle):
    """Removes the built-in delay before tooltips appear on hover."""

    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QStyle.StyleHint.SH_ToolTip_WakeUpDelay:
            return 0
        return super().styleHint(hint, option, widget, returnData)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Wwwalf")
    app.setStyle(_InstantTooltipStyle())
    window = MainWindow()
    window.show()

    # Allow launching with a file path argument: wwwalf some.evtx
    if len(sys.argv) > 1:
        window.load_file(sys.argv[1])

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

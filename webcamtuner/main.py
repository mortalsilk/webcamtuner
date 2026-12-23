import argparse
import logging
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from . import __version__
from .ui.main_window import Window
from .ui.widgets import icon
from .utils.config import setup_logging


def main():
    parser = argparse.ArgumentParser(description="Linux webcam controls")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--minimized", action="store_true")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args()
    setup_logging(args.demo)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("webcamtuner")
    app.setDesktopFileName("webcamtuner")
    app.setWindowIcon(icon("webcamtuner"))
    app.setStyle("Fusion")

    def report(kind, exc, tb):
        logging.getLogger(__name__).error("Application error", exc_info=(kind, exc, tb))
        QMessageBox.warning(app.activeWindow(), "webcamtuner", str(exc))

    sys.excepthook = report
    w = Window(args.demo)
    if args.minimized or w.cfg.get("minimized"):
        w.showMinimized()
    else:
        w.show()
    return app.exec()

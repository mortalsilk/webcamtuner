import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import time

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


def wait(cond, timeout=4):
    until = time.monotonic() + timeout
    while not cond():
        QTest.qWait(8)
        time.sleep(0.005)
        assert time.monotonic() < until, "Timed out waiting for GUI condition"


@pytest.fixture
def window(tmp_path, monkeypatch, app):
    from webcamtuner.ui.main_window import Window

    for kind in ("CONFIG", "STATE", "DATA"):
        monkeypatch.setenv(f"XDG_{kind}_HOME", str(tmp_path / kind))
    w = Window(True)
    w.show()
    wait(lambda: w.controls)
    yield w
    w.close()
    QTest.qWait(30)

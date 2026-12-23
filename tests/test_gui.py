import importlib.util

import pytest
from conftest import wait
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from webcamtuner.models import Profile


def settled(w):
    wait(lambda: not w.busy and not w.pending)


def test_rapid(window):
    w = window
    assert not w.preview.process and not w.history
    s = w.panel.rows["brightness"].slider
    s.setSliderDown(True)
    for v in range(50, 150):
        s.setValue(v)
    wait(lambda: w.controls["brightness"].value == 149)
    s.setValue(183)
    s.setSliderDown(False)
    settled(w)
    assert w.controls["brightness"].value == 183 and len(w.history) == 1
    w.undo.click()
    settled(w)
    assert w.controls["brightness"].value == 128


def test_number(window):
    w = window
    n = w.panel.rows["contrast"].field
    n.setFocus()
    n.selectAll()
    QTest.keyClicks(n, "98")
    QTest.keyClick(n, Qt.Key_Return)
    settled(w)
    assert w.controls["contrast"].value == 98


def test_auto(window):
    w = window
    rows = w.panel.rows
    assert not rows["white_balance_temperature"].isEnabled()
    rows["white_balance_automatic"].field.click()
    settled(w)
    assert rows["white_balance_temperature"].isEnabled()
    w.apply_preset("Warm")
    settled(w)
    assert w.controls["white_balance_temperature"].value == 4600


def test_reset(window, monkeypatch):
    w = window
    w.change("contrast", 99)
    settled(w)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.No)
    w.reset()
    assert w.controls["contrast"].value == 99
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    w.reset()
    settled(w)
    assert w.controls["contrast"].value == 32
    w.undo_last()
    settled(w)
    assert w.controls["contrast"].value == 99
    w.restore_original()
    settled(w)
    assert w.controls["contrast"].value == 32


def test_switch(window):
    w = window
    w.change("brightness", 255)
    w.camera.setCurrentIndex(1)
    wait(lambda: w.controls)
    assert w.controls["brightness"].value == 0 and not w.pending
    w.done(w.manager.generation - 1, "read", {}, "stale")
    assert "stale" not in w.status.text()
    w.devices_ready([])
    assert not w.cam and not w.panel.rows


def test_reconnect(window):
    w = window
    w.profiles.put(Profile("Work", w.cam.key, {"brightness": 164}))
    w.prefs().update(default="Work", reconnect=True)
    devices = w.devices
    w.devices_ready([])
    w.devices_ready(devices)
    wait(lambda: w.controls and w.controls["brightness"].value == 164)


def test_preview_error(window):
    w = window
    w.preview.failed()
    assert "unavailable" in w.preview.frame.text()
    assert w.panel.rows["brightness"].isEnabled()


@pytest.mark.skipif(not importlib.util.find_spec("cv2"), reason="Preview extra missing")
def test_preview(window):
    p = window.preview
    p.toggle.click()
    wait(lambda: p.image is not None, 8)
    p.mirror.click()
    p.toggle.click()
    assert p.process is None and p.image is None


def test_settings_and_tray(window):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QCheckBox

    from webcamtuner.ui.settings_dialog import settings

    def select():
        dialog = QApplication.activeModalWidget()
        next(
            c for c in dialog.findChildren(QCheckBox) if c.text() == "Light theme"
        ).click()
        dialog.accept()

    QTimer.singleShot(20, select)
    settings(window)
    assert window.cfg["light"]
    window.tray.populate()
    assert window.tray.menu.actions()[-1].text() == "Quit"


def test_preview_rejects_stale_frames(window):
    p = window.preview
    p.receive(object())
    assert p.image is None


def test_refresh_does_not_write(window, monkeypatch):
    b = window.manager.backend
    monkeypatch.setattr(b, "write", lambda *a: pytest.fail("unexpected write"))
    b.data[window.cam.key]["contrast"].value = 56
    window.discover()
    wait(lambda: window.controls["contrast"].value == 56)
    assert not window.history


def test_switch_during_read(window, monkeypatch):
    from threading import Event

    b = window.manager.backend
    read = b.read
    old = window.cam
    started, release = Event(), Event()

    def blocked(cam):
        if cam == old:
            started.set()
            release.wait(2)
        return read(cam)

    monkeypatch.setattr(b, "read", blocked)
    window.change("brightness", 203)
    window.flush()
    wait(started.is_set)
    window.camera.setCurrentIndex(1)
    release.set()
    wait(lambda: window.controls)
    assert window.controls["brightness"].value == 0
    assert b.data[old.key]["brightness"].value == 128


def test_save_and_load(window, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("Studio", True))
    window.save_profile()
    window.change("brightness", 49)
    settled(window)
    window.load_profile("Studio")
    settled(window)
    assert window.controls["brightness"].value == 128
    assert window.prefs()["last"] == "Studio"

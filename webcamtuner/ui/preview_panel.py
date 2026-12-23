import importlib.util
import sys
import time

from PySide6.QtCore import QProcess, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap, QTransform
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class Preview(QWidget):
    requested = Signal()

    def __init__(self):
        super().__init__()
        self.process = None
        self.cam = None
        self.frame = QLabel("Preview is off")
        self.frame.setObjectName("view")
        self.frame.setMinimumSize(250, 165)
        self.frame.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.frame.setAlignment(Qt.AlignCenter)
        self.frame.setWordWrap(True)
        self.toggle = QCheckBox("Preview")
        self.mirror = QCheckBox("Mirror")
        self.toggle.setEnabled(False)
        self.mirror.setEnabled(False)
        self.formats = QComboBox()
        self.formats.addItem("Automatic", (0, 0))
        self.formats.setEnabled(False)
        self.stats = QLabel("")
        self.stats.setObjectName("muted")
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.frame, 1)
        row = QHBoxLayout()
        for w in (self.toggle, self.mirror, self.formats):
            row.addWidget(w)
        box.addLayout(row)
        box.addWidget(self.stats)
        self.watch = QTimer(self, singleShot=True, interval=5000)
        self.watch.timeout.connect(self.failed)
        self.toggle.toggled.connect(self.change)
        self.formats.activated.connect(self.start)
        self.mirror.toggled.connect(self.draw)
        self.image = None

    def select(self, cam):
        self.toggle.setChecked(False)
        self.stop()
        self.cam = cam
        self.toggle.setEnabled(bool(cam))
        self.formats.clear()
        self.formats.addItem("Automatic", (0, 0))

    def change(self, on):
        self.formats.setEnabled(on)
        self.mirror.setEnabled(on)
        if on:
            if not importlib.util.find_spec("cv2"):
                self.toggle.setChecked(False)
                self.frame.setText("Install the preview extra to enable OpenCV.")
                return
            self.requested.emit()
            self.start()
        else:
            self.stop()

    def start(self, *args):
        self.stop()
        if not self.toggle.isChecked():
            return
        self.frame.setText("Opening camera…")
        self.process = p = QProcess(self)
        self.buf = bytearray()
        self.count = 0
        self.t0 = time.monotonic()
        p.readyReadStandardOutput.connect(lambda: self.receive(p))
        p.finished.connect(lambda *a: self.failed() if p is self.process else None)
        p.finished.connect(p.deleteLater)
        p.errorOccurred.connect(lambda *a: self.failed() if p is self.process else None)
        p.start(
            sys.executable,
            [
                "-m",
                "webcamtuner.core.preview_worker",
                self.cam.path,
                *map(str, self.formats.currentData()),
            ],
        )
        self.watch.start()

    def failed(self):
        self.toggle.setChecked(False)
        self.frame.setText(
            "Preview unavailable. Another app may be using the camera. You can still adjust hardware controls."
        )

    def receive(self, p):
        if p is not self.process:
            return
        self.buf.extend(bytes(p.readAllStandardOutput()))
        if len(self.buf) < 4 or len(self.buf) < 4 + int.from_bytes(self.buf[:4], "big"):
            return
        self.image = QImage.fromData(bytes(self.buf[4:]))
        self.buf.clear()
        self.draw()
        self.count += 1
        elapsed = time.monotonic() - self.t0
        if elapsed >= 1:
            self.stats.setText(
                f"{self.image.width()} × {self.image.height()}    {self.count / elapsed:.1f} FPS"
            )
            self.count = 0
            self.t0 = time.monotonic()
        self.watch.start()
        p.write(b"1")

    def draw(self, *args):
        if self.image is not None:
            pix = QPixmap.fromImage(self.image).scaled(
                self.frame.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            if self.mirror.isChecked():
                pix = pix.transformed(QTransform().scale(-1, 1))
            self.frame.setPixmap(pix)

    def resizeEvent(self, event):
        self.draw()

    def stop(self):
        self.watch.stop()
        p, self.process = self.process, None
        if p:
            p.kill()
        self.image = None
        self.frame.setText("Preview is off")
        self.stats.clear()

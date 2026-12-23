from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .widgets import icon


class Tray(QSystemTrayIcon):
    def __init__(self, w):
        super().__init__(icon("webcamtuner"), w)
        self.w = w
        self.setToolTip("webcamtuner")
        self.menu = QMenu(w)
        self.setContextMenu(self.menu)
        self.activated.connect(
            lambda reason: (
                w.reveal() if reason == self.ActivationReason.Trigger else None
            )
        )
        self.menu.aboutToShow.connect(self.populate)

    def populate(self):
        w = self.w
        self.menu.clear()
        self.menu.addAction("Open control panel", w.reveal)
        cameras = self.menu.addMenu("Camera")
        for i, c in enumerate(w.devices):
            action = cameras.addAction(
                c.name, lambda checked=False, n=i: w.camera.setCurrentIndex(n)
            )
            action.setCheckable(True)
            action.setChecked(c == w.cam)
        profiles = self.menu.addMenu("Profiles")
        for name in w.profiles.items:
            profiles.addAction(name, lambda checked=False, n=name: w.load_profile(n))
        profiles.setEnabled(bool(w.controls and w.profiles.items))
        self.menu.addAction("Reset all…", w.reset).setEnabled(bool(w.controls))
        self.menu.addSeparator()
        self.menu.addAction("Quit", w.close)

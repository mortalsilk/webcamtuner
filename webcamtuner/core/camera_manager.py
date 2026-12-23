import logging
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pyudev
from PySide6.QtCore import QObject, QSocketNotifier, QTimer, Signal

from .v4l2_backend import apply


class Manager(QObject):
    finished = Signal(int, str, object, str)
    devicesChanged = Signal()

    def __init__(self, backend, demo):
        super().__init__()
        self.backend = backend
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.generation = 0
        self.abort = Event()
        self.camera = None
        if not demo:
            try:
                self.monitor = pyudev.Monitor.from_netlink(pyudev.Context())
                self.monitor.filter_by("video4linux")
                self.monitor.start()
                self.notifier = QSocketNotifier(
                    self.monitor.fileno(), QSocketNotifier.Read, self
                )
                self.notifier.activated.connect(self.hotplug)
            except (OSError, RuntimeError):
                logging.getLogger(__name__).exception("Hotplug unavailable")
                self.watcher = QTimer(self)
                self.watcher.setInterval(5000)
                from pathlib import Path

                self.nodes = lambda: sorted(Path("/dev").glob("video[0-9]*"))
                self.previous = self.nodes()
                self.watcher.timeout.connect(self.check)
                self.watcher.start()

    def check(self):
        now = self.nodes()
        if now != self.previous:
            self.previous = now
            self.devicesChanged.emit()

    def hotplug(self, *args):
        while (dev := self.monitor.poll(0)) is not None:
            if (
                dev.action == "remove"
                and self.camera
                and dev.device_node == self.camera.path
            ):
                self.abort.set()
            if dev.action in ("remove", "add"):
                self.devicesChanged.emit()

    def select(self, cam):
        self.abort.set()
        self.abort = Event()
        self.generation += 1
        self.camera = cam

    def submit(self, op, changes=None):
        token, cam, stop = self.generation, self.camera, self.abort

        def execute():
            if stop.is_set() and op != "discover":
                return
            try:
                if op == "discover":
                    result = self.backend.discover()
                elif op == "read":
                    result = self.backend.read(cam)
                elif op == "formats":
                    result = self.backend.formats(cam)
                else:
                    result = apply(
                        self.backend,
                        cam,
                        changes,
                        lambda: not stop.is_set(),
                        op == "reset",
                    )
                error = ""
            except Exception as exc:
                logging.getLogger(__name__).exception("Device operation %s", op)
                result, error = None, str(exc) or "Device operation failed"
            self.finished.emit(token, op, result, error)

        self.pool.submit(execute)

    def close(self):
        self.pool.shutdown(wait=False)

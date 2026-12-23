from functools import partial
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from webcamtuner.core.camera_manager import Manager
from webcamtuner.core.control_parser import values
from webcamtuner.core.demo_backend import Demo
from webcamtuner.core.profile_manager import PRESETS, Profiles, preset
from webcamtuner.core.v4l2_backend import Backend
from webcamtuner.models import Profile
from webcamtuner.utils.config import folder, load, save

from .control_panel import Panel
from .preview_panel import Preview
from .settings_dialog import settings
from .tray_icon import Tray
from .widgets import ROOT, button, icon


class Window(QMainWindow):
    def __init__(self, demo=False):
        super().__init__()
        self.demo = demo
        self.path = folder("CONFIG", demo) / "settings.json"
        self.cfg = load(self.path)
        if not isinstance(self.cfg.get("cameras"), dict):
            self.cfg["cameras"] = {}
        self.profiles = Profiles(folder("DATA", demo) / "profiles.json")
        self.manager = Manager(Demo() if demo else Backend(), demo)
        self.manager.finished.connect(self.done, Qt.QueuedConnection)
        self.devices = []
        self.cam = None
        self.controls = {}
        self.original = {}
        self.history = []
        self.pending = {}
        self.busy = False
        self.discovered = False
        self.reason = ""
        self.inflight = {}
        self.drag = None
        self.next_gesture = None
        self.restore_key = self.cfg.get("selected")
        self.debounce = QTimer(self, singleShot=True, interval=75)
        self.debounce.timeout.connect(self.flush)
        self.scan = QTimer(self, singleShot=True, interval=350)
        self.manager.devicesChanged.connect(lambda: self.scan.start())
        self.scan.timeout.connect(self.discover)
        self.setWindowTitle("webcamtuner" + (" — Demo" if demo else ""))
        self.setWindowIcon(icon("webcamtuner"))
        self.tray = Tray(self)
        self.build()
        self.theme()
        self.update_tray()
        self.resize(1020, 760)
        self.discover()

    def build(self):
        base = QWidget()
        self.setCentralWidget(base)
        layout = QVBoxLayout(base)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)
        top = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(icon("webcamtuner").pixmap(32, 32))
        top.addWidget(logo)
        title = QLabel("webcamtuner")
        title.setObjectName("brand")
        top.addWidget(title)
        if self.demo:
            d = QLabel("DEMO")
            d.setObjectName("section")
            top.addWidget(d)
        top.addStretch()
        self.compact = button("Controls only", self.collapse)
        self.compact.setCheckable(True)
        top.addWidget(self.compact)
        top.addWidget(button("Settings", lambda: settings(self), symbol="settings"))
        layout.addLayout(top)
        bar = QHBoxLayout()
        self.camera = QComboBox()
        self.camera.setMinimumContentsLength(12)
        self.camera.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.camera.currentIndexChanged.connect(self.choose)
        self.camera.activated.connect(self.remember)
        self.camera.setPlaceholderText("No camera")
        bar.addWidget(self.camera, 2)
        bar.addWidget(
            button("", self.discover, "Refresh cameras and hardware values", "refresh")
        )
        self.profile = QComboBox()
        self.profile.setMinimumContentsLength(9)
        self.profile.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon
        )
        self.profile.activated.connect(
            lambda i: self.load_profile(self.profile.itemData(i))
        )
        bar.addWidget(self.profile, 1)
        self.refresh_profiles()
        self.more = button("Manage", self.manage)
        bar.addWidget(self.more)
        layout.addLayout(bar)
        content = QHBoxLayout()
        content.setSpacing(16)
        self.left = QWidget()
        side = QVBoxLayout(self.left)
        side.setContentsMargins(0, 0, 0, 0)
        self.preview = Preview()
        self.preview.requested.connect(lambda: self.manager.submit("formats"))
        side.addWidget(self.preview, 1)
        label = QLabel("PRESETS")
        label.setObjectName("section")
        side.addWidget(label)
        self.presets = QWidget()
        grid = QGridLayout(self.presets)
        grid.setContentsMargins(0, 0, 0, 0)
        for i, name in enumerate(PRESETS):
            grid.addWidget(
                button(name, lambda checked=False, n=name: self.apply_preset(n)),
                i // 2,
                i % 2,
            )
        side.addWidget(self.presets)
        content.addWidget(self.left, 4)
        self.panel = Panel(self.change, self.flush)
        self.panel.setMinimumWidth(495)
        content.addWidget(self.panel, 6)
        layout.addLayout(content, 1)
        self.status = QLabel("Looking for cameras…")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        layout.addWidget(self.status)
        footer = QHBoxLayout()
        self.undo = button("Undo", self.undo_last)
        self.restore = button("Restore original", self.restore_original)
        self.reset_all = button("Reset all", self.reset)
        self.save_btn = button("Save profile", self.save_profile)
        self.save_btn.setObjectName("primary")
        for b in (self.undo, self.restore, self.reset_all):
            footer.addWidget(b)
        footer.addStretch()
        footer.addWidget(self.save_btn)
        layout.addLayout(footer)
        self.enable()

    def collapse(self, checked):
        if checked:
            self.preview.toggle.setChecked(False)
        self.left.setVisible(not checked)
        self.compact.setText("Show preview panel" if checked else "Controls only")
        self.resize(640 if checked else 1020, self.height())

    def theme(self):
        css = (ROOT / "themes" / "base.qss").read_text()
        colors = (
            (
                "#edf1f7",
                "#ffffff",
                "#e1e8f2",
                "#142338",
                "#506481",
                "#d4deed",
                "#195aba",
                "#b7c8df",
            )
            if self.cfg.get("light")
            else (
                "#12151b",
                "#1c2028",
                "#262c36",
                "#edf2fc",
                "#9caabd",
                "#333d4b",
                "#83b6ff",
                "#414c5e",
            )
        )
        for k, v in zip(
            ["BG", "CARD", "BTN", "FG", "MUTED", "HOVER", "BLUE", "TRACK"], colors
        ):
            css = css.replace("@" + k, v)
        QApplication.instance().setStyleSheet(
            css.replace("@ARROW", (ROOT / "icons" / "down.svg").as_posix())
        )

    def persist(self):
        save(self.path, {**self.cfg, "version": 1})

    def prefs(self):
        data = self.cfg["cameras"]
        if not isinstance(data.get(self.cam.key), dict):
            data[self.cam.key] = {}
        return data[self.cam.key]

    def enable(self):
        for w in (
            self.presets,
            self.profile,
            self.reset_all,
            self.restore,
            self.save_btn,
        ):
            w.setEnabled(bool(self.controls) and not self.busy and not self.pending)
        self.undo.setEnabled(bool(self.history) and not self.busy and not self.pending)

    def discover(self):
        self.manager.submit("discover")

    def remember(self, i):
        if i >= 0:
            self.restore_key = self.cfg["selected"] = self.devices[i].key
            self.persist()

    def choose(self, i):
        if i >= 0:
            self.select(self.devices[i], "manual")

    def select(self, cam, reason):
        self.debounce.stop()
        self.pending.clear()
        self.inflight = {}
        self.history.clear()
        self.drag = None
        self.busy = False
        self.manager.select(cam)
        self.cam = cam
        self.reason = reason
        self.preview.select(cam)
        self.controls = {}
        self.panel.render({}, set())
        self.enable()
        self.profile.setCurrentIndex(0)
        if cam:
            if reason == "manual" or not self.restore_key:
                self.restore_key = self.cfg["selected"] = cam.key
                self.persist()
            self.status.setText("Reading camera controls…")
            self.manager.submit("read")
        else:
            self.status.setText(
                "No capture device found. Connect a camera or run webcamtuner --demo."
            )

    def devices_ready(self, devices):
        old = self.cam
        previous = {c.key for c in self.devices}
        self.devices = devices
        match = next((c for c in devices if c.key == self.restore_key), None)
        target = match or (old if old in devices else next(iter(devices), None))
        with QSignalBlocker(self.camera):
            self.camera.clear()
            for c in devices:
                self.camera.addItem(
                    f"{c.name}   ·   {c.kind or c.path}  ({c.path})"
                    if c.kind
                    else f"{c.name}   ·   {c.path}"
                )
            self.camera.setCurrentIndex(devices.index(target) if target else -1)
        if target and target == old and not self.manager.abort.is_set():
            self.manager.submit("read")
        else:
            reason = (
                "launch"
                if not self.discovered
                else "reconnect"
                if target
                and (target.key not in previous or self.manager.abort.is_set())
                else ""
            )
            self.select(target, reason)
        self.discovered = True

    def done(self, token, op, result, error):
        if op == "discover":
            if error:
                self.devices_ready([])
                self.status.setText(error)
            else:
                self.devices_ready(result)
            return
        if token != self.manager.generation:
            return
        if op == "formats":
            for wh in result or []:
                if self.preview.formats.findText(f"{wh[0]} × {wh[1]}") < 0:
                    self.preview.formats.addItem(f"{wh[0]} × {wh[1]}", wh)
            return
        if error:
            if op == "read" and self.busy:
                self.status.setText(error)
                return
            self.busy = False
            self.inflight = {}
            self.pending.clear()
            self.status.setText(error + "  Refresh to retry.")
            self.panel.render(self.controls, set())
            self.enable()
            return
        notes = []
        if op == "read":
            self.controls = result
            self.original.setdefault(self.cam.key, values(result))
        else:
            self.busy = False
            self.inflight = {}
            self.controls, before, notes = result
            if before and op != "undo":
                if (
                    op == "adjust"
                    and self.history
                    and self.history[-1][0] == self.gesture
                ):
                    self.history[-1][1].update(
                        {
                            k: v
                            for k, v in before.items()
                            if k not in self.history[-1][1]
                        }
                    )
                else:
                    self.history.append(
                        (self.gesture if op == "adjust" else None, before)
                    )
                self.history = self.history[-50:]
        self.panel.render(self.controls, self.pending.keys() | self.inflight.keys())
        self.status.setToolTip("\n".join(notes))
        self.status.setText(
            (
                " · ".join(notes[:2])
                + (f"  (+{len(notes) - 2} more)" if len(notes) > 2 else "")
            )
            if notes
            else f"{'Demo' if self.demo else 'Connected'}   ·   {self.cam.path}   ·   {len(self.controls)} controls"
        )
        self.enable()
        if op == "read" and self.reason:
            reason, self.reason = self.reason, ""
            prefs = self.prefs()
            name = prefs.get("default") or prefs.get("last")
            if (
                reason in ("launch", "reconnect")
                and prefs.get(reason)
                and isinstance(name, str)
                and name in self.profiles.items
            ):
                self.load_profile(name)
        if self.pending and not self.debounce.isActive():
            self.flush()

    def change(self, key, v):
        slider = self.panel.rows[key].slider
        if slider and slider.isSliderDown():
            if self.drag is None:
                self.drag = object()
            self.next_gesture = self.drag
        else:
            self.next_gesture = object()
        self.pending[key] = v
        self.profile.setCurrentIndex(0)
        self.enable()
        if not self.debounce.isActive():
            self.debounce.start()

    def flush(self):
        self.debounce.stop()
        if not any(
            r.slider and r.slider.isSliderDown() for r in self.panel.rows.values()
        ):
            self.drag = None
        if self.busy or not self.pending:
            return
        changes, self.pending = self.pending, {}
        self.submit(changes, "adjust")

    def submit(self, changes, op="batch"):
        if not self.cam or self.busy or self.pending or not changes:
            return
        if op in ("reset", "undo", "batch"):
            self.profile.setCurrentIndex(0)
        self.busy = True
        self.inflight = changes
        self.gesture = self.next_gesture if op == "adjust" else object()
        self.enable()
        self.manager.submit(op, changes)

    def undo_last(self):
        if self.history:
            self.submit(self.history.pop()[1], "undo")

    def reset(self):
        token = self.manager.generation
        if (
            not self.busy
            and not self.pending
            and self.controls
            and QMessageBox.question(
                self, "Reset all", "Reset all writable controls to device defaults?"
            )
            == QMessageBox.Yes
            and token == self.manager.generation
        ):
            self.submit(
                {
                    k: c.default
                    for k, c in self.controls.items()
                    if c.writable or "inactive" in c.flags
                },
                "reset",
            )

    def restore_original(self):
        self.submit(self.original[self.cam.key])

    def apply_preset(self, name):
        self.profile.setCurrentIndex(0)
        changes = preset(name, self.controls)
        if not changes:
            self.status.setText("This camera has no compatible preset controls.")
        self.submit(changes)

    def refresh_profiles(self, name=None):
        self.profile.clear()
        self.profile.addItem("Load profile…", None)
        for n in self.profiles.items:
            self.profile.addItem(n, n)
        if name:
            self.profile.setCurrentIndex(self.profile.findData(name))

    def save_profile(self):
        token = self.manager.generation
        name, ok = QInputDialog.getText(self, "Save profile", "Profile name")
        if ok and name.strip() and self.cam and token == self.manager.generation:
            name = name.strip()
            exists = name in self.profiles.items
            if (
                exists
                and QMessageBox.question(
                    self, "Replace profile", "Replace the saved settings?"
                )
                != QMessageBox.Yes
            ):
                return
            if token != self.manager.generation:
                return
            self.profiles.put(
                Profile(name, self.cam.key, values(self.controls)),
                name if exists else None,
            )
            self.refresh_profiles(name)
            self.prefs()["last"] = name
            self.persist()

    def load_profile(self, name):
        if (
            name in self.profiles.items
            and self.controls
            and not self.busy
            and not self.pending
        ):
            p = self.profiles.items[name]
            self.submit(p.values)
            self.prefs()["last"] = name
            self.persist()
            self.refresh_profiles(name)

    def manage(self):
        menu = QMenu(self)
        menu.addAction("Import JSON…", self.import_file)
        for name in self.profiles.items:
            sub = menu.addMenu(name)
            for s in ("Rename", "Duplicate", "Export", "Delete"):
                sub.addAction(s, partial(self.modify, name, s))
        menu.exec(self.more.mapToGlobal(self.more.rect().bottomLeft()))
        menu.deleteLater()

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import profile", "", "JSON (*.json)"
        )
        if path:
            p = self.profiles.read_file(Path(path))
            if p.name in self.profiles.items:
                p.name, ok = QInputDialog.getText(
                    self, "Name already exists", "New name"
                )
                if not ok:
                    return
            self.profiles.put(p)
            self.refresh_profiles()

    def modify(self, name, action):
        p = self.profiles.items[name]
        new = ""
        if action == "Export":
            path, _ = QFileDialog.getSaveFileName(
                self, "Export profile", "profile.json", "JSON (*.json)"
            )
            if path:
                self.profiles.export(name, Path(path))
            return
        if action == "Delete":
            if (
                QMessageBox.question(self, "Delete profile", f"Delete {name}?")
                != QMessageBox.Yes
            ):
                return
            self.profiles.delete(name)
        else:
            new, ok = QInputDialog.getText(
                self,
                action,
                "Profile name",
                text=name + (" copy" if action == "Duplicate" else ""),
            )
            if not ok:
                return
            new = new.strip()
            self.profiles.put(
                Profile(new, p.camera, p.values), name if action == "Rename" else None
            )
        if action != "Duplicate":
            for prefs in self.cfg["cameras"].values():
                if isinstance(prefs, dict):
                    for key in ("last", "default"):
                        if prefs.get(key) == name:
                            prefs[key] = new
            self.persist()
        self.refresh_profiles()

    def update_tray(self):
        self.tray.setVisible(
            bool(self.cfg.get("tray")) and QSystemTrayIcon.isSystemTrayAvailable()
        )

    def changeEvent(self, event):
        super().changeEvent(event)
        if (
            event.type() == event.Type.WindowStateChange
            and self.isMinimized()
            and self.cfg.get("hide")
            and self.tray.isVisible()
            and QSystemTrayIcon.isSystemTrayAvailable()
        ):
            QTimer.singleShot(0, self.hide)

    def reveal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        self.preview.stop()
        self.flush()
        if self.busy and self.pending:
            self.manager.submit("adjust", self.pending.copy())
            self.pending.clear()
        self.tray.hide()
        self.scan.stop()
        self.manager.finished.disconnect(self.done)
        self.manager.close()
        event.accept()

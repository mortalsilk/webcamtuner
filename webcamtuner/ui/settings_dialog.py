from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QSystemTrayIcon,
)

from webcamtuner.utils.config import autostart


def settings(w):
    dialog = QDialog(w)
    dialog.setWindowTitle("Settings")
    layout = QFormLayout(dialog)
    checks = {}
    for key, label in [
        ("light", "Light theme"),
        ("tray", "Show system tray icon"),
        ("hide", "Minimize to tray"),
        ("login", "Start on login"),
        ("minimized", "Start minimized"),
    ]:
        box = QCheckBox(label)
        box.setChecked(bool(w.cfg.get(key)))
        if key in ("tray", "hide") and not QSystemTrayIcon.isSystemTrayAvailable():
            box.setEnabled(False)
            box.setToolTip("System tray unavailable on this desktop")
        if key == "login" and w.demo:
            box.setEnabled(False)
        checks[key] = box
        layout.addRow(box)
    if checks["hide"].isEnabled():
        checks["hide"].setEnabled(checks["tray"].isChecked())
        checks["tray"].toggled.connect(checks["hide"].setEnabled)
    prefs = None
    if w.cam:
        prefs = w.prefs()
        layout.addRow(QLabel(w.cam.name))
        default = QComboBox()
        default.addItem("Last applied profile", "")
        for name in w.profiles.items:
            default.addItem(name, name)
        default.setCurrentIndex(max(0, default.findData(prefs.get("default", ""))))
        layout.addRow("Default profile", default)
        launch = QCheckBox("Restore on launch")
        reconnect = QCheckBox("Restore on reconnect")
        launch.setChecked(bool(prefs.get("launch")))
        reconnect.setChecked(bool(prefs.get("reconnect")))
        layout.addRow(launch)
        layout.addRow(reconnect)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addRow(buttons)
    if dialog.exec():
        if not w.demo:
            autostart(checks["login"].isChecked())
        w.cfg.update({k: b.isChecked() for k, b in checks.items()})
        if prefs is not None:
            prefs.update(
                default=default.currentData(),
                launch=launch.isChecked(),
                reconnect=reconnect.isChecked(),
            )
        w.persist()
        w.theme()
        w.update_tray()

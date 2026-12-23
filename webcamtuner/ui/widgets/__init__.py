from pathlib import Path

from PySide6.QtCore import QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QWidget,
)

from webcamtuner.core.control_parser import dependency

ROOT = Path(__file__).resolve().parents[2] / "resources"


def icon(name):
    return QIcon(str(ROOT / "icons" / (name + ".svg")))


def button(text, slot, tip="", symbol=None):
    b = QPushButton(text)
    if symbol:
        b.setIcon(icon(symbol))
    b.setToolTip(tip or text)
    b.setAccessibleName(tip or text)
    b.clicked.connect(slot)
    return b


class Slider(QSlider):
    def wheelEvent(self, e):
        e.ignore()

    def paintEvent(self, e):
        super().paintEvent(e)
        x = 8 + round((self.width() - 16) * self.marker)
        p = QPainter(self)
        p.setPen(QPen(QColor("#8196b1"), 2))
        p.drawLine(x, self.height() // 2 + 9, x, self.height() // 2 + 12)
        p.end()


class Switch(QCheckBox):
    def __init__(self):
        super().__init__()
        self.setFixedSize(38, 24)

    def hitButton(self, p):
        return self.rect().contains(p)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.4)
        p.setPen(QPen(QColor("#a3c2ff"), 1) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor("#4488eb" if self.isChecked() else "#647183"))
        p.drawRoundedRect(QRectF(1, 2, 36, 20), 10, 10)
        p.setBrush(QColor("white"))
        p.drawEllipse(19 if self.isChecked() else 4, 5, 14, 14)
        p.end()


class Number(QAbstractSpinBox):
    changed = Signal(int)

    def __init__(self, c):
        super().__init__()
        self.c = c
        self.setAlignment(Qt.AlignCenter)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.setFixedWidth(max(60, 18 + max(len(str(v)) for v in (c.low, c.high)) * 9))
        self.editingFinished.connect(lambda: self.stepBy(0))

    def stepEnabled(self):
        return self.StepEnabledFlag.StepUpEnabled | self.StepEnabledFlag.StepDownEnabled

    def stepBy(self, n):
        try:
            v = int(self.lineEdit().text())
        except ValueError:
            v = self.current
        v = self.c.valid(v + n * self.c.step)
        if v != self.current:
            self.changed.emit(v)
        self.display(v)

    def display(self, v):
        self.current = v
        self.lineEdit().setText(str(v))

    def wheelEvent(self, e):
        e.ignore()


LABELS = {
    "white_balance_automatic": "Automatic",
    "white_balance_temperature_auto": "Automatic",
    "white_balance_temperature": "Temperature",
    "auto_exposure": "Exposure mode",
    "exposure_auto": "Exposure mode",
    "exposure_time_absolute": "Exposure time",
    "exposure_absolute": "Exposure time",
    "exposure_dynamic_framerate": "Dynamic frame rate",
    "power_line_frequency": "Power line frequency",
    "backlight_compensation": "Backlight compensation",
}
TIPS = {
    "brightness": "Adjust the overall light level.",
    "contrast": "Change the difference between shadows and highlights.",
    "saturation": "Adjust color intensity.",
    "sharpness": "Control edge enhancement.",
    "gain": "Amplify the sensor signal. Higher gain can add noise.",
    "gamma": "Adjust midtone brightness.",
    "hue": "Shift the colors of the image.",
    "Temperature": "Adjust the white point in kelvin.",
    "Automatic": "Let the camera set white balance.",
    "Exposure time": "Longer exposures brighten the image and can blur motion.",
    "Exposure mode": "Choose which exposure settings the camera controls.",
    "Power line frequency": "Reduce flicker under artificial lighting.",
    "Dynamic frame rate": "Allow lower frame rates for longer exposures.",
    "Backlight compensation": "Brighten subjects against a bright background.",
}


class Row(QWidget):
    def __init__(self, c, change, finish):
        super().__init__()
        self.c = c
        self.send = lambda v: change(c.name, v)
        box = QHBoxLayout(self)
        box.setContentsMargins(0, 3, 0, 3)
        label = LABELS.get(c.name, c.name.replace("_", " ").capitalize())
        self.tip = TIPS.get(
            c.name, TIPS.get(label, "Adjust " + label.lower() + " on the camera.")
        )
        title = QLabel(label)
        title.setWordWrap(True)
        title.setMinimumWidth(118)
        box.addWidget(title, 1)
        self.slider = None
        if c.kind in ("menu", "intmenu"):
            self.field = QComboBox()
            for v, s in c.menu.items():
                self.field.addItem(s, v)
            self.field.activated.connect(lambda i: self.send(self.field.itemData(i)))
            self.field.setMaximumWidth(228)
        elif c.kind == "bool" or (c.low, c.high) == (0, 1):
            self.field = Switch()
            self.field.clicked.connect(lambda x: self.send(int(x)))
        else:
            self.slider = s = Slider(Qt.Horizontal)
            s.setMinimumHeight(28)
            self.steps = (c.high - c.low) // c.step
            s.setRange(0, min(self.steps, 1000000))
            s.marker = (c.default - c.low) / max(1, c.high - c.low)
            self.field = Number(c)
            self.field.changed.connect(self.edit)
            s.valueChanged.connect(
                lambda n: self.edit(
                    c.low + c.step * round(n * self.steps / max(1, s.maximum()))
                )
            )
            s.sliderReleased.connect(finish)
            for x in (c.low, s, c.high):
                if x is s:
                    box.addWidget(s, 2)
                else:
                    l = QLabel(str(x))
                    l.setObjectName("limit")
                    box.addWidget(l)
            s.setAccessibleName(label)
        self.field.setAccessibleName(label)
        box.addWidget(self.field)
        self.reset = button(
            "", lambda: self.edit(c.default), f"Reset {label} to {c.default}", "reset"
        )
        self.reset.setObjectName("quiet")
        box.addWidget(self.reset)

    def edit(self, v):
        self.display(v)
        self.send(v)

    def display(self, v):
        with QSignalBlocker(self.field):
            if self.slider is not None:
                with QSignalBlocker(self.slider):
                    self.slider.setValue(
                        round(
                            (v - self.c.low)
                            * self.slider.maximum()
                            / max(1, self.steps * self.c.step)
                        )
                    )
                if not self.field.hasFocus():
                    self.field.display(v)
            elif isinstance(self.field, Switch):
                self.field.setChecked(bool(v))
            else:
                self.field.setCurrentIndex(self.field.findData(v))

    def sync(self, c, controls, pending):
        enabled = c.writable and not dependency(c, controls)
        self.setEnabled(enabled)
        self.setToolTip(
            self.tip
            + (
                "  " + (c.flags or "Controlled by automatic mode")
                if not enabled
                else ""
            )
        )
        if not pending:
            self.display(c.value)

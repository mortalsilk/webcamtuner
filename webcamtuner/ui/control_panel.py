from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .widgets import Row


class Panel(QScrollArea):
    def __init__(self, change, finish):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.change, self.finish = change, finish
        self.rows = {}
        self.signature = None
        self.render({}, set())

    def render(self, controls, pending):
        sig = [
            (k, c.kind, c.low, c.high, c.step, c.default, list(c.menu.items()))
            for k, c in controls.items()
        ]
        if sig != self.signature:
            self.signature = sig
            self.rows = {}
            body = QWidget()
            layout = QVBoxLayout(body)
            layout.setContentsMargins(0, 0, 6, 0)
            layout.setSpacing(12)
            if not controls:
                msg = QLabel(
                    "No camera selected\n\nConnect a webcam and refresh the device list."
                )
                msg.setObjectName("empty")
                layout.addWidget(msg)
            groups = {
                "Image": [],
                "White balance": [],
                "Exposure": [],
                "Focus": [],
                "Advanced settings": [],
            }
            for k in controls:
                group = (
                    "Image"
                    if k
                    in (
                        "brightness",
                        "contrast",
                        "saturation",
                        "sharpness",
                        "gain",
                        "gamma",
                        "hue",
                    )
                    else "White balance"
                    if "white_balance" in k
                    else "Exposure"
                    if "exposure" in k
                    else "Focus"
                    if "focus" in k
                    else "Advanced settings"
                )
                groups[group].append(k)
            for title, keys in groups.items():
                if not keys:
                    continue
                card = QFrame()
                card.setObjectName("card")
                box = QVBoxLayout(card)
                box.setContentsMargins(16, 12, 16, 12)
                box.setSpacing(2)
                if title.startswith("Advanced"):
                    heading = QPushButton("Show advanced settings")
                    heading.setCheckable(True)
                    heading.toggled.connect(card.setVisible)
                    heading.toggled.connect(
                        lambda on, b=heading: b.setText(
                            ("Hide" if on else "Show") + " advanced settings"
                        )
                    )
                    layout.addWidget(heading)
                    card.hide()
                else:
                    heading = QLabel(title.upper())
                    heading.setObjectName("section")
                    box.addWidget(heading)
                for k in sorted(keys, key=lambda k: 0 if "auto" in k else 1):
                    self.rows[k] = row = Row(controls[k], self.change, self.finish)
                    box.addWidget(row)
                layout.addWidget(card)
            layout.addStretch()
            self.setWidget(body)
        for k, r in self.rows.items():
            r.sync(controls[k], controls, k in pending)

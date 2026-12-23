from copy import deepcopy

from webcamtuner.models import Camera, Control

from .control_parser import dependency


class Demo:
    def __init__(self):
        self.cameras = [
            Camera("demo-usb", "C270 HD Webcam", "demo:0", "USB"),
            Camera("demo-laptop", "Integrated Camera", "demo:1", "Integrated"),
        ]
        self.data = {}
        for i, cam in enumerate(self.cameras):
            state = {}
            for name, lo, hi, step, d in [
                ("brightness", 0, 255, 1, 128),
                ("contrast", 0, 255, 1, 32),
                ("saturation", 0, 255, 1, 32),
                ("sharpness", 0, 255, 1, 24),
                ("gain", 0, 255, 1, 0),
                ("white_balance_temperature", 0, 10000, 10, 4000),
                ("exposure_time_absolute", 1, 10000, 1, 156),
            ]:
                if i and name == "gain":
                    continue
                if i and name == "brightness":
                    lo, hi, d = -64, 64, 0
                state[name] = Control(name, "int", lo, hi, step, d, d)
            for name, d in [
                ("white_balance_automatic", 1),
                ("backlight_compensation", 1),
                ("exposure_dynamic_framerate", 0),
            ]:
                state[name] = Control(name, "bool", 0, 1, 1, d, d)
            state["auto_exposure"] = Control(
                "auto_exposure",
                "menu",
                0,
                3,
                1,
                3,
                3,
                {1: "Manual Mode", 3: "Aperture Priority Mode"},
            )
            state["power_line_frequency"] = Control(
                "power_line_frequency",
                "menu",
                0,
                2,
                1,
                2,
                2,
                {0: "Disabled", 1: "50 Hz", 2: "60 Hz"},
            )
            self.data[cam.key] = state

    def discover(self):
        return self.cameras

    def read(self, cam):
        state = deepcopy(self.data[cam.key])
        for c in state.values():
            c.flags = "inactive" if dependency(c, state) else ""
        return state

    def write(self, cam, changes):
        for k, v in changes.items():
            self.data[cam.key][k].value = v

    def formats(self, cam):
        return [(1280, 720), (640, 480)]

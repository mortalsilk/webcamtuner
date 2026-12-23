import json
import re
from dataclasses import asdict

from webcamtuner.models import Profile
from webcamtuner.utils.config import load, save

PRESETS = {
    "Natural": {},
    "Low Light": {"brightness": 0.05, "gain": 0.08, "contrast": -0.02},
    "High Contrast": {"contrast": 0.09, "sharpness": 0.04},
    "Warm": {"white_balance_temperature": 0.06},
    "Cool": {"white_balance_temperature": -0.06},
    "Video Call": {
        "brightness": 0.035,
        "contrast": 0.025,
        "saturation": 0.02,
        "sharpness": 0.02,
    },
}


def preset(name, controls):
    result = {}
    for k, c in controls.items():
        if (
            k
            in {
                "brightness",
                "gain",
                "saturation",
                "contrast",
                "sharpness",
                "gamma",
                "hue",
            }
            and c.writable
        ):
            result[k] = c.valid(
                c.default + round((c.high - c.low) * PRESETS[name].get(k, 0))
            )
    if "white_balance_temperature" in controls:
        c = controls["white_balance_temperature"]
        for k in ("white_balance_automatic", "white_balance_temperature_auto"):
            if k in controls:
                result[k] = 0 if name in ("Warm", "Cool") else controls[k].default
        if name in ("Warm", "Cool") or not any(
            result.get(key)
            for key in ("white_balance_automatic", "white_balance_temperature_auto")
        ):
            result[c.name] = c.valid(
                c.default + round((c.high - c.low) * PRESETS[name].get(c.name, 0))
            )
    return result


def decode(data):
    if not isinstance(data, dict):
        raise TypeError("Invalid profile")
    name, source, vals = (data.get(k) for k in ("name", "camera", "values"))
    if (
        not isinstance(name, str)
        or not name.strip()
        or len(name) > 100
        or not isinstance(source, str)
        or not isinstance(vals, dict)
        or not vals
        or not all(
            re.fullmatch(r"[a-zA-Z0-9_]+", k) and type(v) is int
            for k, v in vals.items()
        )
    ):
        raise ValueError("Invalid profile name or control data.")
    return Profile(name.strip(), source, vals)


class Profiles:
    def __init__(self, path):
        self.path = path
        self.items = {}
        data = load(path).get("profiles", [])
        for record in data if isinstance(data, list) else []:
            try:
                p = decode(record)
            except (ValueError, TypeError):
                continue
            self.items[p.name] = p

    def commit(self, items):
        save(self.path, {"version": 1, "profiles": [asdict(p) for p in items.values()]})
        self.items = items

    def put(self, profile, replace=None):
        p = decode(asdict(profile))
        if p.name in self.items and p.name != replace:
            raise ValueError("That name is already in use.")
        items = self.items.copy()
        items.pop(replace, None)
        self.commit({**items, p.name: p})

    def delete(self, name):
        self.commit({k: p for k, p in self.items.items() if k != name})

    def export(self, name, path):
        save(path, {"version": 1, **asdict(self.items[name])})

    def read_file(self, path):
        data = json.loads(path.read_text())
        if not isinstance(data, dict) or data.get("version") != 1:
            raise ValueError("Unsupported profile version")
        return decode(data)

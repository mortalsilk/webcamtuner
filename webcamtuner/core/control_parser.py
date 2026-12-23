import re

from webcamtuner.models import Control


def parse_controls(output: str) -> dict[str, Control]:
    result = {}
    current = None
    for line in output.splitlines():
        item = re.match(r"\s*(-?\d+):\s*(.+)", line)
        if item and current and current.kind in ("menu", "intmenu"):
            current.menu[int(item[1])] = item[2].strip()
            continue
        current = None
        match = re.match(r"\s*(\w+)\s+0x[\da-fA-F]+\s+\((\w+)\)\s*:\s*(.*)", line)
        if not match:
            continue
        key, kind, data = match.groups()
        if kind not in ("int", "bool", "menu", "intmenu", "int64"):
            continue
        fields = {k: int(v) for k, v in re.findall(r"(\w+)=(-?\d+)", data)}
        if not {"default", "value"} <= fields.keys():
            continue
        if kind != "bool" and not {"min", "max"} <= fields.keys():
            continue
        lo, hi = fields.get("min", 0), fields.get("max", 1)
        if hi < lo:
            continue
        current = Control(
            key,
            kind,
            lo,
            hi,
            max(1, fields.get("step", 1)),
            fields["default"],
            fields["value"],
            flags=data.partition("flags=")[2],
        )
        result[key] = current
    return result


def resolutions(output: str) -> list[tuple[int, int]]:
    return sorted(
        {
            (int(w), int(h))
            for w, h in re.findall(r"Size: Discrete (\d+)x(\d+)", output)
        },
        reverse=True,
    )


def values(controls):
    return {k: c.value for k, c in controls.items() if c.writable}


def dependency(c, controls):
    if c.name == "white_balance_temperature":
        return any(
            controls[k].value
            for k in ("white_balance_automatic", "white_balance_temperature_auto")
            if k in controls
        )
    if c.name in ("exposure_time_absolute", "exposure_absolute"):
        return any(
            controls[k].value in (0, 3)
            for k in ("auto_exposure", "exposure_auto")
            if k in controls
        )
    if c.name == "focus_absolute":
        return any(
            controls[k].value
            for k in ("focus_automatic_continuous", "focus_auto", "auto_focus")
            if k in controls
        )
    return False


MODES = {
    "auto_exposure",
    "exposure_auto",
    "white_balance_automatic",
    "white_balance_temperature_auto",
    "focus_automatic_continuous",
    "focus_auto",
    "auto_focus",
    "autogain",
    "gain_automatic",
}

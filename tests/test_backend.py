import subprocess
from types import SimpleNamespace

import pytest

from webcamtuner.core import v4l2_backend as vb
from webcamtuner.core.control_parser import dependency, parse_controls, resolutions
from webcamtuner.core.demo_backend import Demo

SAMPLE = """
User Controls
 brightness 0x00980900 (int) : min=-64 max=64 step=2 default=0 value=-6
 white_balance_automatic 0x0098090c (bool) : default=1 value=1
 white_balance_temperature 0x0098091a (int) : min=1000 max=9000 step=10 default=4000 value=4310 flags=inactive
 auto_exposure 0x009a0901 (menu) : min=0 max=3 default=3 value=3 (Aperture Priority Mode)
     1: Manual Mode
     3: Aperture Priority Mode
 sensor 0x009a0902 (int) : min=0 max=123 step=1 default=0 value=14 flags=read-only, volatile
 broken 0x009a0903 (int) : value=1
"""


def test_parse():
    cs = parse_controls(SAMPLE)
    assert len(cs) == 5
    assert cs["brightness"].value == -6
    assert cs["white_balance_automatic"].high == 1
    assert not cs["white_balance_temperature"].writable
    assert not cs["sensor"].writable
    assert cs["auto_exposure"].menu == {1: "Manual Mode", 3: "Aperture Priority Mode"}
    assert resolutions("Size: Discrete 640x480\nSize: Discrete 640x480") == [(640, 480)]


@pytest.mark.parametrize("number,expected", [(-99, -64), (99, 64), (-3, -2), (0, 0)])
def test_steps(number, expected):
    assert parse_controls(SAMPLE)["brightness"].valid(number) == expected


def test_invalid_menu():
    with pytest.raises(ValueError):
        parse_controls(SAMPLE)["auto_exposure"].valid(2)


def test_discovery(monkeypatch):
    nodes = {
        "/dev/video0": ":capture:",
        "/dev/video1": ":",
        "/dev/video2": ":video_output:",
        "/dev/video3": ":capture:",
    }
    monkeypatch.setattr(vb.Path, "glob", lambda *a: [])
    monkeypatch.setattr(
        vb.pyudev.Devices,
        "from_device_file",
        lambda ctx, p: SimpleNamespace(
            properties={
                "ID_V4L_CAPABILITIES": nodes[p],
                "ID_PATH": "stable" + p[-1],
                "ID_BUS": "usb",
            },
            attributes=SimpleNamespace(asstring=lambda k: "0"),
        ),
    )

    def fake(*args):
        if args[0] == "--list-devices":
            return "\n".join(nodes)
        assert args[1] in ("/dev/video0", "/dev/video3")
        return "Card type : Integrated Camera\n Video Capture\n Device Caps :\n " + (
            "Video Capture" if args[1].endswith("0") else "Metadata Capture"
        )

    monkeypatch.setattr(vb, "run", fake)
    cs = vb.Backend().discover()
    assert (
        len(cs) == 1 and cs[0].kind == "Integrated" and cs[0].key.endswith("stable0:0")
    )


@pytest.mark.parametrize(
    "msg", ["Permission denied", "Device or resource busy", "No such device"]
)
def test_errors(monkeypatch, msg):
    def fake(cmd, **kwargs):
        assert isinstance(cmd, list) and not kwargs.get("shell") and kwargs["timeout"]
        return subprocess.CompletedProcess(cmd, 1, "", msg)

    monkeypatch.setattr(subprocess, "run", fake)
    with pytest.raises(vb.HardwareError):
        vb.run("-d", "/dev/video2", "--info")


def test_timeout(monkeypatch):
    def fake(*a, **kw):
        raise subprocess.TimeoutExpired("test", 3)

    monkeypatch.setattr(subprocess, "run", fake)
    with pytest.raises(vb.HardwareError, match="timed out"):
        vb.run("--list-devices")


def test_apply_order_and_compatibility():
    b = Demo()
    cam = b.cameras[0]
    cs, before, notes = vb.apply(
        b,
        cam,
        {
            "white_balance_temperature": 5004,
            "white_balance_automatic": 0,
            "missing": 3,
            "brightness": 400,
            "auto_exposure": 2,
        },
    )
    assert cs["white_balance_temperature"].value == 5000
    assert cs["brightness"].value == 255 and len(notes) == 4
    assert before["brightness"] == 128
    assert dependency(cs["exposure_time_absolute"], cs)
    cs, _, _ = vb.apply(b, cam, {"auto_exposure": 1, "exposure_time_absolute": 600})
    assert cs["exposure_time_absolute"].value == 600
    cs, _, _ = vb.apply(b, cam, before)
    assert cs["brightness"].value == 128


def test_readback_and_cancel():
    b = Demo()
    b.write = lambda *a: None
    assert vb.apply(b, b.cameras[0], {"gain": 10})[2]
    with pytest.raises(vb.HardwareError):
        vb.apply(b, b.cameras[0], {"gain": 10}, lambda: False)


def test_command_array(monkeypatch):
    monkeypatch.setattr(
        vb.pyudev.Devices, "from_device_file", lambda *a: SimpleNamespace(properties={})
    )
    calls = []
    monkeypatch.setattr(vb, "run", lambda *a: calls.append(a))
    vb.Backend().write(Demo().cameras[0], {"contrast": 13, "gain": 4})
    assert calls == [("-d", "demo:0", "--set-ctrl=contrast=13,gain=4")]


def test_recycled_device_node(monkeypatch):
    monkeypatch.setattr(
        vb.pyudev.Devices,
        "from_device_file",
        lambda *a: SimpleNamespace(
            properties={"ID_PATH": "new-port"},
            attributes=SimpleNamespace(asstring=lambda k: "0"),
        ),
    )
    monkeypatch.setattr(
        vb, "run", lambda *a: pytest.fail("Unexpected write to a replacement camera")
    )
    with pytest.raises(vb.HardwareError, match="changed"):
        vb.Backend().write(Demo().cameras[0], {"gain": 9})


def test_mode_undo_recovers_manual_value():
    b = Demo()
    cam = b.cameras[0]
    vb.apply(b, cam, {"white_balance_automatic": 0, "white_balance_temperature": 5100})
    _, before, _ = vb.apply(b, cam, {"white_balance_automatic": 1})
    assert before == {"white_balance_automatic": 0, "white_balance_temperature": 5100}
    assert vb.apply(b, cam, before)[0]["white_balance_temperature"].value == 5100


def test_real_subprocess_boundary(tmp_path, monkeypatch):
    import os

    cli = tmp_path / "v4l2-ctl"
    cli.write_text("""#!/usr/bin/env python3
from pathlib import Path
import sys
state=Path(__file__).with_name("brightness")
assert sys.argv[1:3]==["-d","demo:0"]
if sys.argv[3]=="--list-ctrls-menus":
    v=state.read_text() if state.exists() else "128"
    print("brightness 0x00980900 (int) : min=0 max=255 step=1 default=128 value="+v)
else:
    assert sys.argv[3].startswith("--set-ctrl=brightness=")
    state.write_text(sys.argv[3].split("=")[-1])
""")
    cli.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path) + ":" + os.environ["PATH"])
    monkeypatch.setattr(
        vb.pyudev.Devices, "from_device_file", lambda *a: SimpleNamespace(properties={})
    )
    cs, before, notes = vb.apply(vb.Backend(), Demo().cameras[0], {"brightness": 161})
    assert (cs["brightness"].value, before, notes) == (161, {"brightness": 128}, [])

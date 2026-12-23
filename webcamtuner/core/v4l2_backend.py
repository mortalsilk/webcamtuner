import os
import re
import subprocess
from pathlib import Path

import pyudev

from webcamtuner.models import Camera

from .control_parser import MODES, dependency, parse_controls, resolutions


class HardwareError(Exception):
    pass


def run(*args: str) -> str:
    try:
        p = subprocess.run(
            ["v4l2-ctl", *args],
            check=False,
            capture_output=True,
            text=True,
            errors="replace",
            env={**os.environ, "LC_ALL": "C"},
            timeout=3,
        )
    except subprocess.TimeoutExpired:
        raise HardwareError("Camera command timed out. Refresh and try again.")
    except FileNotFoundError:
        raise HardwareError("Install v4l-utils to access your camera.")
    except OSError as e:
        raise HardwareError(str(e))
    if p.returncode:
        msg = (p.stderr or p.stdout).strip()
        if "Permission denied" in msg:
            raise HardwareError(
                "Permission denied. Check camera access and video group membership."
            )
        if "busy" in msg.lower():
            raise HardwareError(
                "Camera busy. Another application may have exclusive access."
            )
        raise HardwareError(msg[:240] or "Camera unavailable. Check the connection.")
    return p.stdout


def identify(path, props, index, name, bus):
    serial = props.get("ID_SERIAL_SHORT")
    key = props.get("ID_SERIAL") if serial else None
    if not key:
        location = props.get("ID_PATH") or bus or path
        key = f"{props.get('ID_SERIAL') or name}@{location}"
    kind = (
        "Integrated"
        if re.search("integrated|built.in|internal", name, re.IGNORECASE)
        else ("USB" if props.get("ID_BUS") == "usb" else "")
    )
    return Camera(f"{key}:{index}", name, path, kind)


class Backend:
    def discover(self) -> list[Camera]:
        ctx = pyudev.Context()
        cameras = []
        errors = []
        try:
            paths = set(re.findall(r"/dev/video\d+", run("--list-devices")))
        except HardwareError as e:
            if "Install" in str(e):
                raise
            paths = set()
        paths.update(str(p) for p in Path("/dev").glob("video[0-9]*"))
        for path in sorted(paths):
            try:
                dev = pyudev.Devices.from_device_file(ctx, path)
                props = dev.properties
                if (
                    "ID_V4L_CAPABILITIES" in props
                    and ":capture:" not in props["ID_V4L_CAPABILITIES"]
                ):
                    continue
                try:
                    info = run("-d", path, "--info")
                except HardwareError:
                    if ":capture:" not in props.get("ID_V4L_CAPABILITIES", ""):
                        raise
                    name = props.get("ID_V4L_PRODUCT") or props.get("ID_MODEL") or path
                    cameras.append(
                        identify(
                            path, props, dev.attributes.asstring("index"), name, ""
                        )
                    )
                    continue
                caps = info.split("Device Caps")[-1]
                if (
                    not re.search(r"^\s*Video Capture\b", caps, re.MULTILINE)
                    or "Memory-to-Memory" in caps
                ):
                    continue

                def field(label, info=info):
                    m = re.search(label + r"\s*:\s*(.+)", info)
                    return m[1].strip() if m else ""

                cameras.append(
                    identify(
                        path,
                        props,
                        dev.attributes.asstring("index"),
                        field("Card type") or path,
                        field("Bus info"),
                    )
                )
            except (OSError, KeyError, pyudev.DeviceNotFoundError, HardwareError) as e:
                errors.append(str(e))
        if not cameras and errors:
            raise HardwareError(errors[0])
        return cameras

    def read(self, cam):
        controls = parse_controls(run("-d", cam.path, "--list-ctrls-menus"))
        if not controls:
            raise HardwareError("No compatible hardware controls were reported.")
        return controls

    def formats(self, cam):
        return resolutions(run("-d", cam.path, "--list-formats-ext"))

    def write(self, cam, changes):
        # A disconnected camera's node number can be recycled before udev delivers removal.
        try:
            dev = pyudev.Devices.from_device_file(pyudev.Context(), cam.path)
            props = dev.properties
            if (props.get("ID_PATH") or props.get("ID_SERIAL_SHORT")) and identify(
                cam.path, props, dev.attributes.asstring("index"), cam.name, ""
            ).key != cam.key:
                raise HardwareError(
                    "Camera changed. Refresh before adjusting settings."
                )
        except (OSError, KeyError, pyudev.DeviceNotFoundError):
            raise HardwareError("Camera disconnected. Reconnect and refresh.")
        run(
            "-d",
            cam.path,
            "--set-ctrl=" + ",".join(f"{k}={v}" for k, v in changes.items()),
        )


def apply(backend, cam, requested, active=lambda: True, reset=False):
    """Apply modes first. Every batch is followed by fresh values and flags."""
    controls = backend.read(cam)
    notes = []
    before = {}
    initial = {
        k: c.value
        for k, c in controls.items()
        if c.writable and not dependency(c, controls)
    }
    for modes in (True, False):
        batch = {}
        for k, v in requested.items():
            if (k in MODES) != modes:
                continue
            c = controls.get(k)
            if not c or not c.writable or dependency(c, controls):
                if not reset:
                    notes.append(k + " unavailable")
                continue
            try:
                target = c.valid(v)
            except ValueError:
                notes.append(k + " unsupported")
                continue
            if target != v:
                notes.append(k + " adjusted to range")
            if target != c.value:
                batch[k] = target
                if k in initial:
                    before[k] = initial[k]
        if batch:
            if not active():
                raise HardwareError("Camera changed")
            try:
                backend.write(cam, batch)
            except HardwareError as e:
                if len(batch) == 1:
                    notes.append(str(e))
                else:
                    for k, v in batch.items():
                        if not active():
                            raise HardwareError("Camera changed")
                        try:
                            backend.write(cam, {k: v})
                        except HardwareError as err:
                            notes.append(f"{k}: {err}")
            controls = backend.read(cam)
            for k, v in batch.items():
                if k not in controls or controls[k].value != v:
                    notes.append(k + " did not match readback")
                    if k in before and k in controls and controls[k].value == before[k]:
                        before.pop(k)
    if any(k in MODES for k in before):
        for k, v in initial.items():
            if k in controls and (
                dependency(controls[k], controls) or not controls[k].writable
            ):
                before[k] = v
    return controls, before, notes

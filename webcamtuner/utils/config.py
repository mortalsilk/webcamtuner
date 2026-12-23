import json
import logging
import os
import tempfile
from logging.handlers import RotatingFileHandler
from pathlib import Path


def base(kind):
    default = {"CONFIG": ".config", "DATA": ".local/share", "STATE": ".local/state"}[
        kind
    ]
    return Path(os.getenv(f"XDG_{kind}_HOME") or Path.home() / default)


def folder(kind, demo=False):
    p = base(kind) / "webcamtuner"
    if demo:
        p = p / "demo"
    p.mkdir(parents=True, exist_ok=True)
    return p


def save(path, data):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def load(path):
    if not path.exists():
        return {}
    try:
        obj = json.loads(path.read_text())
        if isinstance(obj, dict) and obj.get("version") == 1:
            return obj
    except (ValueError, OSError):
        pass
    backup = path.with_suffix(".invalid-" + str(os.stat(path).st_mtime_ns))
    path.rename(backup)
    logging.getLogger(__name__).warning("Invalid data preserved as %s", backup)
    return {}


def setup_logging(demo):
    logging.basicConfig(
        level=logging.INFO,
        handlers=[
            RotatingFileHandler(
                folder("STATE", demo) / "app.log", maxBytes=200000, backupCount=2
            )
        ],
    )


def autostart(enabled):
    import sys

    p = base("CONFIG") / "autostart" / "webcamtuner.desktop"
    if enabled:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            '[Desktop Entry]\nType=Application\nName=webcamtuner\nExec="'
            + sys.executable.replace("%", "%%")
            + '" -m webcamtuner\nIcon=webcamtuner\n'
        )
    else:
        p.unlink(missing_ok=True)

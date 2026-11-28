"""File handling: reading, atomic writes and small JSON settings files."""
import hashlib
import json
import os
import tempfile
from pathlib import Path

from .i18n import _

SUFFIX = ".excalidraw"
EMPTY_SCENE = json.dumps(
    {"type": "excalidraw", "version": 2, "source": "gtkdraw", "elements": [],
     "appState": {"viewBackgroundColor": "#ffffff"}, "files": {}}, indent=2)


class InvalidScene(Exception):
    pass


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def disk_digest(path: Path):
    """SHA-256 of the file, or None if it does not exist."""
    try:
        return digest(path.read_bytes())
    except FileNotFoundError:
        return None


def parse_scene(text: str) -> dict:
    try:
        scene = json.loads(text)
    except ValueError as error:
        raise InvalidScene(_("Not valid JSON: {error}").format(error=error)) from error
    if (not isinstance(scene, dict) or scene.get("type") != "excalidraw"
            or not isinstance(scene.get("elements"), list)):
        raise InvalidScene(_("This file is not an Excalidraw drawing."))
    return scene


def read_scene(path: Path):
    """Return (text, digest). An empty file counts as an empty drawing."""
    data = path.read_bytes()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise InvalidScene(_("The file is not UTF-8 text.")) from error
    if not text.strip():
        return EMPTY_SCENE, digest(data)
    parse_scene(text)
    return text, digest(data)


def write_atomic(path: Path, data: bytes) -> str:
    """Write via a temporary file and rename, keeping the file mode."""
    target = Path(os.path.realpath(path))
    try:
        mode = target.stat().st_mode & 0o7777
    except FileNotFoundError:
        umask = os.umask(0)
        os.umask(umask)
        mode = 0o666 & ~umask
    fd, tmp = tempfile.mkstemp(prefix=".gtkdraw-", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return digest(data)


def unique_path(folder: Path, stem: str, suffix: str = SUFFIX) -> Path:
    candidate = folder / f"{stem}{suffix}"
    number = 2
    while candidate.exists():
        candidate = folder / f"{stem} {number}{suffix}"
        number += 1
    return candidate


def create_exclusive(path: Path, data: bytes):
    """Create path; never overwrites an existing file."""
    with open(path, "xb") as handle:
        handle.write(data)


class JsonFile:
    def __init__(self, path: Path, default):
        self.path = path
        try:
            self.data = json.loads(path.read_text("utf-8"))
            if not isinstance(self.data, type(default)):
                self.data = default
        except (OSError, ValueError):
            self.data = default

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(self.path, json.dumps(self.data, ensure_ascii=False, indent=2).encode())

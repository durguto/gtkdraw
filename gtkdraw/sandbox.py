"""What changes when GTKDraw runs inside a snap."""
import os
from pathlib import Path

from gi.repository import Gio, GLib

IN_SNAP = "SNAP" in os.environ


def home() -> Path:
    """The user's real home folder; inside a snap $HOME points into ~/snap."""
    return Path(os.environ.get("SNAP_REAL_HOME") or Path.home())


def trash(path: Path):
    """Move path to the trash. Raises GLib.Error or OSError on failure."""
    if not IN_SNAP:
        Gio.File.new_for_path(str(path)).trash(None)
        return
    # The user's trash is outside the snap's reach, so go through the Trash
    # portal. It only accepts regular files the app opened for writing, so a
    # folder is trashed file by file and the emptied folders are removed.
    if path.is_symlink():
        path.unlink()
    elif path.is_dir():
        for parent, dirs, files in os.walk(path, topdown=False):
            for name in files:
                _trash_entry(Path(parent, name))
            for name in dirs:
                entry = Path(parent, name)
                entry.unlink() if entry.is_symlink() else entry.rmdir()
        path.rmdir()
    else:
        _trash_entry(path)


def _trash_entry(path: Path):
    if path.is_symlink():
        path.unlink()
        return
    fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
    fd_list = Gio.UnixFDList.new_from_array([fd])  # takes ownership of fd
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    reply, _fds = bus.call_with_unix_fd_list_sync(
        "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
        "org.freedesktop.portal.Trash", "TrashFile", GLib.Variant("(h)", (0,)),
        GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, -1, fd_list, None)
    if reply.unpack()[0] != 1:
        raise OSError(f"the trash portal could not trash {path.name}")

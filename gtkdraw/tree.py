"""Folder tree model, kept in sync with the disk."""
import os
import re
from pathlib import Path

from gi.repository import Gio, GLib, GObject

from .i18n import _
from .search import SKIP_DIRS, fold
from .storage import SUFFIX


class Node(GObject.Object):
    def __init__(self, path: Path, folder: bool):
        super().__init__()
        self.path = path
        self.folder = folder
        self.children = None
        self._monitor = None
        self._source = 0

    @property
    def label(self):
        return self.path.name if self.folder else self.path.name.removesuffix(SUFFIX)

    @property
    def key(self):
        # natural order: "2" before "10"
        parts = [(0, int(p), "") if p.isdigit() else (1, 0, p)
                 for p in re.split(r"([0-9]+)", fold(self.label)) if p]
        return (not self.folder, parts, self.path.name)

    def load(self):
        if not self.folder:
            return None
        if self.children is None:
            self.children = Gio.ListStore.new(Node)
            self.refresh()
            try:
                self._monitor = Gio.File.new_for_path(str(self.path)).monitor_directory(
                    Gio.FileMonitorFlags.WATCH_MOVES, None)
                self._monitor.connect("changed", self._queue)
            except GLib.Error as error:
                print(_("Cannot watch folder: {error}").format(error=error.message))
        return self.children

    def _queue(self, *_):
        if not self._source:
            self._source = GLib.timeout_add(80, self._fire)

    def _fire(self):
        self._source = 0
        self.refresh()
        return GLib.SOURCE_REMOVE

    def _scan(self):
        found = {}
        try:
            with os.scandir(self.path) as entries:
                for entry in entries:
                    if entry.name.startswith("."):
                        continue
                    try:
                        folder = entry.is_dir()
                    except OSError:
                        continue
                    if entry.name not in SKIP_DIRS if folder else entry.name.endswith(SUFFIX):
                        found[entry.name] = folder
        except OSError:
            pass
        return found

    def refresh(self):
        """Apply only the difference, so expansion and selection survive."""
        if self.children is None:
            return
        found = self._scan()
        for index in reversed(range(self.children.get_n_items())):
            node = self.children.get_item(index)
            if found.get(node.path.name) != node.folder:
                node.close()
                self.children.remove(index)
            else:
                del found[node.path.name]
                node.refresh()
        for name, folder in found.items():
            node = Node(self.path / name, folder)
            index = 0
            while (index < self.children.get_n_items()
                   and self.children.get_item(index).key < node.key):
                index += 1
            self.children.insert(index, node)

    def close(self):
        if self._monitor:
            self._monitor.cancel()
            self._monitor = None
        if self._source:
            GLib.source_remove(self._source)
            self._source = 0
        if self.children is not None:
            for node in self.children:
                node.close()

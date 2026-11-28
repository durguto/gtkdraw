"""Sidebar: folder tree and search."""
import threading
from pathlib import Path

import gi

gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Graphene, Gtk, Pango  # noqa: E402

from .i18n import _  # noqa: E402
from .search import Index  # noqa: E402
from .tree import Node  # noqa: E402


class Sidebar(Gtk.Box):
    __gsignals__ = {
        "open-file": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "new-in": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "refocus": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "move-file": (GObject.SignalFlags.RUN_FIRST, None, (str, str)),
    }

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.root = None
        self._index = Index()
        self._token = 0
        self._selection = None
        self._tree = None

        self.entry = Gtk.SearchEntry(placeholder_text=_("Search all drawings"), hexpand=True,
                                     margin_start=8, margin_end=8, margin_top=4, margin_bottom=6)
        self.entry.set_search_delay(200)
        self.entry.connect("search-changed", lambda *_: self._search())
        self.entry.connect("stop-search", lambda *_: self.entry.set_text(""))
        self.entry.connect("activate", self._open_first_hit)
        self.append(self.entry)

        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._setup_row)
        factory.connect("bind", self._bind_row)
        factory.connect("unbind", lambda _f, item: item.get_child().set_list_row(None))
        self._list = Gtk.ListView(factory=factory)
        self._list.add_css_class("navigation-sidebar")
        self._list.connect("activate", lambda _l, pos: self._activate(pos))

        drop = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.MOVE)
        drop.connect("drop", lambda _d, value, *_: self._drop(value, self.root))
        self._list.add_controller(drop)

        self._results = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self._results.add_css_class("navigation-sidebar")
        self._results.connect("row-activated", lambda _b, row: self.emit("open-file", row.path))

        self._stack = Gtk.Stack(vexpand=True)
        for name, child in (("tree", self._list), ("results", self._results)):
            scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=child)
            self._stack.add_named(scroller, name)
        for name, icon, title in (("empty", "system-search-symbolic", _("No Results")),
                                  ("blank", "folder-symbolic", _("No Drawings Yet"))):
            page = Adw.StatusPage(icon_name=icon, title=title)
            page.add_css_class("compact")
            if name == "blank":
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                              halign=Gtk.Align.CENTER)
                for text, action in ((_("New Drawing"), "win.new"),
                                     (_("New Group…"), "win.new-folder")):
                    button = Gtk.Button(label=text, action_name=action)
                    button.add_css_class("pill")
                    box.append(button)
                page.set_child(box)
            self._stack.add_named(page, name)
        blank_click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        blank_click.connect("pressed", self._blank_menu)
        self._stack.add_controller(blank_click)
        self.append(self._stack)

    def set_root(self, root: Path):
        if self._tree:
            self._tree.close()
        self.root = root
        self._tree = Node(root, True)
        store = self._tree.load()
        store.connect("items-changed", lambda *_: self._update_stack())
        model = Gtk.TreeListModel.new(store, False, False, lambda node, *_: node.load())
        self._selection = Gtk.SingleSelection(model=model, autoselect=False, can_unselect=True)
        self._selection.set_selected(Gtk.INVALID_LIST_POSITION)
        self._list.set_model(self._selection)
        self._search()
        self._update_stack()

    def refresh(self):
        """Resync the tree and any search results with the disk."""
        if self._tree:
            self._tree.refresh()
            self._search()

    def _update_stack(self):
        if not self.entry.get_text().strip():
            blank = self._tree is not None and self._tree.children.get_n_items() == 0
            self._stack.set_visible_child_name("blank" if blank else "tree")

    def select_path(self, path):
        """Select path if it is visible; collapsed folders stay closed."""
        if self._selection is None:
            return
        for index in range(self._selection.get_n_items()):
            if self._selection.get_item(index).get_item().path == path:
                self._selection.set_selected(index)
                return
        self._selection.set_selected(Gtk.INVALID_LIST_POSITION)

    def reveal(self, path: Path):
        """Expand the parents of path (and path itself) and select it."""
        if self._selection is None or not path.is_relative_to(self.root):
            return
        index = 0
        while index < self._selection.get_n_items():
            row = self._selection.get_item(index)
            node = row.get_item()
            if node.folder and path.is_relative_to(node.path):
                row.set_expanded(True)
            index += 1
        self.select_path(path)

    def expanded(self):
        if self._selection is None:
            return []
        rows = [self._selection.get_item(i) for i in range(self._selection.get_n_items())]
        return [str(r.get_item().path) for r in rows if r.get_item().folder and r.get_expanded()]

    def expand(self, paths):
        wanted = set(paths)
        index = 0
        while self._selection is not None and index < self._selection.get_n_items():
            row = self._selection.get_item(index)
            if row.get_item().folder and str(row.get_item().path) in wanted:
                row.set_expanded(True)
            index += 1

    def _drop(self, value, folder):
        source = Path(value)
        if (folder is None or self.root is None or not source.is_absolute()
                or not source.is_relative_to(self.root) or not source.exists()
                or source.parent == folder or folder.is_relative_to(source)):
            return False
        self.emit("move-file", str(source), str(folder))
        return True

    def _setup_row(self, _factory, item):
        icon = Gtk.Image()
        label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE, hexpand=True)
        box = Gtk.Box(spacing=8)
        box.append(icon)
        box.append(label)
        add = Gtk.Button(icon_name="list-add-symbolic", valign=Gtk.Align.CENTER,
                         tooltip_text=_("New drawing in this group"), focus_on_click=False)
        add.add_css_class("flat")
        add.add_css_class("circular")
        add.add_css_class("row-add")
        add.connect("clicked", lambda *args: self.emit(
            "new-in", str(item.get_item().get_item().path)))
        box.append(add)
        expander = Gtk.TreeExpander(child=box)
        expander.icon, expander.label, expander.add = icon, label, add
        left = Gtk.GestureClick(button=Gdk.BUTTON_PRIMARY)
        left.connect("released", lambda _g, n, *_: n == 1 and (
            self._activate(item.get_position()), self.emit("refocus")))
        expander.add_controller(left)
        right = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        right.connect("pressed", lambda g, _n, x, y: (
            g.set_state(Gtk.EventSequenceState.CLAIMED), self._menu(item, expander, x, y)))
        expander.add_controller(right)
        drag = Gtk.DragSource(actions=Gdk.DragAction.MOVE)
        drag.connect("prepare", lambda *_: Gdk.ContentProvider.new_for_value(
            str(item.get_item().get_item().path)))
        expander.add_controller(drag)
        drop = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.MOVE)

        def hover(_target, *_):
            if item.get_item().get_item().folder:
                expander.add_css_class("drop-active")
            return Gdk.DragAction.MOVE

        def dropped(_target, value, *_):
            expander.remove_css_class("drop-active")
            node = item.get_item().get_item()
            return self._drop(value, node.path if node.folder else node.path.parent)

        drop.connect("enter", hover)
        drop.connect("leave", lambda *_: expander.remove_css_class("drop-active"))
        drop.connect("drop", dropped)
        expander.add_controller(drop)
        expander.add_css_class("file-row")
        item.set_child(expander)

    @staticmethod
    def _bind_row(_factory, item):
        row = item.get_item()
        node = row.get_item()
        expander = item.get_child()
        expander.set_list_row(row)
        expander.set_hide_expander(not node.folder)
        expander.icon.set_from_icon_name(
            "folder-symbolic" if node.folder else "image-x-generic-symbolic")
        expander.add.set_visible(node.folder)
        expander.label.set_text(node.label)
        expander.set_tooltip_text(node.path.name)

    def _activate(self, position):
        row = self._selection.get_item(position) if self._selection else None
        if row is None:
            return
        self._selection.set_selected(position)
        node = row.get_item()
        if node.folder:
            row.set_expanded(not row.get_expanded())
        else:
            self.emit("open-file", str(node.path))

    def selected_path(self):
        row = self._selection.get_selected_item() if self._selection else None
        return row.get_item().path if row else None

    def target_folder(self):
        """Folder that new items go into."""
        path = self.selected_path()
        if path is None or not path.exists():
            return self.root
        return path if path.is_dir() else path.parent

    def _menu(self, item, widget, x, y):
        self._selection.set_selected(item.get_position())
        node = item.get_item().get_item()
        self._popup(node.path, node.folder, widget, x, y)

    def _blank_menu(self, _gesture, _n, x, y):
        """Context menu for empty space, or for the row whose padding was hit."""
        widget = self._stack.pick(x, y, Gtk.PickFlags.DEFAULT)
        while widget is not None and widget is not self._stack:
            child = widget.get_first_child()
            if isinstance(child, Gtk.TreeExpander) and child.get_list_row():
                row = child.get_list_row()
                self._selection.set_selected(row.get_position())
                self._popup(row.get_item().path, row.get_item().folder, self._stack, x, y)
                return
            widget = widget.get_parent()
        if self._selection is not None:
            self._selection.set_selected(Gtk.INVALID_LIST_POSITION)
        self._popup(self.root, True, self._stack, x, y, blank=True)

    def _popup(self, path, folder, widget, x, y, blank=False):
        menu = Gio.Menu()

        def section(*entries):
            part = Gio.Menu()
            for text, action in entries:
                entry = Gio.MenuItem.new(text, None)
                entry.set_action_and_target_value(f"win.{action}", GLib.Variant("s", str(path)))
                part.append_item(entry)
            menu.append_section(None, part)

        if blank:
            if path is not None:
                section((_("New Drawing"), "new-in"), (_("New Group…"), "folder-in"))
                section((_("Show in Files"), "reveal"))
            part = Gio.Menu()
            part.append(_("Choose Another Folder…"), "win.choose-root")
            menu.append_section(None, part)
        elif folder:
            section((_("New Drawing"), "new-in"), (_("New Group…"), "folder-in"))
            section((_("Rename…"), "rename"), (_("Show in Files"), "reveal"))
        else:
            section((_("Rename…"), "rename"), (_("Duplicate"), "duplicate"),
                    (_("Show in Files"), "reveal"))
        if not blank:
            section((_("Move to Trash"), "trash"))
        # Parent the menu to the sidebar so it survives the row being removed.
        found, point = widget.compute_point(self, Graphene.Point().init(x, y))
        popover = Gtk.PopoverMenu.new_from_model(menu)
        popover.set_parent(self)
        popover.set_has_arrow(False)
        popover.set_halign(Gtk.Align.START)
        rect = Gdk.Rectangle()
        rect.x, rect.y = (int(point.x), int(point.y)) if found else (0, 0)
        rect.width = rect.height = 1
        popover.set_pointing_to(rect)

        def closed(*_):
            self.emit("refocus")
            # The action runs after "closed"; unparent a bit later.
            GLib.timeout_add(200, lambda: popover.unparent() or GLib.SOURCE_REMOVE)

        popover.connect("closed", closed)
        popover.popup()

    def focus_search(self):
        self.entry.grab_focus()
        self.entry.select_region(0, -1)

    def _search(self):
        self._token += 1
        token, query = self._token, self.entry.get_text().strip()
        if not query or self.root is None:
            self._update_stack()
            return

        def work():
            hits = self._index.search(self.root, query, lambda: token != self._token)
            GLib.idle_add(self._show_hits, token, hits)

        threading.Thread(target=work, daemon=True).start()

    def _show_hits(self, token, hits):
        if token != self._token:
            return GLib.SOURCE_REMOVE
        self._results.remove_all()
        for hit in hits:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=6,
                          margin_bottom=6)
            box.append(Gtk.Label(label=hit.path.stem, xalign=0,
                                 ellipsize=Pango.EllipsizeMode.MIDDLE))
            folder = str(hit.path.parent.relative_to(self.root))
            detail = hit.snippet or ("" if folder == "." else folder)
            if detail:
                label = Gtk.Label(label=detail, xalign=0, ellipsize=Pango.EllipsizeMode.END)
                label.add_css_class("caption")
                label.add_css_class("dim-label")
                box.append(label)
            row = Gtk.ListBoxRow(child=box, tooltip_text=str(hit.path.relative_to(self.root)))
            row.path = str(hit.path)
            click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
            click.connect("pressed", lambda g, _n, x, y, path=hit.path: (
                g.set_state(Gtk.EventSequenceState.CLAIMED),
                self._popup(path, False, g.get_widget(), x, y)))
            row.add_controller(click)
            self._results.append(row)
        self._stack.set_visible_child_name("results" if hits else "empty")
        return GLib.SOURCE_REMOVE

    def _open_first_hit(self, *_):
        row = self._results.get_row_at_index(0)
        if self._stack.get_visible_child_name() == "results" and row:
            self.emit("open-file", row.path)

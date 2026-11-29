"""Main window: sidebar and tabs."""
from pathlib import Path

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from . import __version__, sandbox, storage, theme
from .i18n import _
from .document import Document
from .sidebar import Sidebar


class Window(Adw.ApplicationWindow):
    def __init__(self, app, settings, library):
        super().__init__(application=app, title="GTKDraw")
        self.settings = settings
        self.library = library
        self._closing = False
        self._closed_paths = []
        self._menu_page = None
        self._watcher = theme.Watcher()
        self.set_default_size(*settings.data.get("size", [1280, 820]))
        self._build()
        self._actions()
        root = settings.data.get("root")
        if root and Path(root).is_dir():
            self._set_root(Path(root), remember=False)
            self.sidebar.expand(settings.data.get("expanded", []))
            for path in settings.data.get("open", []):
                if Path(path).is_file():
                    self.open_path(Path(path), select=path == settings.data.get("current"))
        self._refresh()

    def _build(self):
        self.sidebar = Sidebar()
        self.sidebar.connect("open-file", lambda _s, path: self.open_path(Path(path)))
        self.sidebar.connect("refocus", lambda *_: self._focus_canvas())
        self.sidebar.connect("new-in", lambda _s, folder: self._new_in(Path(folder)))
        self.sidebar.connect("move-file", lambda _s, source, folder: self._move(
            Path(source), Path(folder) / Path(source).name))
        # Pick up changes made by other programs when the window is focused.
        self.connect("notify::is-active", lambda *_: self.is_active() and self.sidebar.refresh())
        side_header = Adw.HeaderBar()
        self._side_title = Adw.WindowTitle(title="GTKDraw")
        side_header.set_title_widget(self._side_title)
        side_header.pack_start(Gtk.Button(
            icon_name="document-new-symbolic", action_name="win.new",
            tooltip_text=_("New drawing (Ctrl+N)")))
        side_header.pack_start(Gtk.Button(
            icon_name="folder-new-symbolic", action_name="win.new-folder",
            tooltip_text=_("New group (Ctrl+Shift+N)")))
        side_menu = Gio.Menu()
        side_menu.append(_("Choose Another Folder…"), "win.choose-root")
        side_header.pack_end(Gtk.MenuButton(icon_name="view-more-symbolic",
                                            menu_model=side_menu, tooltip_text=_("More")))
        side_view = Adw.ToolbarView(content=self.sidebar)
        side_view.add_top_bar(side_header)

        self.tabs = Adw.TabView()
        self.tabs.connect("notify::selected-page", self._on_selected)
        self.tabs.connect("close-page", self._on_close_page)
        self.tabs.connect("page-detached", lambda *_: self._refresh())
        self.tabs.connect("setup-menu", self._on_tab_menu)
        tab_menu = Gio.Menu()
        for group in (((_("Rename…"), "tab-rename"), (_("Show in Files"), "tab-reveal")),
                      ((_("Close Others"), "tab-close-others"), (_("Close"), "tab-close"))):
            part = Gio.Menu()
            for text, action in group:
                part.append(text, f"win.{action}")
            tab_menu.append_section(None, part)
        self.tabs.set_menu_model(tab_menu)
        # Leave Ctrl+Home/End to text editing on the canvas.
        self.tabs.remove_shortcuts(
            Adw.TabViewShortcuts.CONTROL_HOME | Adw.TabViewShortcuts.CONTROL_END
            | Adw.TabViewShortcuts.CONTROL_SHIFT_HOME | Adw.TabViewShortcuts.CONTROL_SHIFT_END)
        header = Adw.HeaderBar()
        self._title = Adw.WindowTitle(title="GTKDraw")
        header.set_title_widget(self._title)
        toggle = Gtk.ToggleButton(icon_name="sidebar-show-symbolic",
                                  tooltip_text=_("Sidebar (F9)"))
        header.pack_start(toggle)
        for icon, action, tip in (("edit-undo-symbolic", "undo", _("Undo (Ctrl+Z)")),
                                  ("edit-redo-symbolic", "redo", _("Redo (Ctrl+Shift+Z)"))):
            header.pack_start(Gtk.Button(icon_name=icon, action_name=f"win.{action}",
                                         tooltip_text=tip, focus_on_click=False))
        menu = Gio.Menu()
        for group in (
            ((_("Open File…"), "open"), (_("Save Now"), "save"), (_("Search All Drawings"), "search")),
            ((_("Grid"), "grid"), (_("Snap to Objects"), "snap"),
             (_("Canvas Background…"), "background"), (_("Drawing from Mermaid…"), "mermaid"),
             (_("Clear Canvas…"), "clear")),
            ((_("Keyboard Shortcuts"), "shortcuts"), (_("About GTKDraw"), "about")),
        ):
            part = Gio.Menu()
            for text, action in group:
                part.append(text, f"win.{action}")
            menu.append_section(None, part)
        header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                       primary=True, tooltip_text=_("Main menu")))
        header.pack_end(Gtk.Button(icon_name="document-save-as-symbolic",
                                   action_name="win.export",
                                   tooltip_text=_("Export (Ctrl+Shift+E)")))
        header.pack_end(Gtk.ToggleButton(icon_name="gtkdraw-library-symbolic",
                                         action_name="win.library", focus_on_click=False,
                                         tooltip_text=_("Shape library")))
        header.pack_end(Adw.TabButton(view=self.tabs, action_name="win.overview",
                                      tooltip_text=_("All tabs (Ctrl+Shift+O)")))
        bar = Adw.TabBar(view=self.tabs, autohide=False, expand_tabs=False)
        bar.set_end_action_widget(Gtk.Button(
            icon_name="tab-new-symbolic", action_name="win.new", css_classes=["flat"],
            tooltip_text=_("New drawing tab (Ctrl+T)")))
        self._empty = Adw.StatusPage(icon_name="com.durguto.GTKDraw")
        self._stack = Gtk.Stack(vexpand=True)
        self._stack.add_named(self._empty, "empty")
        self._stack.add_named(self.tabs, "tabs")
        content = Adw.ToolbarView(content=self._stack)
        content.add_top_bar(header)
        content.add_top_bar(bar)
        self._bar = bar

        self._split = Adw.OverlaySplitView(sidebar=side_view, content=content,
                                           min_sidebar_width=220, max_sidebar_width=320)
        self._split.bind_property("show-sidebar", toggle, "active", 1 | 2)
        self._overview = Adw.TabOverview(view=self.tabs, child=self._split,
                                         enable_new_tab=True)
        self._overview.connect("create-tab", self._on_overview_new)
        self._toasts = Adw.ToastOverlay(child=self._overview)
        self.set_content(self._toasts)
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 720sp"))
        narrow.add_setter(self._split, "collapsed", True)
        self.add_breakpoint(narrow)

    def _actions(self):
        simple = {
            "new": (lambda: self._new_in(self.sidebar.target_folder()),
                    ["<Control>n", "<Control>t"]),
            "reopen": (self._reopen, "<Control><Shift>t"),
            "overview": (lambda: self._overview.set_open(True), "<Control><Shift>o"),
            "undo": (lambda: self._command("undo"), None),
            "redo": (lambda: self._command("redo"), None),
            "mermaid": (lambda: self._command("mermaid"), None),
            "background": (self._pick_background, None),
            "clear": (self._confirm_clear, None),
            "shortcuts": (self._shortcuts, "<Control>question"),
            "tab-rename": (lambda: self._rename(self._menu_document.path), None),
            "tab-reveal": (lambda: self._reveal(self._menu_document.path), None),
            "tab-close": (lambda: self.tabs.close_page(self._tab_page()), None),
            "tab-close-others": (lambda: self.tabs.close_other_pages(self._tab_page()), None),
            "new-folder": (lambda: self._folder_in(self.sidebar.root), "<Control><Shift>n"),
            "choose-root": (self._choose_root, None),
            "default-root": (self._default_root, None),
            "open": (self._open_dialog, "<Control>o"),
            "save": (lambda: self.current and self.current.save_now(), "<Control>s"),
            "close-tab": (self._close_tab, "<Control>w"),
            "search": (self._focus_search, "<Control><Shift>f"),
            "export": (self._export_dialog, "<Control><Shift>e"),
            "rename-selected": (self._rename_selected, "F2"),
            "sidebar": (lambda: self._split.set_show_sidebar(
                not self._split.get_show_sidebar()), "F9"),
            "about": (self._about, None),
        }
        for name, (callback, accel) in simple.items():
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda _a, _p, cb=callback: cb())
            self.add_action(action)
            if accel:
                self.get_application().set_accels_for_action(
                    f"win.{name}", accel if isinstance(accel, list) else [accel])
        for name in ("grid", "snap", "library"):
            action = Gio.SimpleAction.new_stateful(name, None, GLib.Variant("b", False))
            action.connect("activate", lambda _a, _p, cmd=name: self._command(cmd))
            self.add_action(action)
        for name, callback in {
            "new-in": self._new_in, "folder-in": self._folder_in, "rename": self._rename,
            "duplicate": self._duplicate, "trash": self._trash, "reveal": self._reveal,
        }.items():
            action = Gio.SimpleAction.new(name, GLib.VariantType("s"))
            action.connect("activate", lambda _a, p, cb=callback: cb(Path(p.get_string())))
            self.add_action(action)

    def toast(self, text):
        self._toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=3))

    @property
    def current(self):
        page = self.tabs.get_selected_page()
        return page.get_child() if page else None

    def documents(self):
        return [self.tabs.get_nth_page(i).get_child() for i in range(self.tabs.get_n_pages())]

    def _command(self, name, *args):
        if self.current:
            self.current.command(name, *args)

    def _on_tab_menu(self, _view, page):
        if page:
            self._menu_page = page

    def _tab_page(self):
        pages = [self.tabs.get_nth_page(i) for i in range(self.tabs.get_n_pages())]
        return self._menu_page if self._menu_page in pages else self.tabs.get_selected_page()

    @property
    def _menu_document(self):
        return self._tab_page().get_child()

    def _on_overview_new(self, _overview):
        self._new_in(self.sidebar.target_folder())
        return self.tabs.get_selected_page()

    def _reopen(self):
        while self._closed_paths:
            path = self._closed_paths.pop()
            if path.is_file():
                self.open_path(path)
                break
        self._refresh()

    def open_path(self, path: Path, select=True, untouched=False):
        path = Path(path).absolute()
        for doc in self.documents():
            if doc.path == path:
                if select:
                    self.tabs.set_selected_page(self.tabs.get_page(doc))
                    self._focus_canvas()
                return doc
        doc = Document(path, self.library, self._watcher, untouched)
        doc.connect("ready", lambda d: d is self.current and self._focus_canvas())
        doc.connect("state", lambda d: d is self.current and self._sync_state())
        doc.connect("changed", lambda *_: self._refresh())
        doc.connect("message", lambda _d, text: self.toast(text))
        doc.connect("library", self._on_library)
        doc.connect("open-link", lambda _d, uri: self._open_link(uri))
        page = self.tabs.append(doc)
        page.set_tooltip(GLib.markup_escape_text(str(path)))
        if select:
            self.tabs.set_selected_page(page)
        self._refresh()
        return doc

    def _on_selected(self, *_):
        doc = self.current
        if doc:
            doc.ensure_loaded()
            self.sidebar.select_path(doc.path)
            self._focus_canvas()
        self._refresh()

    def _focus_canvas(self):
        """Give the canvas keyboard focus once the current click is done."""
        def focus():
            if self.current and self.get_visible_dialog() is None:
                self.current.focus_canvas()
            return GLib.SOURCE_REMOVE
        GLib.idle_add(focus)

    def _sync_state(self):
        state = self.current.state if self.current else None
        ready = state is not None
        for name in ("grid", "snap", "library"):
            action = self.lookup_action(name)
            action.set_enabled(ready)
            action.set_state(GLib.Variant("b", ready and state[name]))
        for name in ("undo", "redo"):
            self.lookup_action(name).set_enabled(ready and state[name])
        for name in ("mermaid", "background"):
            self.lookup_action(name).set_enabled(ready)
        self.lookup_action("clear").set_enabled(ready and not state["empty"])

    def _refresh(self):
        for doc in self.documents():
            page = self.tabs.get_page(doc)
            page.set_title(doc.title)
            page.set_needs_attention(doc.conflict is not None)
            if doc.dirty != doc.shown_dirty:
                doc.shown_dirty = doc.dirty
                page.set_icon(Gio.ThemedIcon.new("media-record-symbolic") if doc.dirty else None)
        self._sync_state()
        self.lookup_action("reopen").set_enabled(bool(self._closed_paths))
        doc = self.current
        has_tabs = self.tabs.get_n_pages() > 0
        self._stack.set_visible_child_name("tabs" if has_tabs else "empty")
        self._bar.set_visible(has_tabs)
        for name in ("export", "save", "close-tab"):
            self.lookup_action(name).set_enabled(doc is not None)
        has_root = self.sidebar.root is not None
        for name in ("new", "new-folder", "search"):
            self.lookup_action(name).set_enabled(has_root)
        if doc:
            state = {"changed": _("Conflict"), "missing": _("File missing")}.get(
                doc.conflict, _("Saving…") if doc.dirty else _("Saved"))
            self._title.set_title(doc.title)
            self._title.set_subtitle(state)
            self.set_title(f"{doc.title} – GTKDraw")
        else:
            self._title.set_title("GTKDraw")
            self._title.set_subtitle("")
            self.set_title("GTKDraw")
            self._update_empty(has_root)

    def _update_empty(self, has_root):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                      halign=Gtk.Align.CENTER)

        def button(label, action, suggested=False):
            item = Gtk.Button(label=label, action_name=action)
            item.add_css_class("pill")
            if suggested:
                item.add_css_class("suggested-action")
            box.append(item)

        if has_root:
            self._empty.set_title(_("Select a Drawing"))
            self._empty.set_description(_("Open a drawing from the sidebar or create a new one."))
            button(_("New Drawing"), "win.new", True)
        else:
            self._empty.set_title(_("Welcome to GTKDraw"))
            self._empty.set_description(_("Choose the folder that holds your drawings."))
            button(_("Choose Folder…"), "win.choose-root", True)
            button(_("Use ~/Drawings"), "win.default-root")
        self._empty.set_child(box)

    def _close_tab(self):
        page = self.tabs.get_selected_page()
        if page:
            self.tabs.close_page(page)

    def _on_close_page(self, view, page):
        doc = page.get_child()

        def finish(close):
            if close:
                doc.dispose_document()
                if not self._discard_untouched(doc):
                    self._closed_paths.append(doc.path)
            view.close_page_finish(page, close)
            self.sidebar.refresh()

        def flushed(ok):
            if ok:
                finish(True)
            else:
                self._confirm_discard([doc], lambda discard: finish(discard))

        doc.flush(flushed)
        return True

    @staticmethod
    def _discard_untouched(doc):
        """Remove a drawing created in this session and never edited."""
        try:
            if doc.untouched and doc.path.read_bytes() == storage.EMPTY_SCENE.encode():
                doc.path.unlink()
                return True
        except OSError:
            pass
        return False

    def _confirm_discard(self, docs, callback):
        names = ", ".join(f"“{d.title}”" for d in docs)
        dialog = Adw.AlertDialog(heading=_("Some Changes Could Not Be Saved"),
                                 body=_("{names} could not be written to disk. Closing will lose the latest changes.").format(names=names))
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("discard", _("Close Anyway"))
        dialog.set_response_appearance("discard", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", lambda _d, response: callback(response == "discard"))
        dialog.present(self)

    def do_close_request(self):
        if self._closing:
            return False
        docs = self.documents()
        failed, pending = [], [len(docs)]

        def done(doc, ok):
            if not ok:
                failed.append(doc)
            pending[0] -= 1
            if pending[0] == 0:
                finish()

        def finish():
            if failed:
                self._confirm_discard(failed, lambda discard: discard and really_close())
            else:
                really_close()

        def really_close():
            self._closing = True
            self.settings.data["size"] = [self.get_width(), self.get_height()]
            self.settings.data["open"] = [str(d.path) for d in docs]
            self.settings.data["current"] = str(self.current.path) if self.current else None
            self.settings.data["expanded"] = self.sidebar.expanded()
            self._save_settings()
            for doc in docs:
                doc.dispose_document()
            # close() is ignored from inside close-request.
            GLib.idle_add(lambda: self.close() or GLib.SOURCE_REMOVE)

        if not docs:
            really_close()
        for doc in docs:
            doc.flush(lambda ok, d=doc: done(d, ok))
        return True

    def _save_settings(self):
        try:
            self.settings.save()
        except OSError as error:
            print(_("Could not save settings: {error}").format(error=error))

    def _on_library(self, source, items):
        if items == self.library.data:
            return
        self.library.data = items
        try:
            self.library.save()
        except OSError as error:
            self.toast(_("Could not save the library: {error}").format(error=error))
        for doc in self.documents():
            if doc is not source:
                doc.set_library(items)

    def _open_link(self, uri):
        if uri.startswith(("http://", "https://", "mailto:")):
            Gtk.UriLauncher.new(uri).launch(self, None, None)
        else:
            self.toast(_("This kind of link cannot be opened"))

    def _set_root(self, root: Path, remember=True):
        self.sidebar.set_root(root)
        self._side_title.set_title(root.name or str(root))
        if remember:
            self.settings.data["root"] = str(root)
            self._save_settings()
        self._refresh()

    def _choose_root(self):
        def done(dialog, result):
            try:
                folder = dialog.select_folder_finish(result)
            except GLib.Error:
                return
            if folder and folder.get_path():
                self._set_root(Path(folder.get_path()))
        Gtk.FileDialog(title=_("Choose the drawings folder")).select_folder(self, None, done)

    def _default_root(self):
        root = sandbox.home() / "Drawings"
        try:
            root.mkdir(exist_ok=True)
        except OSError as error:
            self.toast(_("Could not create: {error}").format(error=error.strerror))
            return
        self._set_root(root)

    def _open_dialog(self):
        pattern = Gtk.FileFilter()
        pattern.set_name(_("Excalidraw drawings"))
        pattern.add_pattern(f"*{storage.SUFFIX}")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(pattern)

        def done(dialog, result):
            try:
                file = dialog.open_finish(result)
            except GLib.Error:
                return
            if file and file.get_path():
                self.open_path(Path(file.get_path()))
        Gtk.FileDialog(title=_("Open drawing"), filters=filters).open(self, None, done)

    def _focus_search(self):
        self._split.set_show_sidebar(True)
        self.sidebar.focus_search()

    def _new_in(self, folder: Path):
        path = storage.unique_path(folder, _("Untitled drawing"))
        try:
            storage.create_exclusive(path, storage.EMPTY_SCENE.encode())
        except OSError as error:
            self.toast(_("Could not create: {error}").format(error=error.strerror))
            return
        self.sidebar.refresh()
        self.open_path(path, untouched=True)
        self.sidebar.reveal(path)

    def _ask_name(self, heading, initial, accept, callback):
        entry = Adw.EntryRow(title=_("Name"), text=initial, activates_default=True)
        group = Adw.PreferencesGroup()
        group.add(entry)
        dialog = Adw.AlertDialog(heading=heading, extra_child=group)
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("ok", accept)
        dialog.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("ok")

        def validate(*_):
            name = entry.get_text().strip()
            dialog.set_response_enabled(
                "ok", bool(name) and "/" not in name and not name.startswith("."))

        def respond(_dialog, response):
            if response == "ok":
                callback(entry.get_text().strip())

        entry.connect("changed", validate)
        dialog.connect("response", respond)
        validate()
        dialog.present(self)
        entry.grab_focus()

    def _folder_in(self, folder: Path):
        def create(name):
            try:
                (folder / name).mkdir()
            except FileExistsError:
                self.toast(_("An item with this name already exists"))
                return
            except OSError as error:
                self.toast(_("Could not create: {error}").format(error=error.strerror))
                return
            self.sidebar.refresh()
            self.sidebar.reveal(folder / name)
        self._ask_name(_("New Group"), storage.unique_path(folder, _("New group"), "").name,
                       _("Create"), create)

    def _rename_selected(self):
        path = self.sidebar.selected_path()
        if path and path.exists():
            self._rename(path)
        elif self.current:
            self._rename(self.current.path)

    def _rename(self, path: Path):
        folder = path.is_dir()

        def rename(name):
            self._move(path, path.with_name(
                name if folder else name.removesuffix(storage.SUFFIX) + storage.SUFFIX))

        self._ask_name(_("Rename"), path.name if folder else path.stem, _("Rename"), rename)

    def _move(self, path: Path, target: Path):
        if target == path:
            return
        if target.exists():
            self.toast(_("An item with this name already exists"))
            return
        try:
            path.rename(target)
        except OSError as error:
            self.toast(_("Could not move: {error}").format(error=error.strerror))
            return
        for doc in self.documents():
            if doc.path == path:
                doc.moved_to(target)
            elif doc.path.is_relative_to(path):
                doc.moved_to(target / doc.path.relative_to(path))
            self.tabs.get_page(doc).set_tooltip(GLib.markup_escape_text(str(doc.path)))
        self.sidebar.refresh()
        self.sidebar.select_path(target)
        self._focus_canvas()

    def _duplicate(self, path: Path):
        def copy(ok):
            if not ok:
                self.toast(_("Resolve the problem in this drawing first"))
                return
            target = storage.unique_path(path.parent, _("{name} (copy)").format(name=path.stem))
            try:
                storage.create_exclusive(target, path.read_bytes())
            except OSError as error:
                self.toast(_("Could not duplicate: {error}").format(error=error.strerror))
                return
            self.sidebar.refresh()
            self.open_path(target)
        doc = next((d for d in self.documents() if d.path == path), None)
        doc.flush(copy) if doc else copy(True)

    def _trash(self, path: Path):
        affected = [d for d in self.documents()
                    if d.path == path or d.path.is_relative_to(path)]
        pending = [len(affected)]

        def flushed(ok):
            if not ok:
                self.toast(_("Resolve the problem in this drawing first"))
                pending[0] = -1
            pending[0] -= 1
            if pending[0] == 0:
                trash()

        def trash():
            try:
                sandbox.trash(path)
            except (GLib.Error, OSError) as error:
                message = error.message if isinstance(error, GLib.Error) else str(error)
                self.toast(_("Could not move to trash: {error}").format(error=message))
                return
            for doc in affected:
                doc.dirty = doc.untouched = False
                self.tabs.close_page(self.tabs.get_page(doc))
            self.sidebar.refresh()
            self._focus_canvas()
            self.toast(_("“{name}” was moved to the trash").format(name=path.name))

        if not affected:
            trash()
        for doc in affected:
            doc.flush(flushed)

    def _reveal(self, path: Path):
        if path == self.sidebar.root:
            Gtk.FileLauncher.new(Gio.File.new_for_path(str(path))).launch(self, None, None)
            return
        Gtk.FileLauncher.new(Gio.File.new_for_path(str(path))).open_containing_folder(
            self, None, None)

    def _export_dialog(self):
        doc = self.current
        if doc is None:
            return
        group = Adw.PreferencesGroup()
        fmt = Adw.ComboRow(title=_("Format"), model=Gtk.StringList.new(["PNG", "SVG"]))
        scale = Adw.ComboRow(title=_("Scale"), model=Gtk.StringList.new(["1×", "2×", "3×"]),
                             selected=1)
        background = Adw.SwitchRow(title=_("Background"), active=True)
        dark = Adw.SwitchRow(title=_("Dark theme"))
        selection = Adw.SwitchRow(title=_("Selected items only"))
        for row in (fmt, scale, background, dark, selection):
            group.add(row)
        fmt.connect("notify::selected", lambda *_: scale.set_visible(fmt.get_selected() == 0))
        dialog = Adw.AlertDialog(heading=_("Export"), extra_child=group)
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("ok", _("Export…"))
        dialog.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("ok")

        def respond(_dialog, response):
            if response != "ok":
                return
            extension = ("png", "svg")[fmt.get_selected()]
            doc.export({"format": extension, "scale": scale.get_selected() + 1,
                        "background": background.get_active(), "dark": dark.get_active(),
                        "selection": selection.get_active()},
                       lambda data, error: self._save_export(doc, extension, data, error))
        dialog.connect("response", respond)
        dialog.present(self)

    def _save_export(self, doc, extension, data, error):
        if error:
            self.toast(_("Could not export: {error}").format(error=error))
            return

        def done(dialog, result):
            try:
                file = dialog.save_finish(result)
            except GLib.Error:
                return
            try:
                storage.write_atomic(Path(file.get_path()), data)
            except (OSError, TypeError) as failure:
                self.toast(_("Could not export: {error}").format(error=failure))
                return
            self.toast(_("Exported: {name}").format(name=file.get_basename()))

        Gtk.FileDialog(title=_("Export"), initial_name=f"{doc.title}.{extension}").save(
            self, None, done)

    def _pick_background(self):
        doc = self.current
        rgba = Gdk.RGBA()
        if not rgba.parse(doc.state["background"]):
            rgba.parse("#ffffff")

        def done(dialog, result):
            try:
                color = dialog.choose_rgba_finish(result)
            except GLib.Error:
                return
            doc.command("background", "#%02x%02x%02x" % tuple(
                round(c * 255) for c in (color.red, color.green, color.blue)))

        Gtk.ColorDialog(title=_("Canvas background"), with_alpha=False).choose_rgba(
            self, rgba, None, done)

    def _confirm_clear(self):
        doc = self.current
        dialog = Adw.AlertDialog(heading=_("Clear the Canvas?"),
                                 body=_("All items will be removed. You can undo this."))
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("clear", _("Clear"))
        dialog.set_response_appearance("clear", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", lambda _d, r: r == "clear" and doc.command("clear"))
        dialog.present(self)

    def _shortcuts(self):
        dialog = Adw.ShortcutsDialog()
        for title, items in (
            (_("Files"), ((_("New drawing"), "<Control>t <Control>n"), (_("New Group"), "<Control><Shift>n"), (_("Open file"), "<Control>o"),
                          (_("Save now"), "<Control>s"),
                          (_("Export"), "<Control><Shift>e"),
                          (_("Search all drawings"), "<Control><Shift>f"),
                          (_("Rename"), "F2"), (_("Sidebar"), "F9"))),
            (_("Tabs"), ((_("Close tab"), "<Control>w"),
                          (_("Reopen closed tab"), "<Control><Shift>t"),
                          (_("Next tab"), "<Control>Tab"),
                          (_("All tabs"), "<Control><Shift>o"))),
            (_("Tools"), ((_("Select"), "v 1"), (_("Pan"), "h"), (_("Rectangle"), "r 2"),
                         (_("Diamond"), "d 3"), (_("Ellipse"), "o 4"), (_("Arrow"), "a 5"), (_("Line"), "l 6"),
                         (_("Draw"), "p 7"), (_("Text"), "t 8"), (_("Eraser"), "e 0"),
                         (_("Frame"), "f"), (_("Laser pointer"), "k"))),
            (_("Canvas"), ((_("Undo"), "<Control>z"), (_("Redo"), "<Control><Shift>z"),
                       (_("Find on canvas"), "<Control>f"), (_("Fit drawing"), "<Shift>1"),
                       (_("Reset zoom"), "<Control>0"))),
        ):
            section = Adw.ShortcutsSection.new(title)
            for text, accel in items:
                section.add(Adw.ShortcutsItem.new(text, accel))
            dialog.add(section)
        dialog.present(self)

    def _about(self):
        dialog = Adw.AboutDialog(
            application_name="GTKDraw", application_icon="com.durguto.GTKDraw",
            version=__version__, comments=_("A native GNOME app for Excalidraw drawings."),
            license_type=Gtk.License.MIT_X11)
        dialog.add_legal_section("Excalidraw", "Copyright (c) 2020 Excalidraw",
                                 Gtk.License.MIT_X11, None)
        dialog.present(self)

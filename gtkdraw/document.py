"""One drawing: the web view, autosave and watching the file on disk."""
import base64
import json
import math
import mimetypes
import os
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("WebKit", "6.0")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, WebKit  # noqa: E402

from . import i18n, storage, theme  # noqa: E402
from .i18n import _  # noqa: E402
from .toolbar import ToolBar, ZoomBar  # noqa: E402

WEB_ROOT = Path(__file__).resolve().parent / "web"
SCHEME = "gtkdraw"
HOME_URI = f"{SCHEME}://app/index.html"
IMAGE_TYPES = ("image/png", "image/jpeg", "image/svg+xml", "image/gif", "image/webp")
_session = None


def _serve(request):
    rel = GLib.Uri.parse(request.get_uri(), GLib.UriFlags.NONE).get_path().lstrip("/")
    path = (WEB_ROOT / rel).resolve()
    if not path.is_relative_to(WEB_ROOT) or not path.is_file():
        request.finish_error(GLib.Error.new_literal(
            Gio.io_error_quark(), f"Yok: {rel}", Gio.IOErrorEnum.NOT_FOUND))
        return
    data = path.read_bytes()
    mime = {".js": "text/javascript", ".woff2": "font/woff2", ".wasm": "application/wasm"}.get(
        path.suffix) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    stream = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(data))
    request.finish(stream, len(data), mime)


def network_session():
    """Shared ephemeral session; registers the app:// scheme on first use."""
    global _session
    if _session is None:
        context = WebKit.WebContext.get_default()
        context.register_uri_scheme(SCHEME, _serve)
        security = context.get_security_manager()
        security.register_uri_scheme_as_secure(SCHEME)
        security.register_uri_scheme_as_cors_enabled(SCHEME)
        _session = WebKit.NetworkSession.new_ephemeral()
    return _session


class Document(Gtk.Box):
    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "ready": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "state": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "message": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "library": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
        "open-link": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self, path: Path, library, watcher, untouched=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.path = path
        self._library = library
        self._watcher = watcher
        # Created from "+" and never edited: removed again when the tab closes.
        self.untouched = untouched
        self.state = None
        self.webview = None
        self.ready = False
        self.dirty = False
        self.shown_dirty = False
        self.conflict = None  # None | "changed" | "missing"
        self.closed = False
        self._rev = 0
        self._epoch = 0
        self._digest = None
        self._monitor = None
        self._check_source = 0
        self._exports = {}
        self._export_id = 0
        self._banner = Adw.Banner(button_label=_("Resolve…"))
        self._banner.connect("button-clicked", lambda *_: self._resolve_dialog())
        self._body = Adw.Bin(vexpand=True, hexpand=True)
        self.append(self._banner)
        self.append(self._body)
        self._theme_handler = watcher.connect("changed", lambda *_: self._apply_theme())

    @property
    def title(self):
        return self.path.stem

    def ensure_loaded(self):
        if self.webview is not None:
            return
        try:
            self._content, self._digest = storage.read_scene(self.path)
        except (OSError, storage.InvalidScene) as error:
            page = Adw.StatusPage(icon_name="dialog-error-symbolic", title=_("Could Not Open Drawing"),
                                  description=GLib.markup_escape_text(str(error)))
            button = Gtk.Button(label=_("Try Again"), halign=Gtk.Align.CENTER)
            button.add_css_class("pill")
            button.connect("clicked", lambda *_: self.ensure_loaded())
            page.set_child(button)
            self._body.set_child(page)
            return
        manager = WebKit.UserContentManager()
        manager.register_script_message_handler("host", None)
        manager.connect("script-message-received::host", self._on_message)
        settings = WebKit.Settings(
            enable_developer_extras=bool(os.environ.get("GTKDRAW_DEBUG")),
            enable_write_console_messages_to_stdout=bool(os.environ.get("GTKDRAW_DEBUG")),
            javascript_can_access_clipboard=True,
            enable_back_forward_navigation_gestures=False)
        # Do not cap rendering at 60 fps on high refresh rate displays.
        features = WebKit.Settings.get_all_features()
        for index in range(features.get_length()):
            feature = features.get(index)
            if feature.get_identifier() == "PreferPageRenderingUpdatesNear60FPS":
                settings.set_feature_enabled(feature, False)
        self.webview = WebKit.WebView(network_session=network_session(),
                                      user_content_manager=manager, settings=settings,
                                      vexpand=True, hexpand=True)
        self.webview.connect("context-menu", lambda *_: True)  # Excalidraw has its own
        self._pinch_setup()
        self.webview.connect("decide-policy", self._on_policy)
        self.webview.connect("web-process-terminated", self._on_crash)
        self._tools = ToolBar()
        self._tools.connect("tool", lambda _t, tool: self.set_tool(tool))
        self._tools.connect("lock", lambda *_: self.command("lock"))
        self._zoom = ZoomBar()
        self._zoom.connect("command", lambda _z, name: self.command(name))
        overlay = Gtk.Overlay(child=self.webview)
        overlay.add_overlay(self._tools)
        overlay.add_overlay(self._zoom)
        self._body.set_child(overlay)
        self._background(theme.snapshot(self))
        self.webview.load_uri(HOME_URI)
        self._watch()

    def _background(self, colors):
        """Avoid a white flash while the page loads."""
        rgba = Gdk.RGBA()
        if rgba.parse(colors["colors"].get("view_bg_color", "white")):
            self.webview.set_background_color(rgba)

    def _pinch_setup(self):
        """WebKitGTK turns a touchpad pinch into page magnification. Take the gesture
        first and forward it the way Chromium does, as Ctrl+wheel, so only the canvas
        zooms, around the pointer."""
        gesture = Gtk.GestureZoom(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        gesture.connect("begin", self._pinch_begin)
        gesture.connect("scale-changed", self._pinch_changed)
        self.webview.add_controller(gesture)
        self._pinch_last = 1.0

    def _pinch_begin(self, gesture, sequence):
        event = gesture.get_last_event(sequence)
        if event is None or event.get_event_type() != Gdk.EventType.TOUCHPAD_PINCH:
            # Touchscreens are handled by Excalidraw itself.
            gesture.set_state(Gtk.EventSequenceState.DENIED)
            return
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        self._pinch_last = 1.0
        self._pinch_zoom = (self.state or {}).get("zoom", 1.0)
        found, x, y = gesture.get_bounding_box_center()
        if found and self.ready:
            # Excalidraw zooms around the last known pointer position.
            self._js_event(f"new PointerEvent('pointermove', {{clientX: {x:.1f}, "
                           f"clientY: {y:.1f}, bubbles: true, pointerType: 'mouse'}})")

    def _pinch_changed(self, gesture, scale):
        if not self.ready or scale <= 0:
            return
        ratio = scale / self._pinch_last
        self._pinch_last = scale
        self.pinch(ratio)

    @staticmethod
    def wheel_delta(zoom, target):
        """Inverse of Excalidraw's Ctrl+wheel step, valid for |d| <= 10:
        new = zoom - d/100 - log10(max(1, zoom)) * d/20"""
        step = 0.01 + math.log10(max(1.0, zoom)) / 20
        return max(-10.0, min(10.0, (zoom - target) / step))

    def pinch(self, ratio):
        """Zoom the canvas by ratio (> 1 zooms in)."""
        zoom = getattr(self, "_pinch_zoom", None) or (self.state or {}).get("zoom", 1.0)
        target = max(0.1, min(30.0, zoom * ratio))
        delta = self.wheel_delta(zoom, target)
        if abs(delta) < 0.01:
            return
        step = 0.01 + math.log10(max(1.0, zoom)) / 20
        self._pinch_zoom = max(0.1, min(30.0, zoom - delta * step))
        self._js_event(f"new WheelEvent('wheel', {{ctrlKey: true, deltaY: {delta:.4f}, "
                       "deltaMode: 0, bubbles: true, cancelable: true})")

    def _js_event(self, constructor):
        self.webview.evaluate_javascript(
            "document.querySelector('.excalidraw canvas.interactive')"
            f"?.dispatchEvent({constructor});undefined", -1, None, None, None, None)

    def focus_canvas(self):
        if self.webview is not None:
            self.webview.grab_focus()

    def _apply_theme(self):
        if self.webview is not None:
            colors = theme.snapshot(self)
            self._background(colors)
            self._call("setTheme", colors)

    def set_tool(self, tool):
        if tool == "image":
            self._pick_image()
        else:
            self._call("tool", tool)
        self.webview.grab_focus()

    def command(self, name, *args):
        if self.ready:
            self._call("command", name, *args)
            self.webview.grab_focus()

    def _pick_image(self):
        kinds = Gtk.FileFilter()
        kinds.set_name(_("Images"))
        for mime in IMAGE_TYPES:
            kinds.add_mime_type(mime)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(kinds)

        def done(dialog, result):
            try:
                file = dialog.open_finish(result)
            except GLib.Error:
                return
            self.insert_image(file)

        Gtk.FileDialog(title=_("Insert image"), filters=filters).open(self.get_root(), None, done)

    def insert_image(self, file):
        try:
            _ok, data, _etag = file.load_contents(None)
        except GLib.Error as error:
            self.emit("message", _("Could not read the image: {error}").format(error=error.message))
            return
        kind, _sure = Gio.content_type_guess(file.get_basename(), data)
        mime = Gio.content_type_get_mime_type(kind)
        if mime not in IMAGE_TYPES:
            self.emit("message", _("This image type is not supported"))
            return
        if len(data) > 10_000_000:
            self.emit("message", _("The image is too large (10 MB at most)"))
            return
        self._call("insertImage", {"mime": mime, "data": base64.b64encode(data).decode()})

    def _on_policy(self, _view, decision, kind):
        if kind == WebKit.PolicyDecisionType.RESPONSE:
            return False
        uri = decision.get_navigation_action().get_request().get_uri()
        if kind == WebKit.PolicyDecisionType.NAVIGATION_ACTION and (
                uri == HOME_URI or uri.startswith((f"{HOME_URI}#", "blob:", "about:"))):
            return False
        decision.ignore()
        if decision.get_navigation_action().is_user_gesture():
            self.emit("open-link", uri)
        return True

    def _on_crash(self, *args):
        self.webview = None
        self.ready = False
        self.emit("message", _("The canvas stopped; reloading the last saved version"))
        if not self.closed:
            GLib.timeout_add(500, self._recover)

    def _recover(self):
        if not self.closed:
            self.dirty = False
            self._rev = self._epoch = 0
            self.ensure_loaded()
            self.emit("changed")
        return GLib.SOURCE_REMOVE

    def _call(self, name, *args):
        if self.webview is not None and (self.ready or name == "load"):
            script = f"window.host.{name}({', '.join(json.dumps(a) for a in args)})"
            self.webview.evaluate_javascript(script + ";undefined", -1, None, None, None, None)

    def _on_message(self, _manager, value):
        message = json.loads(value.to_string())
        kind = message["type"]
        if kind == "ready":
            self._call("load", {"content": self._content, "lang": i18n.tags(),
                                "theme": theme.snapshot(self),
                                "library": self._library.data})
            self.ready = True
            self.emit("changed")
            self.emit("ready")
        elif kind == "dirty":
            self._rev = max(self._rev, message["rev"])
            self.dirty = True
            self.untouched = False
            self.emit("changed")
        elif kind == "save" and message["epoch"] == self._epoch:
            self._rev = max(self._rev, message["rev"])
            self._save(message["content"], message["rev"])
        elif kind == "state":
            self.state = message["state"]
            self._tools.update(self.state)
            self._zoom.update(self.state)
            # Hide behind web dialogs, make room for the library sidebar.
            for bar, margin in ((self._tools, 0), (self._zoom, 12)):
                bar.set_visible(not self.state["dialog"])
                bar.set_margin_end(margin + (
                    0 if self.state["mobile"] else self.state["sidebarWidth"]))
            if self.state["mobile"]:
                self._zoom.set_visible(False)
            self.emit("state")
        elif kind == "library":
            self.emit("library", message["items"])
        elif kind == "link":
            self.emit("open-link", message["url"])
        elif kind == "exported":
            callback = self._exports.pop(message["id"], None)
            if callback:
                if "error" in message:
                    callback(None, _(message["error"]))
                else:
                    callback(base64.b64decode(message["data"]), None)
        elif kind == "pickImage":
            self._pick_image()
        elif kind == "notice":
            self.emit("message", _(message["message"]))
        elif kind == "error":
            print(f"[{self.path.name}] {message['message']}", flush=True)

    def set_library(self, items):
        self._call("setLibrary", items)

    def export(self, options, callback):
        if not self.ready:
            callback(None, _("The drawing has not loaded yet"))
            return
        self._export_id += 1
        self._exports[self._export_id] = callback
        self._call("export", {"id": self._export_id, **options})

    def save_now(self):
        self._call("saveNow")

    def flush(self, callback):
        """Write pending changes, then call callback(ok)."""
        if not self.dirty or not self.ready:
            callback(True)
            return

        def done(view, result):
            try:
                snapshot = json.loads(view.evaluate_javascript_finish(result).to_string())
            except (GLib.Error, ValueError):
                callback(False)
                return
            if snapshot is None:
                callback(False)
                return
            self._rev = max(self._rev, snapshot["rev"])
            callback(self._save(snapshot["content"], snapshot["rev"]))

        self.webview.evaluate_javascript("window.host.serialize()", -1, None, None, None, done)

    def _save(self, content, rev, force=False):
        if self.closed:
            return False
        data = content.encode("utf-8")
        try:
            if not force:
                on_disk = storage.disk_digest(self.path)
                if on_disk != self._digest:
                    self._set_conflict("missing" if on_disk is None else "changed")
                    return False
            self._digest = storage.write_atomic(self.path, data)
        except OSError as error:
            self._banner.set_title(_("Could not save: {error}").format(error=error.strerror or error))
            self._banner.set_button_label(None)
            self._banner.set_revealed(True)
            self.emit("changed")
            return False
        self._set_conflict(None)
        self.dirty = rev < self._rev
        self.emit("changed")
        return True

    def _set_conflict(self, kind):
        self.conflict = kind
        if kind:
            self._banner.set_title(
                _("The file was deleted or moved") if kind == "missing"
                else _("Another program changed this file; autosave is paused"))
            self._banner.set_button_label(_("Resolve…"))
        self._banner.set_revealed(kind is not None)
        self.emit("changed")

    def _resolve_dialog(self):
        missing = self.conflict == "missing"
        dialog = Adw.AlertDialog(
            heading=_("File Not Found") if missing else _("File Changed in Two Places"),
            body=(_("“{name}” was not found on disk.").format(name=self.path.name) if missing else
                  _("“{name}” changed both here and on disk. Which one should stay?").format(name=self.path.name)))
        dialog.add_response("cancel", _("Cancel"))
        if missing:
            dialog.add_response("mine", _("Save Again"))
            dialog.set_response_appearance("mine", Adw.ResponseAppearance.SUGGESTED)
        else:
            dialog.add_response("copy", _("Save Mine as a Copy"))
            dialog.add_response("mine", _("Overwrite with Mine"))
            dialog.add_response("disk", _("Load the Version on Disk"))
            dialog.set_response_appearance("copy", Adw.ResponseAppearance.SUGGESTED)
            dialog.set_response_appearance("mine", Adw.ResponseAppearance.DESTRUCTIVE)
            dialog.set_response_appearance("disk", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", lambda _d, response: self._resolve(response))
        dialog.present(self)

    def _resolve(self, response):
        if response == "disk":
            self._reload()
        elif response in ("mine", "copy"):
            def done(view, result):
                try:
                    snapshot = json.loads(view.evaluate_javascript_finish(result).to_string())
                    if response == "copy":
                        target = storage.unique_path(self.path.parent, _("{name} (copy)").format(name=self.path.stem))
                        storage.create_exclusive(target, snapshot["content"].encode())
                        self.emit("message", _("Saved: {name}").format(name=target.name))
                        self._reload()
                    else:
                        self._save(snapshot["content"], snapshot["rev"], force=True)
                except (GLib.Error, ValueError, OSError) as error:
                    self.emit("message", _("Could not save: {error}").format(error=error))
            self.webview.evaluate_javascript("window.host.serialize()", -1, None, None, None, done)

    def _watch(self):
        if self._monitor:
            self._monitor.cancel()
        self._monitor = Gio.File.new_for_path(str(self.path)).monitor_file(
            Gio.FileMonitorFlags.WATCH_MOVES, None)
        self._monitor.connect("changed", self._on_disk_event)

    def _on_disk_event(self, *_):
        if self._check_source:
            GLib.source_remove(self._check_source)
        self._check_source = GLib.timeout_add(300, self._check_disk)

    def _check_disk(self):
        self._check_source = 0
        if self.closed or not self.ready:
            return GLib.SOURCE_REMOVE
        try:
            current = storage.disk_digest(self.path)
        except OSError:
            return GLib.SOURCE_REMOVE
        if current == self._digest:
            if self.conflict:
                self._set_conflict(None)
                if self.dirty:
                    self.save_now()
        elif current is None:
            self._set_conflict("missing")
        elif self.dirty:
            self._set_conflict("changed")
        else:
            self._reload()
        return GLib.SOURCE_REMOVE

    def _reload(self):
        try:
            content, self._digest = storage.read_scene(self.path)
        except FileNotFoundError:
            self._set_conflict("missing")
            return
        except (OSError, storage.InvalidScene) as error:
            self._set_conflict("changed")
            self.emit("message", _("Could not read the version on disk: {error}").format(error=error))
            return
        self._epoch += 1
        self._call("reload", {"content": content, "epoch": self._epoch})
        self.dirty = False
        self._set_conflict(None)
        self.emit("message", _("“{name}” was reloaded from disk").format(name=self.title))

    def moved_to(self, path: Path):
        self.path = path
        self.untouched = False
        if self.webview is not None:
            self._watch()
        self.emit("changed")

    def dispose_document(self):
        self.closed = True
        if self._monitor:
            self._monitor.cancel()
        if self._check_source:
            GLib.source_remove(self._check_source)
            self._check_source = 0
        self._watcher.disconnect(self._theme_handler)
        self._body.set_child(None)
        self.webview = None
        self.ready = False

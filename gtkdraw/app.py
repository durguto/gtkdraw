import os
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("WebKit", "6.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

# WebKit renders with GL. On some GPUs GTK's Vulkan renderer cannot import those
# frames and copies each one through the CPU, so prefer the GL renderer unless the
# user chose one. GTK picks the renderer when the first window is realized, so this
# is early enough. GTK 4.24 calls it "gl" and warns about the old "ngl".
os.environ.setdefault("GSK_RENDERER", "gl" if Gtk.get_minor_version() >= 24 else "ngl")

from . import storage  # noqa: E402
from .window import Window  # noqa: E402

APP_ID = "com.durguto.GTKDraw"


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        GLib.set_application_name("GTKDraw")
        self.settings = storage.JsonFile(
            Path(GLib.get_user_config_dir(), "gtkdraw", "settings.json"), {})
        self.library = storage.JsonFile(
            Path(GLib.get_user_data_dir(), "gtkdraw-data", "library.json"), [])
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.window and self.window.close())
        self.add_action(quit_action)
        self.set_accels_for_action("app.quit", ["<Control>q"])

    @property
    def window(self):
        return next((w for w in self.get_windows() if isinstance(w, Window)), None)

    def do_startup(self):
        Adw.Application.do_startup(self)
        here = Path(__file__).resolve().parent
        display = Gdk.Display.get_default()
        Gtk.IconTheme.get_for_display(display).add_search_path(str(here / "icons"))
        provider = Gtk.CssProvider()
        provider.load_from_path(str(here / "style.css"))
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        window = self.window or Window(self, self.settings, self.library)
        window.present()

    def do_open(self, files, _count, _hint):
        self.activate()
        for file in files:
            if file.get_path():
                self.window.open_path(Path(file.get_path()))


def main(argv):
    status = App().run(argv)
    # WebKit releases the URI scheme handler from an exit hook, after Python has
    # already been finalized, which crashes. Everything is saved by now.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(status)

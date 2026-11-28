"""Pass the GTK theme colors and font to the canvas."""
import warnings

from gi.repository import Adw, GLib, GObject, Gtk, Pango

NAMES = ("window_bg_color", "window_fg_color", "view_bg_color", "view_fg_color",
         "popover_bg_color", "popover_fg_color", "sidebar_bg_color", "accent_bg_color",
         "accent_fg_color", "accent_color", "destructive_bg_color", "destructive_color",
         "borders")


def snapshot(widget) -> dict:
    """Colors from the active theme, including accent colors and user CSS."""
    colors = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        context = widget.get_style_context()
        for name in NAMES:
            found, rgba = context.lookup_color(name)
            if found:
                colors[name] = rgba.to_string()
    manager = Adw.StyleManager.get_default()
    return {"dark": manager.get_dark(), "contrast": manager.get_high_contrast(),
            "colors": colors,
            "font": Pango.FontDescription.from_string(
                Gtk.Settings.get_default().get_property("gtk-font-name")).get_family()}


class Watcher(GObject.Object):
    """Emits "changed" when colors, dark mode, contrast or font change."""
    __gsignals__ = {"changed": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self):
        super().__init__()
        self._source = 0
        manager = Adw.StyleManager.get_default()
        for prop in ("dark", "high-contrast", "accent-color-rgba"):
            manager.connect(f"notify::{prop}", self._queue)
        settings = Gtk.Settings.get_default()
        for prop in ("gtk-theme-name", "gtk-font-name"):
            settings.connect(f"notify::{prop}", self._queue)

    def _queue(self, *_):
        # Give GTK a moment to restyle before reading colors.
        if not self._source:
            self._source = GLib.timeout_add(60, self._emit)

    def _emit(self):
        self._source = 0
        self.emit("changed")
        return GLib.SOURCE_REMOVE

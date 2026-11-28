"""Floating tool and zoom bars over the canvas."""
from gi.repository import GObject, Gtk

from .i18n import _

# tool, icon, name, key shown on the button, keys shown in the tooltip
TOOLS = (
    ("selection", "select", _("Select"), "1", "1 / V"),
    ("hand", "hand", _("Pan"), "H", "H"),
    None,
    ("rectangle", "rectangle", _("Rectangle"), "2", "2 / R"),
    ("diamond", "diamond", _("Diamond"), "3", "3 / D"),
    ("ellipse", "ellipse", _("Ellipse"), "4", "4 / O"),
    ("arrow", "arrow", _("Arrow"), "5", "5 / A"),
    ("line", "line", _("Line"), "6", "6 / L"),
    ("freedraw", "draw", _("Draw"), "7", "7 / P"),
    ("text", "text", _("Text"), "8", "8 / T"),
    ("image", "image", _("Insert image"), "9", "9"),
    ("eraser", "eraser", _("Eraser"), "0", "0 / E"),
    None,
    ("frame", "frame", _("Frame"), "F", "F"),
    ("laser", "laser", _("Laser pointer"), "K", "K"),
)


def tool_button(icon, name, hint, keys):
    """Tool button with its shortcut in the corner."""
    label = Gtk.Label(label=hint, halign=Gtk.Align.END, valign=Gtk.Align.END)
    label.add_css_class("key-hint")
    overlay = Gtk.Overlay(child=Gtk.Image(icon_name=icon))
    overlay.add_overlay(label)
    button = Gtk.ToggleButton(child=overlay, focus_on_click=False,
                              tooltip_text=f"{name} — {keys}")
    button.add_css_class("flat")
    button.update_property([Gtk.AccessibleProperty.LABEL], [name])
    return button


class ToolBar(Gtk.Box):
    __gsignals__ = {
        "tool": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "lock": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self):
        super().__init__(spacing=2, halign=Gtk.Align.CENTER, valign=Gtk.Align.START,
                         margin_top=12)
        self.add_css_class("canvas-bar")
        self._updating = False
        self._buttons = {}
        self._lock = tool_button("changes-prevent-symbolic",
                                 _("Keep the tool selected after drawing"), "Q", "Q")
        self._lock.connect("toggled", lambda *args: self._updating or self.emit("lock"))
        self.append(self._lock)
        for entry in TOOLS:
            if entry is None:
                self.append(Gtk.Separator())
                continue
            tool, icon, name, hint, keys = entry
            button = tool_button(f"gtkdraw-{icon}-symbolic", name, hint, keys)
            button.connect("toggled", self._toggled, tool)
            self._buttons[tool] = button
            self.append(button)

    def _toggled(self, button, tool):
        if self._updating:
            return
        # The canvas owns the state; clicking the active tool keeps it active.
        self._updating = True
        button.set_active(not button.get_active())
        self._updating = False
        self.emit("tool", tool)

    def update(self, state):
        self._updating = True
        for tool, button in self._buttons.items():
            button.set_active(tool == state["tool"])
        self._lock.set_active(state["locked"])
        self._updating = False


class ZoomBar(Gtk.Box):
    __gsignals__ = {"command": (GObject.SignalFlags.RUN_FIRST, None, (str,))}

    def __init__(self):
        super().__init__(halign=Gtk.Align.END, valign=Gtk.Align.END, margin_end=12,
                         margin_bottom=12)
        self.add_css_class("canvas-bar")
        self._label = self._button("zoomReset", _("Reset zoom (Ctrl+0)"), label="%100")
        self._label.add_css_class("zoom-label")
        self._label.add_css_class("numeric")
        for child in (self._button("zoomOut", _("Zoom out (Ctrl+-)"), "zoom-out-symbolic"),
                      self._label,
                      self._button("zoomIn", _("Zoom in (Ctrl++)"), "zoom-in-symbolic"),
                      self._button("zoomFit", _("Fit drawing (Shift+1)"),
                                   "zoom-fit-best-symbolic")):
            self.append(child)

    def _button(self, command, tip, icon=None, label=None):
        button = Gtk.Button(tooltip_text=tip, focus_on_click=False)
        button.set_icon_name(icon) if icon else button.set_label(label)
        button.add_css_class("flat")
        button.connect("clicked", lambda *_: self.emit("command", command))
        return button

    def update(self, state):
        self._label.set_label(_("{n}%").format(n=round(state["zoom"] * 100)))

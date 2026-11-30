"""Native GTK widgets, iconography and application palette."""
import math
from importlib import resources

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gtk

LIGHT = dict(bg="#f3f6f3", panel="#ffffff", ink="#192f2c", mute="#506961",
             line="#d3ded8", field="#f6f8f6", selected="#daf3e5", accent="#225d47",
             primary="#215e49", hover="#1b503d", white="#ffffff", error="#933e2c")
DARK = dict(bg="#151e1c", panel="#1d2a26", ink="#e1eee6", mute="#b0c6b9",
            line="#394a43", field="#24332d", selected="#254a39", accent="#abebc4",
            primary="#9ce2b5", hover="#b3f0c9", white="#102c1e", error="#ffbbae")
CSS = """
.cf, .cf headerbar {{ color: {ink}; background: {bg}; }}
.cf headerbar {{ border: none; border-bottom: 1px solid {line}; box-shadow: none; min-height: 42px; }}
.cf .brand {{ font-size: 17px; font-weight: 700; }}
.cf label {{ color: {ink}; }}
.cf .sub {{ color: {mute}; font-size: 12px; }}
.cf .heading {{ font-weight: bold; font-size: 17px; }}
.cf .label {{ font-weight: bold; font-size: 13px; }}
.cf .panel {{ background: {panel}; border: 1px solid {line}; border-radius: 14px; }}
.cf .hero {{ background: #183b33; border: 1px solid #214b3d; border-radius: 14px; }}
.cf .hero .heading {{ color: #f3faf5; }}
.cf .hero .metric {{ color: #f2f9ee; font-size: 27px; font-weight: 600; font-feature-settings: "tnum"; }}
.cf .hero .caption {{ color: #b3d2be; font-size: 12px; }}
.cf .hero .badge {{ color: #d7ebdf; background: #2d5145; border-radius: 14px; padding: 3px 10px; font-size: 12px; font-weight: bold; }}
.cf .hero .running {{ color: #123e2a; background: #a2eeb9; }}
.cf .hero .rule {{ background: #416151; }}
.cf .rule {{ background: {line}; min-height: 1px; }}
.cf .hero button {{ color: #d4e9db; background: transparent; border-color: #466957; min-height: 20px; padding: 3px 9px; font-size: 12px; }}
.cf .hero button label {{ color: #d4e9db; }}
.cf .hero button:hover {{ background: #305643; }}
.cf button, .cf entry, .cf combobox button {{ color: {ink}; background: {panel}; border: 1px solid {line}; border-radius: 8px; box-shadow: none; text-shadow: none; min-height: 26px; padding: 4px 10px; }}
.cf button:hover {{ background: {field}; border-color: {mute}; }}
.cf button:focus, .cf entry:focus {{ border-color: {accent}; }}
.cf button.selected {{ background: {selected}; border-color: {accent}; color: {accent}; }}
.cf button.selected label {{ color: {accent}; font-weight: bold; }}
.cf button:disabled, .cf button:disabled label {{ color: {mute}; }}
.cf entry {{ background: {field}; font-size: 15px; min-width: 26px; }}
.cf entry.invalid {{ border-color: {error}; }}
.cf .error {{ color: {error}; font-size: 12px; }}
.cf .mini button {{ min-height: 18px; padding: 3px 10px; font-size: 12px; }}
.cf .footer {{ background: {panel}; border-top: 1px solid {line}; }}
.cf .start {{ background: {primary}; color: {white}; border-color: {primary}; font-weight: bold; }}
.cf .start label {{ color: {white}; }}
.cf .start:hover {{ background: {hover}; }}
.cf .start:disabled {{ background: {field}; border-color: {line}; }}
.cf .start:disabled label {{ color: {mute}; }}
.cf .stop {{ font-weight: bold; }}
.cf .stop.live {{ color: #823628; background: #ffe5df; border-color: #c28e80; }}
.cf .stop.live label {{ color: #823628; }}
.cf .stop:disabled {{ background: {field}; }}
.cf .footerbutton {{ min-height: 33px; }}
.cf .shortcut {{ font-family: monospace; font-size: 12px; background: {field}; border: 1px solid {line}; border-radius: 5px; padding: 2px 6px; }}
.cf .flat {{ min-width: 22px; padding: 4px; }}
"""


def style(widget, name, enabled=True):
    context = widget.get_style_context()
    (context.add_class if enabled else context.remove_class)(name)
    return widget


def label(value, cls=None, align=0):
    widget = Gtk.Label(label=value, xalign=align)
    if cls:
        style(widget, cls)
    return widget


def box(vertical=False, gap=0):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
                   spacing=gap)


def pad(widget, x, y=None):
    if y is None:
        y = x
    widget.set_margin_start(x)
    widget.set_margin_end(x)
    widget.set_margin_top(y)
    widget.set_margin_bottom(y)
    return widget


def add(parent, child, expand=False):
    parent.pack_start(child, expand, expand, 0)
    return child


def icon(name, size=16):
    image = Gtk.Image.new_from_icon_name(name, Gtk.IconSize.BUTTON)
    image.set_pixel_size(size)
    return image


def button(title, glyph=None):
    widget = Gtk.Button()
    content = box(gap=7)
    content.set_halign(Gtk.Align.CENTER)
    if glyph:
        add(content, icon(glyph))
    add(content, label(title))
    widget.add(content)
    widget.get_accessible().set_name(title)
    return widget


def rule():
    return style(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), "rule")


def app_icon(size):
    data = resources.files(__package__).joinpath("icon.svg").read_bytes()
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.set_size(size, size)
    loader.write(data)
    loader.close()
    return loader.get_pixbuf()


class MouseGlyph(Gtk.DrawingArea):
    def __init__(self, which):
        super().__init__()
        self.which = which
        self.set_size_request(17, 20)
        self.connect("draw", self.paint)

    def paint(self, widget, cr):
        color = self.get_style_context().get_color(self.get_state_flags())
        Gdk.cairo_set_source_rgba(cr, color)
        cr.set_line_width(1.4)
        cr.move_to(2, 8)
        cr.curve_to(2, 0, 15, 0, 15, 8)
        cr.line_to(15, 12)
        cr.curve_to(15, 21, 2, 21, 2, 12)
        cr.close_path()
        cr.stroke()
        cr.move_to(2, 9.5)
        cr.line_to(15, 9.5)
        cr.stroke()
        if self.which == "Middle":
            cr.set_line_width(2.8)
            cr.move_to(8.5, 4)
            cr.line_to(8.5, 8)
            cr.stroke()
        else:
            if self.which == "Right":
                cr.translate(17, 0)
                cr.scale(-1, 1)
            cr.move_to(3, 8.5)
            cr.curve_to(3, 5, 5, 3, 8, 3)
            cr.line_to(8, 8.5)
            cr.close_path()
            cr.fill()
        return False


class Trace(Gtk.DrawingArea):
    def __init__(self):
        super().__init__()
        self.set_size_request(65, 25)
        self.values = []
        self.set_tooltip_text("Measured click rate over the last 12 seconds of activity")
        self.connect("draw", self.paint)

    def paint(self, widget, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        vals = self.values[-48:]
        vals = [0] * (48 - len(vals)) + vals
        peak = max(1, *vals)
        cr.set_source_rgb(.28, .40, .34)
        cr.set_line_width(1)
        for i in (0, 1, 2):
            y = 3 + (h - 6) * i / 2
            cr.move_to(0, y)
            cr.line_to(w, y)
        cr.stroke()
        cr.set_source_rgb(.58, .87, .67)
        cr.set_line_width(1.6)
        for i, value in enumerate(vals):
            x, y = 2 + (w - 5) * i / 47, h - 3 - (h - 6) * value / peak
            (cr.line_to if i else cr.move_to)(x, y)
        cr.stroke()
        cr.arc(x, y, 2.2, 0, math.tau)
        cr.fill()
        return False

"""Native GTK widgets, iconography and application palette."""

import math
import os
from functools import lru_cache
from importlib import resources

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gtk

CSS = """
.cf, .cf headerbar {{ font-family: "{font}"; font-size: {size}pt; color: {ink}; background: {bg}; }}
.cf headerbar {{ border: none; border-bottom: 1px solid {line}; box-shadow: none; min-height: 42px; }}
.cf .trace {{ color: {primary}; }}
.cf .brand {{ font-size: 1.22em; font-weight: 700; }}
.cf label {{ color: {ink}; }}
.cf .sub {{ color: {mute}; font-size: 0.91em; }}
.cf .heading {{ font-weight: bold; font-size: 1.22em; }}
.cf .label {{ font-weight: bold; font-size: 1em; }}
.cf .panel {{ background: {panel}; border: 1px solid {line}; border-radius: {radius}px; }}
.cf .hero {{ background: {panel}; border: 1px solid {line}; border-radius: {radius}px; }}
.cf .hero .heading {{ color: {ink}; }}
.cf .hero .metric {{ color: {ink}; font-size: 1.7em; font-weight: 600; font-feature-settings: "tnum"; }}
.cf .hero .caption {{ color: {mute}; font-size: 0.91em; }}
.cf .hero .badge {{ color: {accent}; background: {selected}; border-radius: {radius}px; padding: 3px 10px; font-size: 0.91em; font-weight: bold; }}
.cf .hero .running {{ color: {white}; background: {accent}; }}
.cf .hero .rule {{ background: {line}; }}
.cf .rule {{ background: {line}; min-height: 1px; }}
.cf .hero button {{ color: {mute}; background: transparent; border-color: {line}; min-height: 20px; padding: 3px 9px; font-size: 0.91em; }}
.cf .hero button label {{ color: {mute}; }}
.cf .hero button:hover {{ background: {selected}; }}
.cf button, .cf entry, .cf combobox button {{ color: {ink}; background: {panel}; border: 1px solid {line}; border-radius: 8px; box-shadow: none; text-shadow: none; min-height: 26px; padding: {density}px 10px; }}
.cf button:hover {{ background: {field}; border-color: {mute}; }}
.cf button:focus, .cf entry:focus {{ border-color: {accent}; }}
.cf button.selected {{ background: {selected}; border-color: {accent}; color: {accent}; }}
.cf button.selected label {{ color: {accent}; font-weight: bold; }}
.cf button:disabled, .cf button:disabled label {{ color: {mute}; }}
.cf entry {{ background: {field}; font-size: 1.08em; min-width: 26px; }}
.cf entry.invalid {{ border-color: {error}; }}
.cf .error {{ color: {error}; font-size: 0.91em; }}
.cf .mini button {{ min-height: 18px; padding: 3px 10px; font-size: 0.91em; }}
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
.cf .shortcut {{ font-family: monospace; font-size: 0.91em; background: {field}; border: 1px solid {line}; border-radius: 5px; padding: 2px 6px; }}
.cf .rail {{ background: {panel}; border-right: 1px solid {line}; }}
.cf .rail button {{ background: transparent; border-color: transparent; padding: 10px 12px; color: {mute}; }}
.cf .rail button label {{ color: {mute}; }}
.cf .rail button:hover {{ background: {field}; }}
.cf .rail button.selected {{ background: {selected}; color: {primary}; }}
.cf .rail button.selected label {{ color: {primary}; }}
.cf .rail .sub {{ font-size: 0.84em; font-weight: bold; }}
.cf .title {{ font-size: 1.55em; font-weight: bold; }}
.cf .hero .recording {{ color: #ffffff; background: #ad243f; }}
.cf .capture {{ background: {field}; border: 2px dashed {line}; border-radius: {radius}px; }}
.cf .armed {{ border-color: {error}; }}
.cf textview text, .cf treeview {{ color: {ink}; background: {field}; }}
.cf treeview:selected, .cf textview text selection {{ color: {white}; background: {primary}; }}
.cf button {{ transition: background-color 120ms ease-out; }}
.cf button:focus, .cf entry:focus, .cf .rail button:focus, .cf switch:focus {{ outline: 2px solid {primary}; outline-offset: -2px; }}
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
    return Gtk.Box(
        orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=gap
    )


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


@lru_cache(maxsize=6)
def app_icon(size):
    data = resources.files(__package__).joinpath("icon.svg").read_bytes()
    if os.getenv("FLATPAK_ID"):
        # Render only the embedded icon with the runtime's librsvg.
        import cairo

        gi.require_version("Rsvg", "2.0")
        from gi.repository import Rsvg

        image = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
        viewport = Rsvg.Rectangle()
        viewport.width = viewport.height = size
        Rsvg.Handle.new_from_data(data).render_document(cairo.Context(image), viewport)
        return Gdk.pixbuf_get_from_surface(image, 0, 0, size, size)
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
        color = self.get_style_context().get_color(self.get_state_flags())
        cr.set_source_rgba(color.red, color.green, color.blue, 0.18)
        cr.set_line_width(1)
        for i in (0, 1, 2):
            y = 3 + (h - 6) * i / 2
            cr.move_to(0, y)
            cr.line_to(w, y)
        cr.stroke()
        Gdk.cairo_set_source_rgba(cr, color)
        cr.set_line_width(1.6)
        for i, value in enumerate(vals):
            x, y = 2 + (w - 5) * i / 47, h - 3 - (h - 6) * value / peak
            (cr.line_to if i else cr.move_to)(x, y)
        cr.stroke()
        cr.arc(x, y, 2.2, 0, math.tau)
        cr.fill()
        return False

"""Click-through Wayland indicator. Read JSON lines from the voice process."""

import json
import math
import os
from pathlib import Path

import cairo
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, GtkLayerShell as Layer, Pango, PangoCairo


TITLES = {
    "loading": "Загружаю",
    "listening": "Слушаю",
    "processing": "Обрабатываю",
    "speaking": "Говорю",
    "error": "Ошибка",
}


def mix(a, b, amount):
    return tuple(x + (y - x) * amount for x, y in zip(a, b))


def palette():
    def rgb(value):
        color = Gdk.RGBA()
        if not color.parse(value):
            raise ValueError
        return color.red, color.green, color.blue

    try:
        data = json.loads((Path.home() / ".cache/wal/colors.json").read_text())
        bg = mix(rgb(data["special"]["background"]), rgb(data["colors"]["color1"]), 0.3)
        accent = rgb(data["colors"]["color5"])
    except (OSError, KeyError, TypeError, ValueError):
        bg, accent = rgb("#16212a"), rgb("#62c9ba")
    fg = (1, 1, 1) if sum(bg) < 1.6 else (0, 0, 0)
    return bg, fg, mix(accent, fg, 0.5)


class HUD(Gtk.Window):
    def __init__(self):
        super().__init__()
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_app_paintable(True)
        self.set_visual(self.get_screen().get_rgba_visual())
        Layer.init_for_window(self)
        Layer.set_namespace(self, "omvoid-voice")
        Layer.set_layer(self, Layer.Layer.OVERLAY)
        Layer.set_anchor(self, Layer.Edge.BOTTOM, True)
        Layer.set_margin(self, Layer.Edge.BOTTOM, 36)
        Layer.set_keyboard_mode(self, Layer.KeyboardMode.NONE)
        # GTK recreates the Wayland surface after hide(), including its input region.
        self.connect("map", lambda w: w.get_window().input_shape_combine_region(cairo.Region(), 0, 0))
        self.connect("draw", self.draw_hud)
        self.buffer = b""
        self.state = None
        self.hiding = True
        self.opacity = self.power = self.level = 0
        self.timer = None
        self.clear_at = None
        GLib.io_add_watch(0, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, self.read)

    def read(self, fd, condition):
        # A pipe read can contain several updates or part of a UTF-8 character.
        chunk = os.read(fd, 16384)
        if not chunk:
            Gtk.main_quit()
            return False
        *lines, self.buffer = (self.buffer + chunk).split(b"\n")
        for line in lines:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                self.update(event)
        return True

    def layout(self, value, font, lines):
        layout = self.create_pango_layout(" ".join(value.split()))
        layout.set_font_description(Pango.FontDescription.from_string(font))
        if layout.get_pixel_size()[0] > 360:
            layout.set_width(360 * Pango.SCALE)
            layout.set_wrap(Pango.WrapMode.WORD_CHAR)
            layout.set_ellipsize(Pango.EllipsizeMode.END)
            layout.set_height(-lines)
        return layout

    def update(self, event):
        state = event.get("state", "hidden" if self.hiding else self.state)
        self.hiding = state == "hidden"
        changed = not self.hiding and (state != self.state or not self.get_visible())
        if changed:
            self.state = state
            self.level = self.power = 0
            self.bg, self.fg, self.accent = palette()
        if isinstance(event.get("level"), (int, float)):
            self.level = min(1, max(0, event["level"]))
        if not self.hiding and (changed or "title" in event or "text" in event):
            if changed or "title" in event:
                title = event.get("title") or TITLES.get(state, "OMVOID")
                self.title = self.layout(title, "SF Pro Display Semi-Bold 12", 1)
            if changed or "text" in event:
                text = event.get("text") or ""
                self.body = self.layout(text, "SF Pro Display 11", 5 if state == "speaking" else 2)
                self.clear_at = GLib.get_monotonic_time() + 5_000_000 if state == "listening" and text else None
            tw, th = self.title.get_pixel_size()
            bw, bh = self.body.get_pixel_size()
            self.set_size_request(max(tw, bw) + 88, th + 32 + (bh + 4 if bw else 0))
            self.show()
        if not self.timer and self.get_visible():
            self.tick()

    def tick(self):
        if self.clear_at and GLib.get_monotonic_time() >= self.clear_at:
            self.update({"text": ""})
        self.opacity = max(0, self.opacity - 0.2) if self.hiding else min(1, self.opacity + 0.25)
        self.power += (self.level - self.power) * 0.5
        self.queue_draw()
        if not self.opacity:
            self.hide()
        if not self.get_visible() or (self.state == "error" and self.opacity == 1):
            self.timer = None
        elif not self.timer:
            self.timer = GLib.timeout_add(40, self.tick)
        return bool(self.timer)

    def draw_hud(self, window, cr):
        width, height = self.get_allocated_width(), self.get_allocated_height()
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self.opacity < 1:
            cr.push_group()
        for index, (x, y) in enumerate(((width - 21, 21), (width - 21, height - 21),
                                        (21, height - 21), (21, 21))):
            cr.arc(x, y, 18, (index - 1) * math.pi / 2, index * math.pi / 2)
        cr.close_path()
        cr.set_source_rgba(*self.bg, 0.96)
        cr.fill_preserve()
        cr.set_line_width(1.25)
        cr.set_source_rgba(*self.accent, 0.38)
        cr.stroke()
        cr.set_source_rgb(*self.fg)
        cr.move_to(66, 15)
        PangoCairo.show_layout(cr, self.title)
        cr.set_source_rgba(*self.fg, 0.79)
        cr.move_to(66, 19 + self.title.get_pixel_size()[1])
        PangoCairo.show_layout(cr, self.body)
        cr.new_path()
        cr.set_source_rgb(*self.accent)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        if self.state == "error":
            cr.set_line_width(2)
            cr.arc(38, height / 2, 11, 0, 2 * math.pi)
            cr.stroke()
            cr.move_to(38, height / 2 - 5)
            cr.rel_line_to(0, 6)
            cr.move_to(38, height / 2 + 5)
            cr.rel_line_to(0, 0.3)
            cr.stroke()
        else:
            self.waveform(cr, height)
        if self.opacity < 1:
            cr.pop_group_to_source()
            cr.paint_with_alpha(self.opacity)
        return True

    def waveform(self, cr, height):
        cr.set_line_width(3)
        phase = GLib.get_monotonic_time() / 120000
        for i in range(9):
            wave = (1 + math.sin(phase - i * 0.85)) / 2
            if self.state == "listening":
                size = 1 + (1 + self.power * 10) * wave
            else:
                size = 1 + (8 if self.state == "speaking" else 5) * wave
            cr.move_to(20 + 4.5 * i, height / 2 - size)
            cr.rel_line_to(0, 2 * size)
        cr.stroke()


if __name__ == "__main__":
    if not Layer.is_supported():
        raise SystemExit("OMVOID Voice requires Wayland layer-shell")
    hud = HUD()
    Gtk.main()

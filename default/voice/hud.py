"""Click-through Wayland indicator. Read JSON lines from the voice process."""

import colorsys
import json
import math
import os
from pathlib import Path
import stat
import sys
import time

import cairo
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell as Layer, Pango, PangoCairo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import settings


WIDTH, HEIGHT = 440, 86
LEFT, RIGHT = 78, WIDTH - 22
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
        tint = rgb(data["colors"]["color1"])
        bg = mix(rgb(data["special"]["background"]), tint, 0.3)
        accent = rgb(data["colors"]["color5"])
    except (OSError, KeyError, TypeError, ValueError):
        bg, tint, accent = rgb("#16212a"), rgb("#677ce8"), rgb("#62c9ba")
    fg = (1, 1, 1) if sum(bg) < 1.6 else (0, 0, 0)

    def lit(color):
        hue, _, saturation = colorsys.rgb_to_hls(*color)
        return colorsys.hls_to_rgb(hue, 0.67 if fg[0] else 0.35, min(0.95, saturation * 2.5))

    return bg, fg, mix(accent, fg, 0.5), (lit(tint), lit(accent))


def glow(cr, x, y, rx, ry, color, alpha):
    cr.save()
    cr.translate(x, y)
    cr.scale(rx, ry)
    light = cairo.RadialGradient(0, 0, 0, 0, 0, 1)
    for stop, amount in ((0, 1), (0.55, 0.92), (0.82, 0.38), (1, 0)):
        light.add_color_stop_rgba(stop, *color, alpha * amount)
    cr.set_source(light)
    cr.rectangle(-1, -1, 2, 2)
    cr.fill()
    cr.restore()


def smooth(value):
    return value * value * (3 - 2 * value)


class UserEffect:
    """Trusted user code. Render into a reusable layer without access to the caption surface."""

    def __init__(self, key):
        path = settings.user_effects()[key]
        # Recheck the opened file. Never import a different cached .pyc.
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
                raise ValueError("Unsafe effect file")
            module = {"__name__": "omvoid_voice_effect", "__file__": str(path)}
            exec(compile(source.read(), str(path), "exec"), module)
        self.draw = module["draw"]
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, WIDTH, HEIGHT)

    def paint(self, cr, state, level, colors):
        # A Cairo error permanently invalidates its context, even across save/restore.
        layer = cairo.Context(self.surface)
        layer.set_operator(cairo.OPERATOR_CLEAR)
        layer.paint()
        layer.set_operator(cairo.OPERATOR_OVER)
        self.draw(layer, WIDTH, HEIGHT, state, level, time.monotonic(), colors)
        cr.set_source_surface(self.surface)
        cr.paint()


class Fade:
    """Swap glyphs only at zero opacity, even when several updates arrive together."""

    def __init__(self):
        self.current = self.target = None
        self.alpha = 0

    def step(self, elapsed):
        if self.current is not self.target:
            remaining = self.alpha * 0.08
            if elapsed < remaining:
                self.alpha -= elapsed / 0.08
                return
            self.current, self.alpha = self.target, 0
            elapsed -= remaining
        self.alpha = min(1, self.alpha + elapsed / 0.16)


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
        Layer.set_keyboard_mode(self, Layer.KeyboardMode.NONE)
        # GTK recreates the Wayland surface after hide(), including its input region.
        self.connect("map", lambda w: w.get_window().input_shape_combine_region(cairo.Region(), 0, 0))
        self.connect("draw", self.draw_hud)
        self.buffer = b""
        self.state = self.timer = self.deadline = None
        self.hiding, self.closing = True, False
        self.opacity = self.power = self.level = 0
        self.heading, self.body = Fade(), Fade()
        self.text = self.source = None
        self.requested = None
        self.appearance()
        try:
            self.config = Gio.File.new_for_path(str(settings.CONFIG)).monitor_file(Gio.FileMonitorFlags.NONE)
            self.config.connect("changed", self.appearance)
        except GLib.Error:
            pass  # Even without file watches, apply the saved style at startup.
        GLib.io_add_watch(0, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, self.read)

    def appearance(self, *_):
        try:
            effect = settings.load()["effect"]
        except (ValueError, OSError):
            effect = "panel"
        if effect == self.requested:
            return
        self.requested, self.custom = effect, None
        if effect.startswith("user:"):
            try:
                self.custom = UserEffect(effect)
            except (Exception, SystemExit):
                pass
            effect = "panel"
        self.effect = effect
        edge, panel = effect == "edge", effect == "panel"
        Layer.set_anchor(self, Layer.Edge.LEFT, edge)
        Layer.set_anchor(self, Layer.Edge.RIGHT, not panel)
        Layer.set_margin(self, Layer.Edge.BOTTOM, 0 if edge else 36 if panel else 12)
        Layer.set_margin(self, Layer.Edge.RIGHT, 0 if edge or panel else 12)
        width = WIDTH if panel else 530
        self.set_size_request(1 if edge else width, HEIGHT if panel else 196)
        self.queue_draw()

    def read(self, fd, condition):
        # A pipe read can contain several updates or part of a UTF-8 character.
        chunk = os.read(fd, 16384)
        if not chunk:
            self.closing = True
            if self.get_visible():
                self.update({"state": "hidden"})
            else:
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

    def layout(self, value, font, width=None):
        layout = self.create_pango_layout(value)
        layout.set_font_description(Pango.FontDescription.from_string("SF Pro Display " + font))
        if width:
            layout.set_width(width * Pango.SCALE)
            layout.set_wrap(Pango.WrapMode.WORD_CHAR)
        return layout

    def page(self, index):
        # Keep Pango's original line breaks, including long words and multibyte text.
        self.index = index
        count = (self.lines.get_line_count() + 1) // 2
        number = f"{index + 1} / {count}" if count > 1 else ""
        label = "   ·   ".join(filter(None, (self.source, number)))
        detail = self.layout(label, "Medium 12px", 150) if label else None
        if detail:
            # Keep the page number visible even with a long provider name.
            detail.set_ellipsize(Pango.EllipsizeMode.START)
        self.body.target = self.lines, index, detail, bool(self.text)
        if index + 1 < count:
            self.deadline = time.monotonic() + 4
        else:
            self.expire_last_page()

    def expire_last_page(self):
        self.deadline = time.monotonic() + 5 if self.state == "listening" and self.text else None

    def update(self, event):
        state = event.get("state", "hidden" if self.hiding else self.state)
        self.hiding = state == "hidden"
        changed = not self.hiding and (state != self.state or not self.get_visible())
        if changed:
            self.state = state
            self.level = 0
            self.bg, self.fg, self.accent, self.lights = palette()
        if isinstance(event.get("level"), (int, float)):
            self.level = min(1, max(0, event["level"]))
        if self.hiding:
            self.source = None
        elif any(key in event for key in ("state", "title", "text", "source")):
            source = event.get("source")
            source = " ".join(source.split()) if isinstance(source, str) else ""
            source_changed = source != self.source
            self.source = source
            if changed or "title" in event:
                title = event.get("title") or TITLES.get(state, "OMVOID Voice")
                if not self.heading.target or self.heading.target.get_text() != title:
                    self.heading.target = self.layout(title, "Semi-Bold 16px")
                    self.heading.target.set_ellipsize(Pango.EllipsizeMode.END)
            text = " ".join((event.get("text") or "").split()) if changed or "text" in event else self.text
            if text != self.text:
                self.text = text
                self.lines = self.layout(text or "OMVOID Voice", "14px", RIGHT - LEFT)
                self.page(0)
            elif source_changed:
                self.page(self.index)
            elif changed and (self.index + 1) * 2 >= self.lines.get_line_count():
                # An answer can continue across the transition back to listening.
                self.expire_last_page()
            self.show()
        if not self.timer and self.get_visible():
            self.last = time.monotonic()
            self.timer = GLib.timeout_add(33, self.tick)

    def tick(self):
        now = time.monotonic()
        elapsed, self.last = min(0.08, now - self.last), now
        if not self.hiding and self.deadline and now >= self.deadline:
            if (self.index + 1) * 2 < self.lines.get_line_count():
                self.page(self.index + 1)
            else:
                self.update({"text": ""})
        change = elapsed / 0.16
        self.opacity = max(0, self.opacity - change) if self.hiding else min(1, self.opacity + change)
        self.heading.step(elapsed)
        # Stagger concurrent changes so the entire caption never blinks out.
        if self.heading.current is self.heading.target or not self.body.current:
            self.body.step(elapsed)
        self.power += (self.level - self.power) * 0.45
        self.queue_draw()
        if not self.opacity:
            self.hide()
            self.heading, self.body = Fade(), Fade()
            self.text = self.deadline = None
            if self.closing:
                Gtk.main_quit()
        if not self.get_visible() or (self.state == "error" and not self.deadline
                                      and self.opacity == self.heading.alpha == self.body.alpha == 1):
            self.timer = None
        return bool(self.timer)

    def draw_hud(self, window, cr):
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self.opacity < 1:
            cr.push_group()
        if self.effect == "panel":
            if self.custom:
                try:
                    self.custom.paint(cr, self.state, self.power, (self.bg, self.fg, self.accent, *self.lights))
                except (Exception, SystemExit):
                    self.custom = None
            if not self.custom:
                self.panel(cr)
        else:
            self.ambient(cr)
        self.caption(cr)
        if self.opacity < 1:
            cr.pop_group_to_source()
            cr.paint_with_alpha(smooth(self.opacity))
        return True

    def panel(self, cr):
        for index, (x, y) in enumerate(((WIDTH - 21, 21), (WIDTH - 21, HEIGHT - 21),
                                        (21, HEIGHT - 21), (21, 21))):
            cr.arc(x, y, 18, (index - 1) * math.pi / 2, index * math.pi / 2)
        cr.close_path()
        cr.set_source_rgba(*self.bg, 0.96)
        cr.fill_preserve()
        cr.set_line_width(1.25)
        cr.set_source_rgba(*self.accent, 0.38)
        cr.stroke()
        cr.new_path()
        cr.arc(40, HEIGHT / 2, 24, 0, 2 * math.pi)
        cr.set_source_rgba(*self.accent, 0.10)
        cr.fill()
        cr.set_source_rgb(*self.accent)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        if self.state == "error":
            cr.set_line_width(2)
            cr.arc(40, HEIGHT / 2, 11, 0, 2 * math.pi)
            cr.stroke()
            cr.move_to(40, HEIGHT / 2 - 5)
            cr.rel_line_to(0, 6)
            cr.move_to(40, HEIGHT / 2 + 5)
            cr.rel_line_to(0, 0.3)
            cr.stroke()
        else:
            self.waveform(cr)

    def caption(self, cr):
        centered = self.effect in ("edge", "ribbons")
        detail = self.body.current[2] if self.body.current else None
        detail_width = detail.get_pixel_size()[0] if detail else 0
        detail_x = RIGHT - detail_width
        if self.heading.current:
            # Measure the visible page, since heading and body fade independently.
            available = (RIGHT - LEFT - detail_width - 12) * Pango.SCALE
            if self.heading.current.get_width() != available:
                self.heading.current.set_width(available)
            cr.set_source_rgba(*self.fg, smooth(self.heading.alpha))
            x = LEFT
            if centered:
                heading_width = self.heading.current.get_pixel_size()[0]
                x = (WIDTH - heading_width - (detail_width + 12 if detail else 0)) / 2
                detail_x = x + heading_width + 12
            cr.move_to(x, 17)
            PangoCairo.show_layout(cr, self.heading.current)
        if self.body.current:
            lines, page, detail, has_text = self.body.current
            alpha = smooth(self.body.alpha)
            if detail:
                cr.set_source_rgba(*self.accent, alpha)
                cr.move_to(detail_x, 20)
                PangoCairo.show_layout(cr, detail)
            cr.set_source_rgba(*(self.fg if has_text else self.accent), alpha * (0.85 if self.effect == "panel" else 1))
            first = page * 2
            baseline = 56 if lines.get_line_count() == 1 else 51
            for i in range(min(2, lines.get_line_count() - first)):
                line = lines.get_line_readonly(first + i)
                x = (WIDTH - line.get_pixel_extents()[1].width) / 2 if centered else LEFT
                cr.move_to(x, baseline + i * 17)
                PangoCairo.show_layout_line(cr, line)

    def ambient(self, cr):
        edge = self.effect == "edge"
        halo = self.effect == "halo"
        w = self.get_allocated_width()
        t = time.monotonic() if self.state != "error" else 0
        power = self.power if self.state == "listening" else 0.48 + 0.22 * math.sin(5 * t)
        cool, warm = self.lights
        # Fade to transparent inside the surface, even over light windows.
        y = 76 if self.effect == "ribbons" else 96
        if edge:
            shade = cairo.LinearGradient(0, 0, 0, 196)
            for stop, alpha in ((0, 0), (0.4, 0.74), (1, 0.88)):
                shade.add_color_stop_rgba(stop, *self.bg, alpha)
            cr.set_source(shade)
            cr.paint()
        else:
            glow(cr, w / 2, y, 265, 76, self.bg, 0.98)
        cr.save()
        if halo:
            cr.translate(w / 2 - 180, y)
            glow(cr, 0, 0, 58, 58, cool, 0.24)
            cr.rotate(t * 1.6)
            for i in range(8):
                cr.rotate(math.pi / 8)
                cr.save()
                cr.scale(1, 0.88 - power * 0.34)
                cr.arc(0, 0, 24 + 4 * power * math.sin(4 * t + i), 0, math.tau)
                cr.set_source_rgba(*mix(cool, warm, i / 7), 0.78)
                cr.set_line_width(1.35)
                cr.stroke()
                cr.restore()
        else:
            cr.translate(w / 2, 173 if edge else 143)
            self.ribbons(cr, w / 2 if edge else 173, edge, t, power)
        cr.restore()
        cr.translate((w - WIDTH) / 2, y - HEIGHT / 2)

    def ribbons(self, cr, radius, edge, t, power):
        cool, warm = self.lights
        for i, color in enumerate((cool, warm, mix(cool, self.fg, 0.45))):
            phase = t * (1.4 + i * 0.24) + 2.1 * i
            x = radius * (i - 1 + 0.26 * math.sin(phase)) * 0.59
            glow(cr, x, 0, radius * 0.68, 48 + 38 * power if edge else 47, color, 0.19 + power * 0.16)
            for k in range(97):
                u = k / 48 - 1
                wave = math.sin(u * (4 + i) + phase) + 0.36 * math.sin(11 * u - phase)
                lift = (10 + power * 18) * (1 - u * u) * wave
                cr.line_to(radius * u, lift + 5 * math.sin(phase - u * 4))
            # Taper both ends and build up the luminous fold without a blur pass.
            for width, alpha in ((16, 0.07), (6, 0.2), (1.6, 0.96)):
                gradient = cairo.LinearGradient(-radius, 0, radius, 0)
                for stop, amount in ((0, 0.5 if edge else 0), (0.5, 1), (1, 0.5 if edge else 0)):
                    gradient.add_color_stop_rgba(stop, *color, amount * alpha)
                cr.set_source(gradient)
                cr.set_line_width(width)
                cr.stroke_preserve()
            cr.new_path()

    def waveform(self, cr):
        cr.set_line_width(3)
        phase = time.monotonic() / 0.12
        for i in range(9):
            wave = (1 + math.sin(phase - i * 0.85)) / 2
            if self.state == "listening":
                size = 1 + (1 + self.power * 10) * wave
            else:
                size = 1 + (8 if self.state == "speaking" else 5) * wave
            cr.move_to(24 + 4 * i, HEIGHT / 2 - size)
            cr.rel_line_to(0, 2 * size)
        cr.stroke()


if __name__ == "__main__":
    if not Layer.is_supported():
        raise SystemExit("OMVOID Voice requires Wayland layer-shell")
    hud = HUD()
    Gtk.main()

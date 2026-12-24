"""Local project selection and explicit approvals. Content never uses markup."""

from pathlib import Path

from settings import LANGUAGES, requires_confirmation, tr


def _gtk():
    # Import GTK only when showing a dialog, never during a headless preview.
    import gi
    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, Gtk, Pango
    if not Gtk.init_check()[0]:
        raise RuntimeError("A desktop session is required to review this request")
    return Gdk, Gtk, Pango


def _close(dialog):
    # No GTK loop runs while Voice listens. Finish the Wayland unmap before
    # the next desktop action can change focus or the microphone reopens.
    display = dialog.get_display()
    dialog.destroy()
    display.sync()


def entry(title, cancel, accept, *, secret=False):
    # GTK's own emoji chooser works without a Rofi plugin. Passwords never enter Rofi history.
    _, Gtk, _ = _gtk()
    prompt = Gtk.Dialog(title=title, modal=True, resizable=False)
    try:
        prompt.set_border_width(12)
        field = Gtk.Entry(visibility=not secret, width_chars=40, show_emoji_icon=not secret)
        if secret:
            field.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        prompt.get_content_area().add(field)
        prompt.add_button(cancel, Gtk.ResponseType.CANCEL)
        prompt.add_button(accept, Gtk.ResponseType.ACCEPT)
        prompt.show_all()
        if not secret:
            from gi.repository import GLib
            GLib.idle_add(field.emit, "insert-emoji")
        if prompt.run() == Gtk.ResponseType.ACCEPT:
            return field.get_text()
    finally:
        _close(prompt)


def choose_folder(cfg) -> Path | None:
    _, Gtk, _ = _gtk()
    lang = LANGUAGES.index(cfg["language"])
    title = ("Choose a project folder", "Выбери папку проекта", "Projektordner auswählen",
             "Elige la carpeta del proyecto")[lang]
    dialog = Gtk.FileChooserDialog(title=title, action=Gtk.FileChooserAction.SELECT_FOLDER,
                                   local_only=True, create_folders=False, modal=True)
    try:
        dialog.add_button(tr(cfg, "cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(("Select", "Выбрать", "Auswählen", "Elegir")[lang], Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        if dialog.run() == Gtk.ResponseType.ACCEPT:
            path = dialog.get_filename()
            if path and Path(path).is_dir():
                return Path(path)
        return None
    finally:
        _close(dialog)


def _fill(view, content, diff):
    buf = view.get_buffer()
    if not diff:
        buf.set_text(content)
        return
    fg = view.get_style_context().get_color(view.get_state_flags())
    dark = fg.red + fg.green + fg.blue > 1.5
    add = buf.create_tag("added", foreground="#81e6ae" if dark else "#146738")
    remove = buf.create_tag("removed", foreground="#ffa4a4" if dark else "#a32126")
    for line in content.splitlines(keepends=True):
        if line.startswith(("+", "-")) and not line.startswith(("+++ ", "--- ")):
            buf.insert_with_tags(buf.get_end_iter(), line, add if line[0] == "+" else remove)
        else:
            buf.insert(buf.get_end_iter(), line)
    buf.place_cursor(buf.get_start_iter())


def show(cfg, title, message, content, default=""):
    """Without dialogs the caller displays the requested content on the Voice panel."""
    if not requires_confirmation(cfg, "preview"):
        return content
    review(cfg, title, message, content)
    return default


def review(cfg, title: str, message: str, content: str, accept: str | None = None, *,
           kind=None, diff=False, speech=None, details=None, choices=None, image=None, points=None) -> bool | str:
    # Never infer a permission level from a yes/no preference.
    if not requires_confirmation(cfg, kind):
        return bool(accept) and not choices
    Gdk, Gtk, Pango = _gtk()
    dialog = Gtk.Dialog(title="OMVOID Voice", modal=True, resizable=False)
    try:
        dialog.set_default_size(*((560, 230) if speech else (720, 460)))
        dialog.set_border_width(12)
        area = dialog.get_content_area()
        area.set_spacing(10)
        heading = Gtk.Label(label=title, xalign=0, wrap=True, max_width_chars=64,
                            wrap_mode=Pango.WrapMode.WORD_CHAR)
        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_weight_new(Pango.Weight.BOLD))
        attrs.insert(Pango.attr_scale_new(1.2))
        heading.set_attributes(attrs)
        area.pack_start(heading, False, False, 0)
        if message:
            area.pack_start(Gtk.Label(label=message, xalign=0, wrap=True, max_width_chars=76,
                                      wrap_mode=Pango.WrapMode.WORD_CHAR), False, False, 0)
        scroll = Gtk.ScrolledWindow(shadow_type=Gtk.ShadowType.IN, margin_bottom=8)
        view = Gtk.TextView(editable=False, monospace=True, accepts_tab=False, cursor_visible=False,
                            left_margin=12, right_margin=12, top_margin=10, bottom_margin=10,
                            wrap_mode=Gtk.WrapMode.NONE if diff else Gtk.WrapMode.WORD_CHAR)
        scroll.add(view)
        area.pack_start(scroll, True, True, 0)
        if choices:
            access = Gtk.ComboBoxText()
            for key, label in choices.items():
                access.append(key, label)
            access.set_active(0)
            area.pack_start(access, False, False, 0)
        if details:
            label = ("Show full request", "Показать запрос целиком", "Ganze Anfrage anzeigen",
                     "Mostrar solicitud completa")[LANGUAGES.index(cfg["language"])]
            toggle = Gtk.CheckButton(label=label)
            toggle.connect("toggled", lambda box: _fill(view, details if box.get_active() else content, False))
            area.pack_start(toggle, False, False, 0)
        close = ("Close", "Закрыть", "Schließen", "Cerrar")[LANGUAGES.index(cfg["language"])]
        cancel = dialog.add_button(tr(cfg, "cancel") if accept else close, Gtk.ResponseType.CANCEL)
        if accept:
            dialog.add_button(accept, Gtk.ResponseType.ACCEPT).set_use_underline(False)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)

        def key_press(window, event):
            if event.keyval == Gdk.KEY_Escape:
                window.response(Gtk.ResponseType.CANCEL)
            elif event.keyval in (Gdk.KEY_Page_Up, Gdk.KEY_Page_Down):
                adj = scroll.get_vadjustment()
                step = adj.get_page_increment() * (1 if event.keyval == Gdk.KEY_Page_Down else -1)
                adj.set_value(adj.get_value() + step)
            else:
                return False
            return True

        dialog.connect("key-press-event", key_press)
        _fill(view, content.replace("\0", "␀"), diff)
        if image:
            from gi.repository import GdkPixbuf
            loader = GdkPixbuf.PixbufLoader.new_with_type("png")
            loader.write(image)
            loader.close()
            frame = loader.get_pixbuf()
            w, h = frame.get_width(), frame.get_height()
            scale = min(1, 660 / w, 300 / h)
            preview = frame.scale_simple(max(1, int(w * scale)), max(1, int(h * scale)), GdkPixbuf.InterpType.BILINEAR)
            if points:
                # Annotate only the scaled preview. The input check needs the original pixels.
                import cairo
                surface = Gdk.cairo_surface_create_from_pixbuf(preview, 1, None)
                pen = cairo.Context(surface)
                for i, (x, y) in enumerate(zip(points[::2], points[1::2])):
                    if not (type(x) is type(y) is int and 0 <= x < w and 0 <= y < h):
                        raise ValueError("Invalid pointer location")
                    pen.arc(x * scale, y * scale, 8, 0, 6.284)
                    pen.set_source_rgb(0, 0, 0)
                    pen.set_line_width(5)
                    pen.stroke_preserve()
                    pen.set_source_rgb(*((1, .75, .1) if i else (0, 1, 1)))
                    pen.set_line_width(3)
                    pen.stroke()
                preview = Gdk.pixbuf_get_from_surface(surface, 0, 0, preview.get_width(), preview.get_height())
            buf = view.get_buffer()
            buf.insert_pixbuf(buf.get_end_iter(), preview)
        if speech:
            from speech import CONFIRM
            scroll.set_min_content_height(110)
            hint = Gtk.Label(label="…", xalign=0)
            area.pack_start(hint, False, False, 0)
        dialog.show_all()
        cancel.grab_focus()
        if not speech:
            response = dialog.run()
        else:
            import threading
            from gi.repository import GLib
            stopped = threading.Event()

            def update(accepted=None):
                if not stopped.is_set():
                    if accepted is None:
                        hint.set_text(f'🎙  «{CONFIRM[cfg["language"]]}»   ·   Esc')
                    else:
                        dialog.response(Gtk.ResponseType.ACCEPT if accepted else Gtk.ResponseType.CANCEL)
                return False

            def listen():
                try:
                    accepted = speech.confirm(lambda _: None, on_ready=lambda: GLib.idle_add(update),
                                              cancel=stopped.is_set)
                except (RuntimeError, OSError, ValueError):
                    accepted = False
                GLib.idle_add(update, accepted is True)

            worker = threading.Thread(target=listen, daemon=True)
            worker.start()
            try:
                response = dialog.run()
            finally:
                stopped.set()
                worker.join()
        if not accept or response != Gtk.ResponseType.ACCEPT:
            return False
        return access.get_active_id() if choices else True
    finally:
        _close(dialog)

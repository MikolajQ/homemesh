"""`homemesh notice`: the message itself, across every screen of the desktop.

Started by message-serve (message.py) inside the desktop, with the text on
standard input. Dark, large and plain; a click or Esc closes it. With a
time limit it counts down (a small number in a corner), but only while the
screen is unlocked: a message that arrives at a locked computer waits to be seen.
"""

import argparse
import os
import sys

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from . import APP_ID, desktop, message  # noqa: E402
from .i18n import _  # noqa: E402

CSS = """
window.notice { background-color: #101317; color: #f4f4f4; }
.notice-from { color: alpha(#f4f4f4, 0.72); }
.notice-corner { color: alpha(#f4f4f4, 0.32); }
"""
CLOSE_KEYS = (Gdk.KEY_Escape, Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space)


def text_size(text, height):
    """Pixels for the text on a screen `height` pixels high: short ones large."""
    length = len(text)
    share = 0.085 if length <= 40 else 0.06 if length <= 120 else 0.042 if length <= 400 else 0.03
    return max(16, int(height * share))


def sizes_css(index, height, text):
    """Sizes for the windows of one monitor, by its height. In CSS rather than Pango
    attributes: GTK measures max-width-chars in the widget's own font."""
    return (f".notice-m{index} .notice-text {{ font-size: {text_size(text, height)}px; }}\n"
            f".notice-m{index} .notice-from {{ font-size: {max(14, int(height * 0.03))}px; }}\n"
            f".notice-m{index} .notice-corner {{ font-size: {max(11, int(height * 0.013))}px; }}\n")


class Notice(Gtk.Application):
    def __init__(self, text, seconds, sender):
        super().__init__(application_id=APP_ID + ".Message", flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.text, self.left, self.sender = text, seconds, sender
        self.windows, self.counters = [], []
        self.bus = desktop.session_bus(os.environ)
        self.told = False

    def do_activate(self):
        display = Gdk.Display.get_default()
        monitors = display.get_monitors()
        screens = [monitors.get_item(index) for index in range(monitors.get_n_items())] or [None]
        css = CSS + "".join(sizes_css(index, self._height(monitor), self.text)
                            for index, monitor in enumerate(screens))
        provider = Gtk.CssProvider()
        provider.load_from_data(css.encode())
        Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        for index, monitor in enumerate(screens):
            window = self._window(index, self._height(monitor))
            if monitor is not None:
                window.fullscreen_on_monitor(monitor)
            else:
                window.fullscreen()
            window.present()
        self._count()
        if self.left:
            GLib.timeout_add_seconds(1, self._tick)
        GLib.idle_add(self._shown)

    @staticmethod
    def _height(monitor):
        return monitor.get_geometry().height if monitor is not None else 1080

    def _window(self, index, height):
        window = Gtk.ApplicationWindow(application=self, title=_("Message"), decorated=False)
        window.add_css_class("notice")
        window.add_css_class(f"notice-m{index}")
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=int(height * 0.03),
                       valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        body.set_margin_start(int(height * 0.08))
        body.set_margin_end(int(height * 0.08))
        words = Gtk.Label(label=self.text, wrap=True, justify=Gtk.Justification.CENTER,
                          wrap_mode=Pango.WrapMode.WORD_CHAR, max_width_chars=32)
        words.add_css_class("notice-text")
        body.append(words)
        if self.sender:
            sender = Gtk.Label(label=_("from {name}").format(name=self.sender))
            sender.add_css_class("notice-from")
            body.append(sender)
        overlay = Gtk.Overlay()
        overlay.set_child(body)
        margin = max(8, int(height * 0.02))
        # Small and dim in the corners: the message itself is what matters.
        counter = Gtk.Label(valign=Gtk.Align.END, halign=Gtk.Align.START, margin_start=margin,
                            margin_bottom=margin)
        escape = Gtk.Label(label="Esc", valign=Gtk.Align.END, halign=Gtk.Align.END, margin_end=margin,
                           margin_bottom=margin)
        for corner in (counter, escape):
            corner.add_css_class("notice-corner")
            overlay.add_overlay(corner)
        self.counters.append(counter)
        window.set_child(overlay)
        click = Gtk.GestureClick()
        click.connect("released", lambda *_a: self.quit())
        window.add_controller(click)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        window.add_controller(keys)
        self.windows.append(window)
        return window

    def _key(self, _controller, key, _code, _state):
        if key in CLOSE_KEYS:
            self.quit()
            return True
        return False

    def _shown(self):
        """Tell message-serve that the window is up; nothing more goes to it."""
        try:
            os.write(1, message.READY + b"\n")
        except OSError:
            pass
        null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, 1)
        os.close(null)
        return False

    def _count(self):
        """Seconds left, bare, in the bottom left corner; nothing without a time limit.
        While the screen is locked the number simply stands still."""
        for counter in self.counters:
            counter.set_text(str(self.left) if self.left else "")

    def _tick(self):
        if desktop.locked(self.bus):
            return True
        self.left -= 1
        if self.left <= 0:
            self.quit()
            return False
        self._count()
        return True


def run(argv):
    parser = argparse.ArgumentParser(prog="homemesh notice")
    parser.add_argument("--seconds", type=int, default=message.DEFAULT_SECONDS)
    parser.add_argument("--from", dest="sender")
    args = parser.parse_args(argv)
    text = sys.stdin.read(message.LIMIT * 4).strip()[:message.LIMIT]
    if not text:
        return 1
    seconds = min(max(args.seconds, 0), message.MAX_SECONDS)
    return Notice(text, seconds, args.sender).run([sys.argv[0]])

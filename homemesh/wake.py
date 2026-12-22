"""Turning a sleeping screen on, for someone who looks at it from elsewhere.

First the way a person would: a nudge of the mouse. The desktop then counts
as used again, so whatever turned the screen off (swayidle, the desktop's
own power settings) turns it on and, left alone, off again later. A lock
screen stays locked. Only when that is not enough (a closed lid) is the
screen turned on directly, and turned off again after the look if the lid
is still closed (and no other monitor is connected, which someone may use).

wlroots compositors (labwc, sway, Wayfire, Hyprland, niri…) are asked in the
Wayland protocol itself, a few messages through a socket, so nothing has to
be installed; KDE Plasma and GNOME through the session bus.
"""

import glob
import os
import shutil
import socket
import struct
import subprocess
import time

from . import desktop, screen

NUDGED, TURNED_ON = 1.5, 3.0  # seconds a screen gets to turn on
LID = "/proc/acpi/button/lid/*/state"
BUILT_IN = ("eDP", "LVDS", "DSI")


def lid_closed():
    for path in glob.glob(LID):
        try:
            with open(path) as f:
                if "closed" in f.read():
                    return True
        except OSError:
            continue
    return False


class Wayland:
    """As much of a Wayland client as this takes. OSError when anything goes wrong."""

    DISPLAY, REGISTRY = 1, 2

    def __init__(self, env):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(3)
        self.last, self.globals, self.buffer = self.REGISTRY, [], b""
        try:
            self.sock.connect(desktop.wayland_socket(env) or "")
            self.send(self.DISPLAY, 1, struct.pack("=I", self.REGISTRY))  # get_registry
            self.roundtrip()
        except OSError:
            self.close()
            raise

    def close(self):
        self.sock.close()

    def new(self):
        self.last += 1
        return self.last

    def send(self, target, opcode, arguments=b""):
        self.sock.sendall(struct.pack("=II", target, (8 + len(arguments)) << 16 | opcode) + arguments)

    def _event(self):
        """(object, opcode, arguments) of the next event."""
        while True:
            if len(self.buffer) >= 8:
                source, word = struct.unpack_from("=II", self.buffer)
                size = word >> 16
                if size < 8:
                    raise OSError("not Wayland")
                if len(self.buffer) >= size:
                    arguments, self.buffer = self.buffer[8:size], self.buffer[size:]
                    return source, word & 0xFFFF, arguments
            data = self.sock.recv(65536)
            if not data:
                raise OSError("the compositor hung up")
            self.buffer += data

    def roundtrip(self):
        """Until the compositor has done everything sent so far."""
        callback = self.new()
        self.send(self.DISPLAY, 0, struct.pack("=I", callback))  # sync
        while True:
            source, opcode, arguments = self._event()
            if source == callback:
                return
            if source == self.DISPLAY and opcode == 0:
                raise OSError("Wayland protocol error")
            if source == self.REGISTRY and opcode == 0:
                name, length = struct.unpack_from("=II", arguments)
                self.globals.append((name, arguments[8:8 + length - 1].decode(errors="replace")))

    def bind(self, interface):
        """The new objects for every global of that interface."""
        text = interface.encode() + b"\0"
        padded = text + bytes(-len(text) % 4)
        objects = []
        for name, kind in self.globals:
            if kind == interface:
                objects.append(self.new())
                self.send(self.REGISTRY, 0, struct.pack("=II", name, len(text)) + padded
                          + struct.pack("=II", 1, objects[-1]))
        return objects

    def nudge(self):
        """The pointer a pixel to the right and back."""
        managers = self.bind("zwlr_virtual_pointer_manager_v1")
        if not managers:
            return False
        pointer = self.new()
        self.send(managers[0], 0, struct.pack("=II", 0, pointer))  # create_virtual_pointer, any seat
        for step in (1, -1):
            self.send(pointer, 0, struct.pack("=Iii", int(time.monotonic() * 1000) & 0xFFFFFFFF, step * 256, 0))
            self.send(pointer, 4)  # frame
            self.roundtrip()
        self.send(pointer, 8)  # destroy
        self.roundtrip()
        return True

    def power(self, on):
        """All monitors on or off."""
        managers = self.bind("zwlr_output_power_manager_v1")
        if not managers:
            return False
        for output in self.bind("wl_output"):
            control = self.new()
            self.send(managers[0], 0, struct.pack("=II", control, output))  # get_output_power
            self.send(control, 0, struct.pack("=I", int(on)))  # set_mode
        self.roundtrip()
        return True


class Waker:
    """Wakes the screen of the desktop `env`; close() when nobody looks any more."""

    def __init__(self, env):
        self.env, self.way = env, screen.backend(env)
        self.forced = False

    def wake(self):
        """Is a screen on now?"""
        for act, seconds in ((self._nudge, NUDGED), (self._turn_on, TURNED_ON)):
            try:
                act()
            except Exception:  # OSError, GLib.Error, no python-gobject: the next way, or "no"
                continue
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                if screen.monitors()[0]:
                    self.forced = self.forced or act == self._turn_on
                    return True
                time.sleep(0.1)
        return False

    def close(self):
        on, off = screen.monitors()
        if self.forced and lid_closed() and all(name.startswith(BUILT_IN) for name in on + off):
            try:
                self._power(False)
            except Exception:
                pass
        self.forced = False

    def _wayland(self, method, *arguments):
        client = Wayland(self.env)
        try:
            if not getattr(client, method)(*arguments):
                raise OSError("this compositor cannot do that")
        finally:
            client.close()

    def _nudge(self):
        if self.way == "grim":
            self._wayland("nudge")
        elif self.way == "spectacle":
            self._call("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver",
                       "org.freedesktop.ScreenSaver", "SimulateUserActivity")
        elif self.way == "portal":
            self._nudge_gnome()

    def _nudge_gnome(self):
        """Mutter's own remote control moves the pointer; it ends with this connection."""
        from gi.repository import GLib
        name, bus = "org.gnome.Mutter.RemoteDesktop", desktop.session_bus(self.env)
        session = self._call(name, "/org/gnome/Mutter/RemoteDesktop", name, "CreateSession", bus=bus)[0]
        self._call(name, session, name + ".Session", "Start", bus=bus)
        for step in (1.0, -1.0):
            self._call(name, session, name + ".Session", "NotifyPointerMotionRelative",
                       GLib.Variant("(dd)", (step, 0.0)), bus)
        self._call(name, session, name + ".Session", "Stop", bus=bus)

    def _call(self, name, path, interface, method, arguments=None, bus=None):
        from gi.repository import Gio
        bus = bus or desktop.session_bus(self.env)
        return bus.call_sync(name, path, interface, method, arguments, None, Gio.DBusCallFlags.NO_AUTO_START,
                             3000, None).unpack()

    def _turn_on(self):
        self._power(True)

    def _power(self, on):
        if self.way == "grim":
            self._wayland("power", on)
        elif self.way == "spectacle" and shutil.which("kscreen-doctor"):
            subprocess.run(["kscreen-doctor", "--dpms", "on" if on else "off"], env=self.env,
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=5, check=True)
        else:
            raise OSError("no way to do that here")

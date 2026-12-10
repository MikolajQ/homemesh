"""A look at another computer's screen: pictures, not video.

`homemesh screen-serve` runs on the other computer (remote.py) for as long
as someone looks. The viewer asks for one picture at a time and says how
large and how good it may be; the other side takes a screenshot and sends
it as JPEG, or only "same" when nothing changed. A still screen thus costs
a few bytes a second, and the viewer, timing every picture, fits size,
quality and pace to the network (Pace).

Screenshots by desktop, all without asking anything on that screen:
X11 by HomeMesh itself (Xlib); wlroots compositors (labwc, sway, Wayfire,
Hyprland, niri…) with grim; KDE Plasma with spectacle; GNOME through the
ScreenCast portal (screencast.py), which asks once, when HomeMesh is set
up there, and then remembers. While someone looks, a notification on that
screen says who.
"""

import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from . import desktop, remote, share, state
from .i18n import _

MARK = b"HOMEMESH-SCREEN "
MAX_LINE = 64 * 1024
MAX_PICTURE = 32 * 1024 * 1024
# (scale, JPEG quality), best first. Measured on 1920×1080 with grim: 310 KB
# at the top, 30 KB at the bottom; scaling and encoding take 11–40 ms.
LEVELS = ((1.0, 80), (1.0, 65), (0.75, 60), (0.5, 60), (0.5, 45), (0.35, 45))
FASTEST, SLOWEST = 0.5, 5.0  # seconds between pictures


class Unavailable(Exception):
    """No screenshots here: `reason` is "missing" (with `things`), "permission" or "failed"."""

    def __init__(self, reason, things=(), detail=""):
        super().__init__(detail or reason)
        self.reason, self.things, self.detail = reason, list(things), detail


# ------------------------------------------------------------ backends

def backend(env):
    """Which way to take screenshots in this desktop."""
    if env.get("XDG_SESSION_TYPE") == "x11" or not env.get("WAYLAND_DISPLAY"):
        return "x11"
    names = desktop.desktop_names(env)
    if "GNOME" in names:
        return "portal"
    if "KDE" in names:
        return "spectacle"
    return "grim"


# What each way needs, as the root helper calls it.
NEEDS = {"grim": ("grim",), "spectacle": ("spectacle",), "portal": ("gstreamer-pipewire",), "x11": ()}


def missing(env):
    """What screenshots in this desktop lack, as the root helper calls it."""
    way = backend(env)
    if way == "grim":
        return [] if shutil.which("grim") else ["grim"]
    if way == "spectacle":
        return [] if shutil.which("spectacle") else ["spectacle"]
    if way == "portal":
        from . import screencast
        return [] if screencast.available() else ["gstreamer-pipewire"]
    return []


def _pixbuf_module():
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib
    return GdkPixbuf, GLib


def rgb_pixbuf(data, width, height, stride):
    GdkPixbuf, GLib = _pixbuf_module()
    return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(data), GdkPixbuf.Colorspace.RGB, False, 8,
                                          width, height, stride)


def parse_ppm(raw):
    """(pixels, width, height) of a binary PPM, as grim writes it."""
    fields, offset = [], 0
    while len(fields) < 4:
        while raw[offset:offset + 1].isspace():
            offset += 1
        if raw[offset:offset + 1] == b"#":
            offset = raw.index(b"\n", offset) + 1
            continue
        end = offset
        while not raw[end:end + 1].isspace():
            end += 1
        fields.append(raw[offset:end])
        offset = end
    if fields[0] != b"P6" or fields[3] != b"255":
        raise ValueError("not an 8-bit PPM")
    width, height = int(fields[1]), int(fields[2])
    pixels = raw[offset + 1:offset + 1 + width * height * 3]
    if len(pixels) != width * height * 3:
        raise ValueError("short PPM")
    return pixels, width, height


class Grim:
    name = "grim"

    def __init__(self, env):
        self.env = env

    def grab(self):
        """(RGB pixels, width, height, stride)"""
        done = subprocess.run(["grim", "-t", "ppm", "-"], env=self.env, capture_output=True, timeout=10)
        if done.returncode != 0:
            raise Unavailable("failed", detail=done.stderr.decode(errors="replace").strip())
        pixels, width, height = parse_ppm(done.stdout)
        return pixels, width, height, width * 3

    def close(self):
        pass


class Spectacle:
    """KDE lets only its own programs take screenshots; spectacle is one of them."""
    name = "spectacle"

    def __init__(self, env):
        self.env = env
        self.dir = tempfile.mkdtemp(prefix="homemesh-screen-", dir=env.get("XDG_RUNTIME_DIR") or None)

    def grab(self):
        path = os.path.join(self.dir, "screen.png")
        done = subprocess.run(["spectacle", "--background", "--nonotify", "--fullscreen", "--output", path],
                              env=self.env, capture_output=True, timeout=20)
        if done.returncode != 0 or not os.path.exists(path):
            raise Unavailable("failed", detail=done.stderr.decode(errors="replace").strip())
        GdkPixbuf, _GLib = _pixbuf_module()
        picture = GdkPixbuf.Pixbuf.new_from_file(path)
        os.unlink(path)
        if picture.get_has_alpha():
            flat = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, picture.get_width(),
                                        picture.get_height())
            picture.composite_color(flat, 0, 0, picture.get_width(), picture.get_height(), 0, 0, 1, 1,
                                    GdkPixbuf.InterpType.NEAREST, 255, 0, 0, 16, 0, 0)
            picture = flat
        return (picture.read_pixel_bytes().get_data(), picture.get_width(), picture.get_height(),
                picture.get_rowstride())

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


class _XImage(ctypes.Structure):
    _fields_ = [("width", ctypes.c_int), ("height", ctypes.c_int), ("xoffset", ctypes.c_int),
                ("format", ctypes.c_int), ("data", ctypes.c_void_p), ("byte_order", ctypes.c_int),
                ("bitmap_unit", ctypes.c_int), ("bitmap_bit_order", ctypes.c_int),
                ("bitmap_pad", ctypes.c_int), ("depth", ctypes.c_int), ("bytes_per_line", ctypes.c_int),
                ("bits_per_pixel", ctypes.c_int)]


class _XWindowAttributes(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int), ("width", ctypes.c_int),
                ("height", ctypes.c_int), ("rest", ctypes.c_byte * 256)]


class X11:
    """The root window through Xlib: every X11 desktop, nothing to install."""
    name = "x11"
    ALL_PLANES, Z_PIXMAP = 0xFFFFFFFF, 2

    def __init__(self, env):
        try:
            x = self.x = ctypes.CDLL("libX11.so.6")
        except OSError:
            raise Unavailable("failed", detail="libX11")
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XDefaultRootWindow.restype = ctypes.c_ulong
        x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x.XGetWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_ulong,
                                           ctypes.POINTER(_XWindowAttributes)]
        x.XGetImage.restype = ctypes.POINTER(_XImage)
        x.XGetImage.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
                                ctypes.c_uint, ctypes.c_uint, ctypes.c_ulong, ctypes.c_int]
        x.XDestroyImage.argtypes = [ctypes.POINTER(_XImage)]
        x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        if env.get("XAUTHORITY"):
            os.environ["XAUTHORITY"] = env["XAUTHORITY"]
        self.display = x.XOpenDisplay(env.get("DISPLAY", "").encode())
        if not self.display:
            raise Unavailable("failed", detail=f"cannot open display {env.get('DISPLAY')}")
        self.root = x.XDefaultRootWindow(self.display)

    def grab(self):
        x = self.x
        attributes = _XWindowAttributes()
        x.XGetWindowAttributes(self.display, self.root, ctypes.byref(attributes))
        width, height = attributes.width, attributes.height
        image = x.XGetImage(self.display, self.root, 0, 0, width, height, self.ALL_PLANES, self.Z_PIXMAP)
        if not image:
            raise Unavailable("failed", detail="XGetImage")
        try:
            info = image.contents
            if info.bits_per_pixel != 32:
                raise Unavailable("failed", detail=f"{info.bits_per_pixel} bits per pixel")
            raw = ctypes.string_at(info.data, info.bytes_per_line * height)
            little = info.byte_order == 0  # LSBFirst: B, G, R, X in memory
        finally:
            x.XDestroyImage(image)
        return bgrx_to_rgb(raw, width, height, info.bytes_per_line, little), width, height, width * 3

    def close(self):
        if self.display:
            self.x.XCloseDisplay(self.display)
            self.display = None


def bgrx_to_rgb(raw, width, height, stride, little=True):
    """32-bit X pixels to packed RGB, without a loop over the pixels."""
    if stride != width * 4:
        raw = b"".join(raw[row * stride:row * stride + width * 4] for row in range(height))
    out = bytearray(width * height * 3)
    red, green, blue = (2, 1, 0) if little else (1, 2, 3)
    out[0::3] = raw[red::4]
    out[1::3] = raw[green::4]
    out[2::3] = raw[blue::4]
    return bytes(out)


def open_grabber(env):
    way = os.environ.get("HOMEMESH_SCREEN_BACKEND") or backend(env)  # the variable: tests
    things = missing(env) if way == backend(env) else []
    if things:
        raise Unavailable("missing", things)
    if way == "grim":
        return Grim(env)
    if way == "spectacle":
        return Spectacle(env)
    if way == "x11":
        return X11(env)
    from . import screencast
    return screencast.Stream(env)


def encode(pixels, width, height, stride, scale, quality):
    """(JPEG, width, height)"""
    picture = rgb_pixbuf(pixels, width, height, stride)
    if scale < 0.999:
        GdkPixbuf, _GLib = _pixbuf_module()
        picture = picture.scale_simple(max(1, round(width * scale)), max(1, round(height * scale)),
                                       GdkPixbuf.InterpType.BILINEAR)
    ok, data = picture.save_to_bufferv("jpeg", ["quality"], [str(quality)])
    return bytes(data), picture.get_width(), picture.get_height()


# --------------------------------------------------------- the sign

class Sign:
    """A notification on the watched screen, for as long as someone watches."""

    def __init__(self, env, viewer):
        self.bus, self.id = desktop.session_bus(env), 0
        if self.bus is None:
            return
        from gi.repository import Gio, GLib
        title = _("{name} is looking at this screen").format(name=viewer) if viewer \
            else _("Another computer is looking at this screen")
        body = _("Through HomeMesh. It stops when they close the window; you can turn it off in "
                 "HomeMesh under “What other computers see”.")
        hints = {"urgency": GLib.Variant("y", 1), "resident": GLib.Variant("b", True),
                 "desktop-entry": GLib.Variant("s", "io.github.MikolajQ.HomeMesh")}
        try:
            reply = self.bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                                       "org.freedesktop.Notifications", "Notify",
                                       GLib.Variant("(susssasa{sv}i)", ("HomeMesh", 0, "video-display",
                                                                        title, body, [], hints, 0)),
                                       GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 3000, None)
            self.id = reply.unpack()[0]
        except GLib.Error:
            self.id = 0

    def close(self):
        if not self.id:
            return
        from gi.repository import Gio, GLib
        try:
            self.bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                               "org.freedesktop.Notifications", "CloseNotification", GLib.Variant("(u)", (self.id,)),
                               None, Gio.DBusCallFlags.NONE, 3000, None)
        except GLib.Error:
            pass
        self.id = 0


# -------------------------------------------------------------- serving

def _send(stdout, header, payload=b""):
    stdout.write(MARK + json.dumps(header).encode() + b"\n" + payload)
    stdout.flush()


def _request(stdin):
    """The next request, or None when the viewer is gone."""
    line = stdin.readline(MAX_LINE)
    if not line.strip():
        return None
    try:
        request = json.loads(line)
    except ValueError:
        return None
    return request if isinstance(request, dict) else None


def _level(request, width):
    """Scale and quality asked for; "fit": the viewer shows it so many pixels wide at most."""
    scale = request.get("scale", 1.0)
    quality = request.get("quality", 70)
    fit = request.get("fit")
    if not isinstance(scale, (int, float)) or not 0.05 <= scale <= 1.0:
        scale = 1.0
    if isinstance(fit, int) and fit > 0 and width:
        scale = min(scale, max(LEVELS[-1][0], fit / width))
    if not isinstance(quality, int) or not 20 <= quality <= 95:
        quality = 70
    return round(float(scale), 3), quality


def serve(stdin=None, stdout=None, caller=None):
    """The watched side: run by SSH for a paired computer, until it hangs up.
    caller: whose key it is, when the gate knows (share.gate)."""
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    st = state.load()
    hello = _request(stdin) or {}
    if not share.current(st)["screen"]:
        _send(stdout, {"error": "off"})
        return share.REFUSED
    if not share.allows(st, caller, "screen"):
        _send(stdout, {"error": "refused"})
        return share.REFUSED
    env = desktop.find()
    if env is None:
        _send(stdout, {"error": "no-desktop"})
        return 1
    # The name this computer gives the viewer; whose key it is, where the gate knows.
    from .message import sender_name
    viewer = sender_name(st, hello.get("from"), caller)
    try:
        grabber = open_grabber(env)
    except Unavailable as error:
        _send(stdout, {"error": error.reason, "missing": error.things, "detail": error.detail})
        return 1
    sign = Sign(env, viewer)
    last = None
    try:
        _send(stdout, {"ok": True, "backend": grabber.name})
        while (request := _request(stdin)) is not None:
            started = time.monotonic()
            try:
                pixels, width, height, stride = grabber.grab()
            except Unavailable as error:
                _send(stdout, {"error": error.reason, "detail": error.detail})
                return 1
            scale, quality = _level(request, width)
            digest = hashlib.blake2b(pixels, digest_size=16).digest()
            key = (digest, scale, quality)
            if key == last and not request.get("again"):
                _send(stdout, {"same": True, "took": _ms(started)})
                continue
            last = key
            jpeg, shown_width, shown_height = encode(pixels, width, height, stride, scale, quality)
            _send(stdout, {"size": len(jpeg), "width": shown_width, "height": shown_height,
                           "screen": [width, height], "took": _ms(started)}, jpeg)
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        sign.close()
        grabber.close()
    return 0


def _ms(since):
    return int((time.monotonic() - since) * 1000)


# --------------------------------------------------------------- viewing

class Pace:
    """How large, how good and how often, from how long the pictures take.

    The network may be busy with pictures for a third of the time at most.
    Too slow: first worse pictures, then fewer of them. Fast for a while:
    more often first, then better. (The window's width caps the scale on
    the other side: a picture wider than the window is never sent.)
    """

    SHARE = 0.35

    def __init__(self):
        self.level, self.interval, self.fast = 0, 1.0, 0

    def next(self):
        return LEVELS[self.level]

    def learn(self, seconds_on_the_wire):
        budget = self.SHARE * self.interval
        if seconds_on_the_wire > budget:
            self.fast = 0
            if self.level < len(LEVELS) - 1:
                self.level += 1
            else:
                self.interval = min(SLOWEST, self.interval * 1.5)
        elif seconds_on_the_wire < budget / 4:
            self.fast += 1
            if self.fast >= 3:
                self.fast = 0
                if self.interval > FASTEST:
                    self.interval = max(FASTEST, self.interval / 1.5)
                elif self.level > 0:
                    self.level -= 1
        else:
            self.fast = 0


class ViewError(Exception):
    pass


class Viewer:
    """The watching side, in a thread: shows pictures through `on_picture`.

    on_picture(jpeg, info) and on_end(error or None) are called in the
    viewer's thread; a window passes them on to its main loop. `room()`
    says how many pixels wide the picture may be shown.
    """

    def __init__(self, alias, peer, sender, on_picture, on_end, room=lambda: None):
        self.alias, self.peer, self.sender = alias, peer, sender
        self.on_picture, self.on_end, self.room = on_picture, on_end, room
        self.process = None
        self.stopped = False
        self.pace = Pace()

    def stop(self):
        self.stopped = True
        process = self.process
        if process and process.poll() is None:
            try:
                process.stdin.close()
            except OSError:
                pass
            try:
                process.wait(3)
            except subprocess.TimeoutExpired:
                process.terminate()

    def run(self):
        error = None
        try:
            self._run()
        except ViewError as problem:
            error = str(problem)
        except (OSError, ValueError) as problem:
            error = None if self.stopped else str(problem)
        finally:
            self._close()
        self.on_end(None if self.stopped else error)

    def _close(self):
        process = self.process
        if process is None:
            return
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        for stream in (process.stdin, process.stdout, process.stderr):
            try:
                stream.close()
            except (OSError, ValueError, AttributeError):
                pass

    def _run(self):
        self.process = subprocess.Popen(remote.command(self.alias, "screen-serve"), stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self._ask({"from": self.sender} if self.sender else {})
        hello = self._header(first=True)
        if hello.get("error"):
            raise ViewError(self._refusal(hello))
        while not self.stopped:
            started = time.monotonic()
            scale, quality = self.pace.next()
            request = {"scale": scale, "quality": quality}
            room = self.room()
            if room:
                request["fit"] = int(room)
            self._ask(request)
            header = self._header()
            if header.get("error"):
                raise ViewError(self._refusal(header))
            took = header.get("took", 0) / 1000
            if not header.get("same"):
                size = header.get("size")
                if not isinstance(size, int) or not 0 < size <= MAX_PICTURE:
                    raise ViewError(_("The picture from {name} is damaged.").format(name=state.shown(self.peer)))
                jpeg = self._read(size)
                screen = header.get("screen") or [header.get("width"), header.get("height")]
                wire = max(0.0, time.monotonic() - started - took)
                self.pace.learn(wire)
                self.on_picture(jpeg, {"width": header.get("width"), "height": header.get("height"),
                                       "screen": screen, "size": size, "interval": self.pace.interval,
                                       "quality": quality})
            wait = self.pace.interval - (time.monotonic() - started)
            if wait > 0 and not self.stopped:
                time.sleep(wait)

    def _ask(self, request):
        try:
            self.process.stdin.write(json.dumps(request).encode() + b"\n")
            self.process.stdin.flush()
        except (BrokenPipeError, ValueError):
            raise ViewError(self._ended())

    def _header(self, first=False):
        while True:
            line = self.process.stdout.readline(MAX_LINE)
            if not line:
                raise ViewError(self._ended())
            if line.startswith(MARK):
                try:
                    header = json.loads(line[len(MARK):])
                except ValueError:
                    raise ViewError(_("The answer from {name} is damaged.").format(name=state.shown(self.peer)))
                if isinstance(header, dict):
                    return header
            if not first:
                raise ViewError(_("The answer from {name} is damaged.").format(name=state.shown(self.peer)))
            # before the first answer: whatever a login script printed

    def _read(self, size):
        data = self.process.stdout.read(size)
        if len(data) != size:
            raise ViewError(self._ended())
        return data

    def _ended(self):
        if self.stopped:
            return None
        process = self.process
        try:
            code = process.wait(5)
        except subprocess.TimeoutExpired:
            process.terminate()
            code = process.wait()
        stderr = process.stderr.read().decode(errors="replace") if process.stderr else ""
        return remote.explain(self.peer, code, stderr)

    def _refusal(self, answer):
        name = state.shown(self.peer)
        reason = answer.get("error")
        if reason == "off":
            return _("{name} does not let other computers see its screen. This can be changed there, "
                     "in HomeMesh under “What other computers see”.").format(name=name)
        if reason == "refused":
            return refused_text(self.peer)
        if reason == "no-desktop":
            return _("Nobody is logged in to a desktop on {name}.").format(name=name)
        if reason == "missing":
            return _("{name} lacks {packages} for screenshots. Open HomeMesh there and click “Install "
                     "missing packages”.").format(name=name, packages=", ".join(answer.get("missing") or []))
        if reason == "permission":
            return _("{name} has to allow it once: open HomeMesh there and click “Allow…”.").format(name=name)
        detail = answer.get("detail") or ""
        return _("{name} could not take a screenshot: {error}").format(name=name, error=detail or reason)


def refused_text(peer):
    return _("{name} does not show its screen to this computer.").format(name=state.shown(peer))


def snapshot(alias, peer, sender, timeout=60):
    """One picture, for `homemesh screen`: (jpeg, None) or (None, error)."""
    result = {}

    def picture(jpeg, _info):
        result["jpeg"] = jpeg
        viewer.stop()

    def end(error):
        result.setdefault("error", error)

    viewer = Viewer(alias, peer, sender, picture, end)
    deadline = time.monotonic() + timeout
    thread = threading.Thread(target=viewer.run, daemon=True)
    thread.start()
    while thread.is_alive() and time.monotonic() < deadline:
        thread.join(0.2)
    if thread.is_alive():
        viewer.stop()
        return None, _("{name} did not answer.").format(name=state.shown(peer))
    return result.get("jpeg"), None if result.get("jpeg") else result.get("error")

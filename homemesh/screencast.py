"""GNOME's screen: the ScreenCast portal and PipeWire.

GNOME lets no other program take screenshots quietly. Its Screenshot portal
flashes the screen white and saves a file every time, so it cannot serve a
picture every second. ScreenCast streams the screen through PipeWire
instead, after asking the person once: with persist_mode 2 the portal hands
out a restore token, and a session started with that token later needs
nobody at the screen. HomeMesh asks when it is set up on that computer
(grant(), from the window), keeps the token in screencast.json and stores
the new one after every use, as each token works once. GNOME shows its own
screen-sharing sign in the top bar while it runs.

Pictures come from GStreamer's pipewiresrc into an appsink that keeps only
the newest one; GNOME sends a new one only when the screen changes.
"""

import fcntl
import json
import os
import secrets
import time

from . import paths
from .screen import Unavailable
from .util import read_text, write_text

PORTAL = "org.freedesktop.portal.Desktop"
OBJECT = "/org/freedesktop/portal/desktop"
SCREENCAST = "org.freedesktop.portal.ScreenCast"
MONITOR, CURSOR_HIDDEN, CURSOR_EMBEDDED, PERSISTENT = 1, 1, 2, 2
ASK_WAIT = 120  # seconds for the person to answer the portal's question (grant)
QUIET_WAIT = 20  # seconds for a session with a token, which asks nobody
FIRST_PICTURE = 5
EMPTY_WAIT = 2


def token_file():
    return paths.config_dir() / "screencast.json"


def saved_token():
    try:
        token = json.loads(read_text(token_file()) or "{}").get("token")
    except (ValueError, AttributeError):
        return None
    return token if isinstance(token, str) and token else None


def _save_token(token):
    if token:
        write_text(token_file(), json.dumps({"token": token, "saved": int(time.time())}) + "\n", 0o600)


def available():
    """GStreamer with PipeWire's source, for the frames."""
    try:
        Gst = _gst()
    except (ImportError, ValueError):
        return False
    return all(Gst.ElementFactory.find(name) for name in ("pipewiresrc", "videoconvert", "appsink"))


def _gst():
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst
    if not Gst.is_initialized():
        Gst.init(None)
    return Gst


class Portal:
    """One ScreenCast session, on its own connection and main context."""

    def __init__(self, env):
        from gi.repository import Gio, GLib
        self.Gio, self.GLib = Gio, GLib
        self.context = GLib.MainContext.new()
        self.context.push_thread_default()
        from . import desktop
        self.bus = desktop.session_bus(env)
        if self.bus is None:
            self.context.pop_thread_default()
            raise Unavailable("failed", detail="no session bus")
        self.sender = self.bus.get_unique_name()[1:].replace(".", "_")
        self.session = None

    def property(self, name):
        try:
            reply = self.bus.call_sync(PORTAL, OBJECT, "org.freedesktop.DBus.Properties", "Get",
                                       self.GLib.Variant("(ss)", (SCREENCAST, name)), None,
                                       self.Gio.DBusCallFlags.NONE, 5000, None)
            return reply.unpack()[0]
        except self.GLib.Error:
            return None

    def _request(self, method, arguments, options, wait):
        """Call a portal method and wait for its Response: (code, results)."""
        GLib = self.GLib
        token = "homemesh" + secrets.token_hex(6)
        path = f"{OBJECT}/request/{self.sender}/{token}"
        answer = {}

        def response(_bus, _sender, _path, _interface, _signal, parameters):
            answer["code"], answer["results"] = parameters.unpack()
        subscription = self.bus.signal_subscribe(PORTAL, "org.freedesktop.portal.Request", "Response", path,
                                                 None, self.Gio.DBusSignalFlags.NONE, response)
        try:
            options = dict(options, handle_token=GLib.Variant("s", token))
            signature = "(" + "".join(kind for kind, _value in arguments) + "a{sv})"
            values = tuple(value for _kind, value in arguments) + (options,)
            self.bus.call_sync(PORTAL, OBJECT, SCREENCAST, method, GLib.Variant(signature, values),
                               None, self.Gio.DBusCallFlags.NONE, 10000, None)
            deadline = time.monotonic() + wait
            while "code" not in answer and time.monotonic() < deadline:
                if not self.context.iteration(False):
                    time.sleep(0.02)
        except GLib.Error as error:
            raise Unavailable("failed", detail=error.message)
        finally:
            self.bus.signal_unsubscribe(subscription)
        if "code" not in answer:
            return None, {}
        return answer["code"], answer["results"]

    def start(self, token, wait):
        """(PipeWire node, new token); Unavailable when the person said no or was not asked."""
        GLib = self.GLib
        if (self.property("version") or 0) < 4:
            raise Unavailable("failed", detail="the ScreenCast portal is too old to remember")
        code, results = self._request("CreateSession", [], {
            "session_handle_token": GLib.Variant("s", "homemesh" + secrets.token_hex(6))}, 10)
        if code != 0:
            raise Unavailable("failed", detail="CreateSession")
        self.session = results["session_handle"]
        cursors = self.property("AvailableCursorModes") or CURSOR_HIDDEN
        options = {"types": GLib.Variant("u", MONITOR), "multiple": GLib.Variant("b", False),
                   "cursor_mode": GLib.Variant("u", CURSOR_EMBEDDED if cursors & CURSOR_EMBEDDED
                                               else CURSOR_HIDDEN),
                   "persist_mode": GLib.Variant("u", PERSISTENT)}
        if token:
            options["restore_token"] = GLib.Variant("s", token)
        code, _results = self._request("SelectSources", [("o", self.session)], options, 10)
        if code != 0:
            raise Unavailable("failed", detail="SelectSources")
        code, results = self._request("Start", [("o", self.session), ("s", "")], {}, wait)
        if code is None:
            raise Unavailable("permission")  # a question on the screen that nobody answers
        if code != 0:
            raise Unavailable("permission", detail="refused")
        streams = results.get("streams") or []
        if not streams:
            raise Unavailable("failed", detail="no stream")
        return streams[0][0], results.get("restore_token")

    def pipewire(self):
        GLib = self.GLib
        try:
            reply, fds = self.bus.call_with_unix_fd_list_sync(
                PORTAL, OBJECT, SCREENCAST, "OpenPipeWireRemote",
                GLib.Variant("(oa{sv})", (self.session, {})), GLib.VariantType("(h)"),
                self.Gio.DBusCallFlags.NONE, 10000, None, None)
        except GLib.Error as error:
            raise Unavailable("failed", detail=error.message)
        return fds.get(reply.unpack()[0])

    def close(self):
        if self.session:
            try:
                self.bus.call_sync(PORTAL, self.session, "org.freedesktop.portal.Session", "Close", None, None,
                                   self.Gio.DBusCallFlags.NONE, 3000, None)
            except self.GLib.Error:
                pass
            self.session = None
        if self.context:
            self.context.pop_thread_default()
            self.context = None


class _Lock:
    """One session at a time takes a token and stores the next one."""

    def __enter__(self):
        paths.config_dir().mkdir(parents=True, exist_ok=True)
        self.file = open(paths.config_dir() / "screencast.lock", "a+")
        fcntl.flock(self.file, fcntl.LOCK_EX)
        return self

    def __exit__(self, *_exc):
        self.file.close()


def grant(env=None):
    """Ask the person, once, to let HomeMesh see this screen.

    Returns None when it is remembered, otherwise why not: "cancelled",
    "forgotten" (the portal did not offer to remember) or a message.
    Blocks while the portal's window waits; call it in a thread.
    """
    env = env or dict(os.environ)
    with _Lock():
        try:
            portal = Portal(env)
        except Unavailable as error:
            return error.detail or error.reason
        try:
            _node, token = portal.start(None, ASK_WAIT)
        except Unavailable as error:
            return "cancelled" if error.reason == "permission" else error.detail or error.reason
        finally:
            portal.close()
        if not token:
            return "forgotten"
        _save_token(token)
        return None


class Stream:
    """Screenshots for screen-serve: the newest frame of a ScreenCast stream."""
    name = "portal"

    def __init__(self, env):
        token = saved_token()
        if not token:
            raise Unavailable("permission")
        Gst = self.Gst = _gst()
        with _Lock():
            self.portal = Portal(env)
            try:
                node, token = self.portal.start(saved_token() or token, QUIET_WAIT)
            except Unavailable:
                self.portal.close()
                raise
            _save_token(token)
        fd = self.portal.pipewire()
        self.pipeline = Gst.parse_launch(
            "pipewiresrc name=source always-copy=true ! videoconvert ! video/x-raw,format=RGB ! "
            "appsink name=sink max-buffers=1 drop=true sync=false")
        source = self.pipeline.get_by_name("source")
        source.set_property("fd", fd)
        source.set_property("path", str(node))
        self.sink = self.pipeline.get_by_name("sink")
        self.pipeline.set_state(Gst.State.PLAYING)
        self.last = None

    def grab(self):
        if self.last is None:
            self.last = self._first()
            return self.last
        sample = self.sink.emit("try-pull-sample", 0)
        if sample is not None:
            self.last = self._frame(sample)
        return self.last  # without a new sample nothing changed since

    def _first(self):
        """The first frame that is not empty: PipeWire's first buffer after the start
        often is (all black). A screen that really is black shows after EMPTY_WAIT."""
        Gst = self.Gst
        started, frame = time.monotonic(), None
        while time.monotonic() - started < FIRST_PICTURE:
            sample = self.sink.emit("try-pull-sample", 200 * Gst.MSECOND)
            if sample is not None:
                frame = self._frame(sample)
                if frame[0].count(0) != len(frame[0]):
                    return frame
            if frame is not None and time.monotonic() - started > EMPTY_WAIT:
                return frame
        if frame is None:
            raise Unavailable("failed", detail="no picture from PipeWire")
        return frame

    def _frame(self, sample):
        structure = sample.get_caps().get_structure(0)
        width, height = structure.get_value("width"), structure.get_value("height")
        stride = (width * 3 + 3) & ~3
        buffer = sample.get_buffer()
        ok, mapped = buffer.map(self.Gst.MapFlags.READ)
        if not ok:
            raise Unavailable("failed", detail="buffer")
        try:
            pixels = bytes(mapped.data)
        finally:
            buffer.unmap(mapped)
        if len(pixels) < stride * height:
            raise Unavailable("failed", detail="short frame")
        return pixels, width, height, stride

    def close(self):
        if getattr(self, "pipeline", None) is not None:
            self.pipeline.set_state(self.Gst.State.NULL)
            self.pipeline = None
        self.portal.close()

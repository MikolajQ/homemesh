"""The desktop of this user, for what arrives from another computer.

A message or a look at the screen comes in over SSH, in a process that
knows nothing of the desktop: no WAYLAND_DISPLAY, no DISPLAY, often no
D-Bus address. Without systemd there is no `systemctl --user
show-environment` either, so the environment comes from the desktop's own
processes: /proc/PID/environ of this user's processes, the newest one whose
display answers. The watcher, when it runs, comes first: it is part of the
session by design.
"""

import os
import socket
from pathlib import Path

from . import paths

# What a program needs to show a window, reach the session bus and speak the
# person's language; the rest of the environment stays the SSH session's own.
KEEP = ("WAYLAND_DISPLAY", "DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
        "XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP", "XDG_SESSION_TYPE", "DESKTOP_SESSION",
        "XDG_DATA_DIRS", "XDG_CONFIG_DIRS", "LANG", "LANGUAGE", "LC_ALL", "LC_MESSAGES", "LC_CTYPE",
        "GTK_THEME", "GDK_SCALE", "GDK_DPI_SCALE", "GDK_BACKEND", "GSK_RENDERER", "QT_QPA_PLATFORMTHEME",
        "QT_QPA_PLATFORM", "XCURSOR_THEME",
        "XCURSOR_SIZE", "PATH")


def _environ(raw):
    env = {}
    for item in raw.split(b"\0"):
        name, sep, value = item.partition(b"=")
        if sep:
            env[name.decode(errors="replace")] = value.decode(errors="replace")
    return env


def _started(proc, pid):
    """When a process started, in clock ticks since boot."""
    with open(f"{proc}/{pid}/stat") as f:
        return int(f.read().rsplit(")", 1)[1].split()[19])


def _connects(path):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(1)
        try:
            sock.connect(path)
            return True
        except OSError:
            return False


def wayland_socket(env):
    name = env.get("WAYLAND_DISPLAY")
    if not name:
        return None
    return name if name.startswith("/") else os.path.join(env.get("XDG_RUNTIME_DIR", ""), name)


def kind(env):
    """"wayland" or "x11" when that display answers, else None.

    A DISPLAY with a host part (localhost:10.0) is SSH's X forwarding, not a
    desktop of this computer.
    """
    path = wayland_socket(env)
    if path and _connects(path):
        return "wayland"
    display = env.get("DISPLAY", "")
    if display.startswith(":"):
        number = display[1:].split(".")[0]
        if number.isdigit() and _connects(f"/tmp/.X11-unix/X{number}"):
            return "x11"
    return None


def _watcher_pid():
    try:
        return int(paths.watch_lock().read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return None


def find(proc="/proc"):
    """The environment of this user's desktop, or None when nobody is logged in to one.

    HOMEMESH_DESKTOP_RUNTIME (tests) limits the search to the desktop with that
    XDG_RUNTIME_DIR, so that a test desktop does not find the real one.
    """
    uid, only = os.getuid(), os.environ.get("HOMEMESH_DESKTOP_RUNTIME")
    watcher, found = _watcher_pid(), []
    try:
        entries = os.listdir(proc)
    except OSError:
        return None
    for entry in entries:
        if not entry.isdigit() or int(entry) == os.getpid():
            continue
        try:
            if os.stat(f"{proc}/{entry}").st_uid != uid:
                continue
            with open(f"{proc}/{entry}/environ", "rb") as f:
                env = _environ(f.read())
            if not (env.get("WAYLAND_DISPLAY") or env.get("DISPLAY")):
                continue
            if only and env.get("XDG_RUNTIME_DIR") != only:
                continue
            found.append((int(entry) == watcher, _started(proc, entry), env))
        except (OSError, ValueError, IndexError):
            continue  # gone meanwhile, or not ours to read
    tried = set()
    for _watcher, _start, env in sorted(found, key=lambda item: item[:2], reverse=True):
        key = (env.get("WAYLAND_DISPLAY"), env.get("DISPLAY"), env.get("XDG_RUNTIME_DIR"))
        if key in tried:
            continue
        tried.add(key)
        how = kind(env)
        if how:
            return session_env(env, how)
    return None


def session_env(env, how):
    out = {key: env[key] for key in KEEP if env.get(key)}
    out["XDG_SESSION_TYPE"] = how
    if how == "x11":
        out.pop("WAYLAND_DISPLAY", None)
    out["HOME"] = str(Path.home())
    for key in ("HOMEMESH_HOME", "HOMEMESH_NAME"):  # tests run several "computers" side by side
        if os.environ.get(key):
            out[key] = os.environ[key]
    out.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    return out


def desktop_names(env):
    """XDG_CURRENT_DESKTOP as a set of upper-case names: {"KDE"}, {"GNOME"}, {"LXQT", "LABWC", "WLROOTS"}."""
    return {name.upper() for name in env.get("XDG_CURRENT_DESKTOP", "").split(":") if name}


def session_bus(env):
    """A connection to the desktop's session bus, or None."""
    address = env.get("DBUS_SESSION_BUS_ADDRESS")
    if not address and env.get("XDG_RUNTIME_DIR"):
        path = os.path.join(env["XDG_RUNTIME_DIR"], "bus")
        if os.path.exists(path):
            address = f"unix:path={path}"
    if not address:
        return None
    try:
        from gi.repository import Gio
        flags = (Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
                 | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION)
        return Gio.DBusConnection.new_for_address_sync(address, flags, None, None)
    except Exception:  # GLib.Error, or no python-gobject
        return None


def notify(title, text, icon="network-workgroup", env=None):
    """A notification on this desktop. False when nobody shows it."""
    bus = session_bus(os.environ if env is None else env)
    if bus is None:
        return False
    from gi.repository import Gio, GLib
    hints = {"desktop-entry": GLib.Variant("s", "io.github.MikolajQ.HomeMesh")}
    try:
        bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                      "org.freedesktop.Notifications", "Notify",
                      GLib.Variant("(susssasa{sv}i)", ("HomeMesh", 0, icon, title, text, [], hints, -1)),
                      GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 3000, None)
    except GLib.Error:
        return False
    return True


# Who answers whether the screen is locked: KDE, Xfce and others under the
# freedesktop name, GNOME under its own.
SCREENSAVERS = (("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver"),
                ("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver"))


def locked(bus):
    """True or False when the desktop says; None when nobody answers (labwc with swaylock, say)."""
    if bus is None:
        return None
    from gi.repository import Gio, GLib
    for name, path in SCREENSAVERS:
        try:
            reply = bus.call_sync(name, path, name, "GetActive", None, GLib.VariantType("(b)"),
                                  Gio.DBusCallFlags.NO_AUTO_START, 1000, None)
            return bool(reply.unpack()[0])
        except GLib.Error:
            continue
    return None

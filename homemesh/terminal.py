"""A terminal window logged in to a paired computer.

Every desktop has its own terminal and every terminal its own way of being
told what to run, so: the freedesktop launcher (xdg-terminal-exec) when it
is there, since it follows the user's choice; then the terminal KDE is set
to, $TERMINAL, the desktop's own one, and a list of the common ones.

The command is ssh with HomeMesh's own configuration, which already knows
the address (at home or through the VPN), the key and the host key. When
ssh cannot connect, or the other computer turns the command down, the
window waits for Enter instead of vanishing with the message.

So that it does not pass for a window on this computer, the window takes
the other computer's color: its background is tinted with that computer's
own hue, which comes from its id and so is the same on every computer of
the group (but for a terminal whose own background is near that hue: it
gets the hue across the circle), and its title names it. This goes
through escape sequences from xterm (OSC 11 for the background), which
terminals built on VTE, Konsole, QTerminal, foot, kitty, Alacritty,
WezTerm and Ghostty understand as well: no terminal profiles to make, and
it works on any desktop, X11 or Wayland. The terminal is asked for its own background first, so a light
one stays light and a dark one dark and the text keeps its color.
"""

import colorsys
import hashlib
import json
import os
import re
import select
import shlex
import shutil
import termios
import time
from pathlib import Path

from . import paths, share, state
from .i18n import _

# How each terminal takes a command:
#   "args"     the program and its arguments follow the terminal's options
#   "string"   one string, which the terminal splits itself
# and the options in front of it.
STYLES = {
    "xdg-terminal-exec": ("args", []),
    "ptyxis": ("args", ["--new-window", "--"]),
    "kgx": ("args", ["--"]),
    "gnome-terminal": ("args", ["--"]),
    "konsole": ("args", ["-e"]),
    "xfce4-terminal": ("args", ["-x"]),
    "mate-terminal": ("args", ["-x"]),
    "terminator": ("args", ["-x"]),
    "qterminal": ("string", ["-e"]),
    "lxterminal": ("string", ["-e"]),
    "tilix": ("string", ["-e"]),
    "deepin-terminal": ("args", ["-e"]),
    "wezterm": ("args", ["start", "--"]),
    "kitty": ("args", []),
    "foot": ("args", []),
    "ghostty": ("args", ["-e"]),
    "alacritty": ("args", ["-e"]),
    "x-terminal-emulator": ("args", ["-e"]),
    "xterm": ("args", ["-e"]),
}

BY_DESKTOP = {
    "GNOME": ("ptyxis", "kgx", "gnome-terminal"),
    "KDE": ("konsole",),
    "XFCE": ("xfce4-terminal",),
    "MATE": ("mate-terminal",),
    "X-CINNAMON": ("gnome-terminal", "x-terminal-emulator"),
    "LXQT": ("qterminal",),
    "LXDE": ("lxterminal",),
    "BUDGIE": ("tilix", "gnome-terminal"),
    "DEEPIN": ("deepin-terminal",),
}

ANY = ("x-terminal-emulator", "ptyxis", "kgx", "gnome-terminal", "konsole", "xfce4-terminal",
       "mate-terminal", "qterminal", "lxterminal", "tilix", "terminator", "wezterm", "kitty",
       "ghostty", "alacritty", "foot", "xterm")


def kde_terminal():
    """The terminal chosen in Plasma's settings ([General] TerminalApplication)."""
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    try:
        lines = (base / "kdeglobals").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    group = None
    for line in lines:
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            group = line[1:-1]
        elif group == "General" and line.split("=", 1)[0].strip() == "TerminalApplication":
            return line.split("=", 1)[1].strip() or None
    return None


def candidates():
    """Terminal command lines to try, the user's own choice first."""
    out = [["xdg-terminal-exec"]]
    desktops = [d.upper() for d in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":") if d]
    if "KDE" in desktops:
        chosen = kde_terminal()
        if chosen:
            out.append(shlex.split(chosen))
    if os.environ.get("TERMINAL"):
        out.append(shlex.split(os.environ["TERMINAL"]))
    for desktop in desktops:
        out += [[name] for name in BY_DESKTOP.get(desktop, ())]
    out += [[name] for name in ANY]
    return out


def find():
    """The first terminal that is installed, as a command line, or None."""
    for command in candidates():
        if command and shutil.which(command[0]):
            return command
    return None


def wrap(terminal, command):
    """The terminal command line running `command`."""
    style, options = STYLES.get(os.path.basename(terminal[0]), ("args", ["-e"]))
    extra = [o for o in options if o not in terminal[1:]]
    if style == "string":
        return terminal + extra + [shlex.join(command)]
    return terminal + extra + command


def offered(peer):
    """Show the Terminal button for this peer? Not where it was turned off.
    Its card says so from 0.8 on; older versions have no such setting and
    allow commands with the whole home folder shared. From 0.13 on it also
    says whether it lets this very computer run commands (state.lets_us)."""
    return peer.get("shell") is not False and state.lets_us(peer, "shell")


def ssh_command(alias, restore=""):
    """ssh to a peer; on failure, wait for Enter so the message can be read.

    Failure: ssh's own (255), HomeMesh refusing the command (126), or any
    error within the first seconds, which is how a version before 0.8 says
    no. A long session that ends with an error closes as usual. `restore`
    is written when ssh ends: the escape sequences that give the window its
    colors back.
    """
    script = ('start=$(date +%s); ssh -F "$1" "$2"; status=$?; printf "%s" "$4"; '
              f'if [ $status -eq 255 ] || [ $status -eq {share.REFUSED} ] || '
              '{ [ $status -ne 0 ] && [ $(($(date +%s) - start)) -lt 5 ]; }; then '
              'printf "\\n%s " "$3"; read -r _; fi; exit $status')
    return ["sh", "-c", script, "homemesh", str(paths.ssh_config()), alias,
            _("Press Enter to close this window."), restore]


def command_line(alias, pid):
    """The whole command line for a terminal logged in to `alias`, the peer
    `pid`, or None when no terminal is installed. In the window it is
    `homemesh terminal-window`: the colors, then ssh_command."""
    terminal = find()
    if terminal is None:
        return None
    return wrap(terminal, [*paths.program(), "terminal-window", alias, pid])


# Answers of the terminal: its background color (OSC 11), and the primary
# device attributes (DA1) asked right behind it.
BACKGROUND_REPLY = re.compile(rb"\033\]11;rgba?:([0-9a-fA-F]{1,4})/([0-9a-fA-F]{1,4})/([0-9a-fA-F]{1,4})")
ATTRIBUTES_REPLY = re.compile(rb"\033\[\?[0-9;]*c")


def hue(pid):
    """The hue of a peer's windows, in degrees: one of twelve, from its id."""
    return hashlib.sha256(pid.encode()).digest()[0] % 12 * 30


def parse_background(data):
    """The color in the terminal's answer to OSC 11, (r, g, b) from 0 to 1,
    or None. Each part has one to four hex digits: rgb:1e1e/1e1e/2e2e."""
    found = BACKGROUND_REPLY.search(data)
    if not found:
        return None
    return tuple(int(part, 16) / (16 ** len(part) - 1) for part in found.groups())


def hex_color(rgb):
    return "#" + "".join(f"{round(min(max(part, 0.0), 1.0) * 255):02x}" for part in rgb)


def tint(degrees, background):
    """The window's colors, (background, foreground or None), as #rrggbb.
    `background` is the terminal's own, or None when it did not say. A light
    window gets a light tint and a dark one a dark tint, so the text, which
    stays as it was, can be read; not knowing, both are set. The hue keeps
    away from the background's own, if it has one."""
    h = degrees / 360
    if background is not None and max(background) - min(background) > 0.04:
        # A colored background of its own (#1a0513, say): near that hue the
        # window would look as usual, so the hue across the circle instead.
        own = colorsys.rgb_to_hls(*background)[0]
        if abs((own - h + 0.5) % 1 - 0.5) < 1 / 6:
            h = (h + 0.5) % 1
    if background is not None and 0.2126 * background[0] + 0.7152 * background[1] + 0.0722 * background[2] > 0.5:
        return hex_color(colorsys.hls_to_rgb(h, 0.90, 0.80)), None
    return hex_color(colorsys.hls_to_rgb(h, 0.15, 0.50)), (None if background is not None else "#e8e8e8")


def osc(number, text=None):
    """An xterm operating system command, ended with ST (with BEL, a
    terminal that does not know OSC at all would beep)."""
    return f"\033]{number}\033\\" if text is None else f"\033]{number};{text}\033\\"


def ask_background(fd, timeout=2.0):
    """Ask the terminal on `fd` for its background color: OSC 11 with "?",
    and DA1 behind it. Every terminal answers DA1, and answers in order, so
    that answer ends the wait whether the color came or not; no answer of
    either is left behind to be typed into the shell on the other computer.
    The color as (r, g, b) from 0 to 1, or None."""
    try:
        saved = termios.tcgetattr(fd)
    except termios.error:
        return None
    quiet = list(saved)
    quiet[3] &= ~(termios.ECHO | termios.ICANON)
    quiet[6] = list(saved[6])
    quiet[6][termios.VMIN], quiet[6][termios.VTIME] = 1, 0
    data = b""
    try:
        termios.tcsetattr(fd, termios.TCSANOW, quiet)
        os.write(fd, (osc(11, "?") + "\033[c").encode())
        deadline = time.monotonic() + timeout
        while not ATTRIBUTES_REPLY.search(data):
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([fd], [], [], left)[0]:
                break
            chunk = os.read(fd, 256)
            if not chunk:
                break
            data += chunk
    except OSError:
        pass
    finally:
        try:
            termios.tcsetattr(fd, termios.TCSANOW, saved)
        except termios.error:
            pass
    return parse_background(data)


def shown_name(pid):
    """The name of the peer as this computer shows it, or None. Read from
    the state file without state.load, which would set a damaged one aside."""
    try:
        return state.shown(json.loads(paths.state_file().read_text(encoding="utf-8"))["peers"][pid])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def colors(degrees, name, background):
    """What to write before ssh and after it: (start, restore)."""
    back, fore = tint(degrees, background)
    title = "".join(c for c in f"HomeMesh: {name}" if c.isprintable())
    start = osc(2, title) + osc(11, back) + (osc(10, fore) if fore else "")
    # Back to the colors of the terminal's settings (110, 111); where those
    # are unknown, at least to the background it had.
    restore = (osc(11, hex_color(background)) if background is not None else "") + osc(111)
    return start, restore + (osc(110) if fore else "")


def window(alias, pid):
    """What runs in the terminal window (homemesh terminal-window ALIAS ID):
    the colors of that computer, then ssh_command in place of this process."""
    restore = ""
    try:
        fd = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
    except OSError:
        fd = None
    if fd is not None:
        try:
            start, restore = colors(hue(pid), shown_name(pid) or alias.removesuffix(".local"),
                                    ask_background(fd))
            os.write(fd, start.encode())
        except OSError:
            pass
        finally:
            os.close(fd)
    command = ssh_command(alias, restore)
    os.execvp(command[0], command)

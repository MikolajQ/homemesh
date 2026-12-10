"""What the paired computers may see on this one.

"home"     The whole home folder, with the same rights as your own account.
           "shell" (on by default) lets the paired computers run commands
           too, a terminal included. Off, their keys go through the gate,
           which serves SFTP and group syncing only; that stops casual use,
           not a determined one: whoever can write to ~ can still plant a
           command in ~/.bashrc or autostart.
"screen"   (on by default, in both modes) lets the paired computers look at
           this screen (screen.py); a notification says who is looking.
"folders"  Only chosen folders, each read-write or read-only. The keys of
           paired computers then go through `homemesh gate`, which serves
           SFTP from a bubblewrap sandbox holding just those folders, placed
           inside an otherwise empty home folder, and refuses everything else
           except syncing the group. Nothing outside the sandbox exists for
           the other computer: not the rest of ~, not ~/.ssh, not /etc.

Each paired computer can be allowed less than that (state.may): no files,
no commands, not the screen, no messages from it. Its key then goes through
the gate with its id, `homemesh gate ID`, which knows whose request it
serves. Commands go with files: a computer that runs commands here reaches
every file, and could get round the rest, so for it the others are a
matter of manners, not a wall.
"""

import grp
import os
import pwd
import re
import shutil
import signal
import sys
from pathlib import Path

from . import paths, state
from .i18n import _

SFTP_SERVERS = ("/usr/lib/ssh/sftp-server", "/usr/lib/openssh/sftp-server",
                "/usr/libexec/openssh/sftp-server", "/usr/libexec/sftp-server")


PEER_MARK = "homemesh-peer="
PEER_MARK_RE = re.compile(re.escape(PEER_MARK) + r"([0-9a-f]{32})")

# Exit status of a refused command: the terminal window keeps the message
# open on it (terminal.py), where an ordinary 1 could be the shell's own.
REFUSED = 126


def default():
    return {"mode": "home", "folders": [], "shell": True, "screen": True}


def current(st):
    share = st.get("share")
    if not isinstance(share, dict) or share.get("mode") not in ("home", "folders"):
        return default()
    folders = [{"path": f["path"], "readonly": bool(f.get("readonly"))}
               for f in share.get("folders", [])
               if isinstance(f, dict) and isinstance(f.get("path"), str) and f["path"].startswith("/")]
    return {"mode": share["mode"], "folders": folders, "shell": share.get("shell", True) is not False,
            "screen": share.get("screen", True) is not False}


def allows_commands(share):
    """May paired computers run commands here (a terminal, scripts)?"""
    return share["mode"] == "home" and share["shell"]


def grants(share, peer):
    """What a peer may do here: the sharing settings and what it may itself.
    None (a peer not known here): what the settings allow everyone."""
    own = state.may(peer) if peer is not None else dict.fromkeys(state.KINDS, True)
    return {"files": own["files"], "shell": own["files"] and own["shell"] and allows_commands(share),
            "screen": own["screen"] and share["screen"], "message": own["message"]}


def allows(st, pid, kind):
    """May the computer with this key do `kind` here? pid None: a key that
    did not come through the gate, which only computers allowed everything
    have; one no longer in the group may nothing."""
    peer = st["peers"].get(pid) if pid else None
    if pid and peer is None:
        return False
    return grants(current(st), peer)[kind]


def restricted(peer):
    """Is this peer allowed less than everyone? Then its key goes through the gate."""
    return not all(state.may(peer).values())


def sftp_server():
    for path in SFTP_SERVERS:
        if os.access(path, os.X_OK):
            return path
    return None


def sandbox_missing():
    """What sharing chosen folders needs and is not there, as the root helper calls it."""
    return [thing for thing, there in (("bubblewrap", shutil.which("bwrap")), ("sshd", sftp_server()))
            if not there]


def mount_points(folders, home):
    """[(folder, where the other computer sees it, read-only)], inside the home folder."""
    home = Path(home)
    taken, points = set(), []
    for folder in folders:
        source = Path(folder["path"])
        if not source.is_dir():
            continue  # removed or unmounted since; skip quietly
        if source == home:
            target = home
        else:
            name = source.name or "root"
            label, number = name, 2
            while label in taken:
                label, number = f"{name} ({number})", number + 1
            taken.add(label)
            target = home / label
        points.append((source, target, folder["readonly"]))
    # The home folder itself (if shared) first, so the others land on top of it.
    return sorted(points, key=lambda point: len(point[1].parts))


def _system_dirs():
    args = ["--ro-bind", "/usr", "/usr"]
    for name in ("/bin", "/sbin", "/lib", "/lib64"):
        if os.path.islink(name):
            args += ["--symlink", os.readlink(name), name]
        elif os.path.isdir(name):
            args += ["--ro-bind", name, name]
    return args + ["--ro-bind-try", "/etc/localtime", "/etc/localtime"]


def account_files():
    """/etc/passwd and /etc/group with only this user: sftp-server looks itself
    up at start, and the other computer has no business seeing the other accounts."""
    me = pwd.getpwuid(os.getuid())
    try:
        group = grp.getgrgid(me.pw_gid).gr_name
    except KeyError:
        group = me.pw_name
    passwd = f"{me.pw_name}:x:{me.pw_uid}:{me.pw_gid}::{me.pw_dir}:/usr/bin/nologin\n"
    return {"/etc/passwd": passwd, "/etc/group": f"{group}:x:{me.pw_gid}:\n"}


def _pipe_with(text):
    read, write = os.pipe()
    os.write(write, text.encode())
    os.close(write)
    os.set_inheritable(read, True)
    return read


def sandbox_command(share, home, server, files=None):
    """bwrap command line; `files` maps a path in the sandbox to a readable fd."""
    command = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session",
               *_system_dirs(), "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    for destination, fd in (files or {}).items():
        command += ["--file", str(fd), destination]
    command += ["--dir", str(home)]
    for source, target, readonly in mount_points(share["folders"], home):
        command += ["--ro-bind" if readonly else "--bind", str(source), str(target)]
    return command + ["--chdir", str(home), server, "-d", str(home)]


def gate_command():
    """What authorized_keys runs for paired computers when commands are off."""
    override = os.environ.get("HOMEMESH_GATE")
    if override:
        return override
    if os.path.exists("/usr/bin/homemesh"):
        return "/usr/bin/homemesh gate"
    launcher = Path(__file__).resolve().parent.parent / "bin" / "homemesh"
    return f"{sys.executable} {launcher} gate"


def is_sftp(command):
    words = command.split()
    return bool(words) and os.path.basename(words[0]) in ("sftp-server", "internal-sftp", "sftp")


def gate(pid=None):
    """Run by sshd for a paired computer's key when it may not do everything:
    commands are off (only some folders are shared, or the whole home folder
    without the terminal), or that computer is allowed less than the others.
    `pid`: whose key it is; keys written before 0.13 say nothing.

    Syncing the group always goes through. Messages and the screen run
    nothing that the other computer chooses, and ask their own settings."""
    original = os.environ.get("SSH_ORIGINAL_COMMAND", "").strip()
    pid = pid if pid and state.ID_RE.match(pid) else None
    if original == "homemesh sync-serve":
        from . import sync
        return sync.serve(caller=pid)
    if original == "homemesh message-serve":
        from . import message
        return message.serve(caller=pid)
    if original == "homemesh screen-serve":
        from . import screen
        return screen.serve(caller=pid)
    st = state.load()
    share = current(st)
    if is_sftp(original):
        if not allows(st, pid, "files"):
            sys.stderr.write(_("HomeMesh: this computer does not share files with yours.\n"))
            return REFUSED
        server = sftp_server()
        if server is None:
            sys.stderr.write("homemesh: no sftp-server\n")
            return 1
        if share["mode"] == "home":
            os.execv(server, [marked(server, pid)])
        if not shutil.which("bwrap"):
            sys.stderr.write(_("HomeMesh: the bubblewrap package is missing, so nothing is shared.\n"))
            return 1
        files = {path: _pipe_with(text) for path, text in account_files().items()}
        command = sandbox_command(share, paths.home(), server, files)
        os.execvp(command[0], [marked(command[0], pid), *command[1:]])
    if allows(st, pid, "shell"):
        return _shell(original)
    if allows_commands(share):
        sys.stderr.write(_("HomeMesh: this computer does not let yours run commands here.\n"))
    elif share["mode"] == "home":
        sys.stderr.write(_("HomeMesh: this computer shares files only; the terminal is off "
                           "in its HomeMesh settings.\n"))
    else:
        sys.stderr.write(_("HomeMesh: this computer shares only chosen folders, over SFTP.\n"))
    return REFUSED


def marked(argv0, pid):
    """The program's name with whose session it is, for end_connections():
    sftp-server makes itself unreadable to the account (no tracing), so not
    in its environment, but its command line can always be read."""
    return f"{argv0} {PEER_MARK}{pid}" if pid else argv0


def _shell(original):
    """What sshd does without a forced command: the command through the
    account's shell, or that shell as a login shell."""
    shell = pwd.getpwuid(os.getuid()).pw_shell or "/bin/sh"
    os.environ.pop("SSH_ORIGINAL_COMMAND", None)
    if original:
        os.execv(shell, [shell, "-c", original])
    os.execv(shell, ["-" + os.path.basename(shell)])


def limits_text(st):
    """For people: the computers allowed less than the others, and what they may not."""
    words = {"files": _("no files"), "shell": _("no terminal"), "screen": _("no screen"),
             "message": _("no messages")}
    shared = current(st)
    parts = []
    for peer in sorted(st["peers"].values(), key=lambda peer: state.shown(peer).casefold()):
        if not restricted(peer):
            continue
        allowed = grants(shared, peer)
        # Only what the settings for everyone would allow: the rest goes without saying.
        everyone = grants(shared, None)
        denied = [words[kind] for kind in state.KINDS if everyone[kind] and not allowed[kind]]
        if denied:
            parts.append(_("{name}: {what}").format(name=state.shown(peer), what=", ".join(denied)))
    return "; ".join(parts)


def summary(share):
    if share["mode"] == "home":
        if share["shell"]:
            return _("The whole home folder, and running commands (terminal)")
        return _("The whole home folder, files only (no terminal)")
    return files_text(share)


def files_text(share):
    """Which files, without the terminal."""
    if share["mode"] == "home":
        return _("The whole home folder")
    if not share["folders"]:
        return _("Nothing (no folder chosen)")
    parts = []
    for folder in share["folders"]:
        name = Path(folder["path"]).name or folder["path"]
        parts.append(f"{name} ({_("read-only") if folder['readonly'] else _("read-write")})")
    return ", ".join(parts)


def end_connections(pid=None):
    """Stop running SFTP sessions of this user, so a change applies now.

    A session started before the change would otherwise keep its old view
    until the other computer disconnects. With `pid`, only that computer's
    sessions, and those whose computer is not known: they did not come
    through the gate. Returns how many were stopped.
    """
    uid, stopped = os.getuid(), 0
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            if os.stat(f"/proc/{entry}").st_uid != uid or _comm(entry) != "sftp-server":
                continue
            if not _started_by_sshd(entry):
                continue
            if pid and _peer_of(entry) not in (pid, None):
                continue  # another computer's
            os.kill(int(entry), signal.SIGTERM)
            stopped += 1
        except (OSError, ValueError):
            continue
    return stopped


def _peer_of(pid):
    """The computer whose session this is, as the gate marked it (marked()), or
    None. In the sandbox the mark is on bwrap, a step or two up."""
    for _level in range(4):
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            found = PEER_MARK_RE.search(f.read().decode(errors="replace"))
        if found:
            return found.group(1)
        if _comm(pid) in ("sshd", "sshd-session"):
            return None
        with open(f"/proc/{pid}/stat") as f:
            pid = f.read().rsplit(")", 1)[1].split()[1]
        if pid in ("0", "1"):
            return None
    return None


def _comm(pid):
    with open(f"/proc/{pid}/comm") as f:
        return f.read().strip()


def _started_by_sshd(pid):
    for _level in range(6):
        with open(f"/proc/{pid}/stat") as f:
            pid = f.read().rsplit(")", 1)[1].split()[1]  # the parent
        if pid in ("0", "1"):
            return False
        if _comm(pid) in ("sshd", "sshd-session"):
            return True
    return False

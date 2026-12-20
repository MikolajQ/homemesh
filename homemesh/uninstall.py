"""What the package runs as root right before it is removed.

The package manager takes away only the program: the paired computers' keys
in ~/.ssh/authorized_keys, sshd with its settings, the firewall rules and
Tailscale would all stay, and the paired computers could still log in. So
this asks in the terminal, and then does for every user here what `homemesh
reset` and `homemesh disable` do.

Questions go to /dev/tty, as the package manager keeps standard input and
output for itself. Where nobody can answer (a graphical package manager,
--noconfirm, no answer in time) each question takes its default: HomeMesh's
own settings go, Tailscale stays, since other things may use it.
"""

import json
import os
import pwd
import select
import subprocess
import termios
import time
from pathlib import Path

from . import paths, system, tailscale
from .i18n import _

ANSWER_WAIT = 60
RESET_WAIT = 90  # telling the other computers takes up to 40 s for one that does not answer
HELPER_STATE = Path("/var/lib/homemesh/state.json")
TTY = "/dev/tty"
KEPT_VARIABLES = ("LANG", "LANGUAGE", "LC_ALL", "LC_MESSAGES", "TERM")


def noconfirm(pid):
    """Whether the package manager (process `pid`) was told not to ask."""
    try:
        return b"--noconfirm" in Path(f"/proc/{int(pid)}/cmdline").read_bytes().split(b"\0")
    except (OSError, ValueError, TypeError):
        return False


class Terminal:
    """Questions in the terminal, or their defaults where there is none."""

    def __init__(self, ask=True):
        self.fd = None
        if ask:
            try:
                self.fd = os.open(TTY, os.O_RDWR | os.O_NOCTTY | os.O_CLOEXEC)
                # In the background nobody sees the question, and reading would stop us.
                if os.tcgetpgrp(self.fd) != os.getpgrp():
                    self.close()
            except OSError:
                self.close()

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def yes(self, question, default):
        if self.fd is None:
            return default
        choice = _("[Y/n]") if default else _("[y/N]")
        try:
            termios.tcflush(self.fd, termios.TCIFLUSH)  # keys pressed before the question are no answer
            os.write(self.fd, f"{question} {choice} ".encode())
            deadline = time.monotonic() + ANSWER_WAIT
            if not select.select([self.fd], [], [], max(0, deadline - time.monotonic()))[0]:
                os.write(self.fd, b"\n")
                self.close()  # nobody there: no waiting for the next question either
                return default
            answer = os.read(self.fd, 256).decode(errors="replace").strip().lower()
        except (OSError, termios.error):
            self.close()
            return default
        if answer.startswith(("y", "t")):  # t: tak
            return True
        return False if answer.startswith("n") else default


def helper_state():
    try:
        found = json.loads(HELPER_STATE.read_text(encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def people():
    """The users of this computer with HomeMesh settings in their home directory."""
    found = {}
    for user in pwd.getpwall():
        if os.path.isfile(os.path.join(user.pw_dir, ".config/homemesh/state.json")):
            found.setdefault(user.pw_uid, user)
    return list(found.values())


def reset(user):
    """`homemesh reset` as that user: None, or what went wrong."""
    env = {name: os.environ[name] for name in KEPT_VARIABLES if name in os.environ}
    env.update(HOME=user.pw_dir, USER=user.pw_name, LOGNAME=user.pw_name, PATH="/usr/local/bin:/usr/bin:/bin",
               XDG_RUNTIME_DIR=f"/run/user/{user.pw_uid}")
    try:
        done = subprocess.run([*paths.program(), "reset", "--yes"], user=user.pw_uid, group=user.pw_gid,
                              extra_groups=os.getgrouplist(user.pw_name, user.pw_gid), env=env, cwd="/",
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                              text=True, errors="replace", timeout=RESET_WAIT)
    except subprocess.TimeoutExpired:
        return _("no answer")
    except (OSError, subprocess.SubprocessError) as error:
        return str(error)
    if done.returncode == 0:
        return None
    return (done.stderr.strip().splitlines() or [str(done.returncode)])[-1]


def run_helper(*args):
    result = system.run_helper(list(args))
    for step in result.steps:
        say(step.get("ok"), system.step_text(step))
    if result.error:
        say(False, result.error)


def say(ok, text):
    print(f"  {'✓' if ok else '✗'} {text}", flush=True)


def run(manager_pid=None):
    """homemesh package-removal. The package goes whatever happens here, so failures are only shown."""
    if os.geteuid() != 0:
        print(_("The package runs this when it is removed. By hand: homemesh reset, then homemesh disable"))
        return 1
    users, saved = people(), helper_state()
    sharing = paths.SSHD_DROPIN.exists() or bool(saved.get("users"))
    if not (users or sharing or saved.get("tailscale")):
        return 0
    terminal = Terminal(ask=not noconfirm(manager_pid))
    try:
        if users or sharing:
            if not terminal.yes(_("HomeMesh: undo its settings as well? This computer leaves the group, the paired "
                                  "computers can no longer log in here, and sshd, firewall and mDNS go back to "
                                  "how they were."), True):
                print(_("HomeMesh's settings stay. The paired computers can still log in here over SSH."), flush=True)
                return 0
        remove_tailscale = tailscale.backend_state() not in ("missing", "down", "NeedsLogin") and terminal.yes(
            _("Log this computer out of Tailscale and turn it off as well? Say no if you use Tailscale for "
              "anything else."), False)
    finally:
        terminal.close()
    # First the group: some of its computers may be within reach only through Tailscale.
    for user in users:
        error = reset(user)
        say(not error, _("{user}: left the group, settings removed.").format(user=user.pw_name) if not error
            else _("{user}: could not remove the settings: {error}").format(user=user.pw_name, error=error))
    if sharing:
        run_helper("disable", "--all")
    if remove_tailscale:
        run_helper("tailscale-remove", "--keep-package")
    return 0

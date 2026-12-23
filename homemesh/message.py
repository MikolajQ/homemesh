"""A message across the whole screen of another computer.

The sender runs `homemesh message-serve` on the other computer (remote.py)
and writes one line of JSON: the text, how many seconds it stays (0: until
someone closes it) and, if wanted, who sends it. That side finds the
desktop (desktop.py) and starts `homemesh notice` in it, which shows the
window (notice.py). The answer says whether the window is up and whether
the screen is locked; a locked screen hides it, so its countdown waits for
the screen to be unlocked.
"""

import json
import select
import subprocess
import sys

from . import desktop, paths, remote, share, state
from .i18n import _
from .util import NAME_RE

MARK = "HOMEMESH-MESSAGE "
LIMIT = 2000  # characters
MAX_SECONDS = 3600
SECONDS = (5, 10, 15, 30, 45, 60, 300, 0)  # what the window offers; 0 is "until closed"
DEFAULT_SECONDS = 10
MAX_INPUT = 64 * 1024
SHOW_WAIT = 10  # seconds for the window to come up
READY = b"shown"


def check(text, seconds):
    """The message as sent, or ValueError."""
    if not isinstance(text, str) or not text.strip() or len(text) > LIMIT:
        raise ValueError("text")
    if not isinstance(seconds, int) or isinstance(seconds, bool) or not 0 <= seconds <= MAX_SECONDS:
        raise ValueError("seconds")
    return text.strip(), seconds


def send(alias, peer, text, seconds, sender=None, timeout=30):
    """Show a message on a paired computer. Returns (True, locked) or (False, why).

    Blocks for up to `timeout` seconds, twice that when the peer refused our
    key at first (remote.settle); call it in a thread from a window.
    """
    text, seconds = check(text, seconds)
    request = {"text": text, "seconds": seconds}
    if sender:
        request["from"] = sender
    for last_try in (False, True):
        try:
            done = subprocess.run(remote.command(alias, "message-serve"),
                                  input=json.dumps(request).encode() + b"\n", capture_output=True,
                                  timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, _("{name} did not answer.").format(name=state.shown(peer))
        except OSError as error:
            return False, str(error)
        answer, stderr = _answer(done.stdout), done.stderr.decode(errors="replace")
        if answer is not None or last_try or not remote.settle(peer, done.returncode, stderr):
            break
    if answer is None:
        return False, remote.explain(peer, done.returncode, stderr)
    if answer.get("shown"):
        return True, bool(answer.get("locked"))
    if answer.get("error") == "no-desktop":
        return False, _("Nobody is logged in to a desktop on {name}.").format(name=state.shown(peer))
    if answer.get("error") == "refused":
        return False, refused_text(peer)
    return False, _("{name} did not take the message.").format(name=state.shown(peer))


def refused_text(peer):
    return _("{name} does not take messages from this computer.").format(name=state.shown(peer))


def _answer(output):
    for line in reversed(output.decode(errors="replace").splitlines()):
        if line.startswith(MARK):
            try:
                answer = json.loads(line[len(MARK):])
            except ValueError:
                return None
            return answer if isinstance(answer, dict) else None
    return None


def _reply(stdout, answer):
    stdout.write((MARK + json.dumps(answer) + "\n").encode())
    stdout.flush()


def sender_name(st, claimed, caller=None):
    """Who sends it, as this computer calls it: the name given to that
    computer here, or its own. Only a computer of the group, never just any
    text; with `caller` (the gate knows whose key it is), only that one."""
    if not (isinstance(claimed, str) and NAME_RE.match(claimed)):
        return None
    if caller:
        peer = st["peers"].get(caller)
        return state.shown(peer) if peer else None
    for peer in st["peers"].values():
        if peer["name"] == claimed:
            return state.shown(peer)
    return None


def serve(stdin=None, stdout=None, caller=None):
    """The other end of send(): run by SSH for a paired computer.
    caller: whose key it is, when the gate knows (share.gate)."""
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    try:
        request = json.loads(stdin.readline(MAX_INPUT))
        text, seconds = check(request.get("text"), request.get("seconds"))
    except (ValueError, AttributeError):
        _reply(stdout, {"error": "bad"})
        return 1
    st = state.load()
    if not share.allows(st, caller, "message"):
        _reply(stdout, {"error": "refused"})
        return share.REFUSED
    sender = sender_name(st, request.get("from"), caller)
    env = desktop.find()
    if env is None:
        _reply(stdout, {"error": "no-desktop"})
        return 1
    command = [*paths.program(), "notice", "--seconds", str(seconds)]
    if sender:
        command.append("--from=" + sender)  # with "=": a name may start with "-"
    if not _show(command, env, text):
        _reply(stdout, {"error": "start"})
        return 1
    _reply(stdout, {"shown": True, "locked": bool(desktop.locked(desktop.session_bus(env)))})
    return 0


def _show(command, env, text):
    """Start the window in the desktop; True once it says that it is up."""
    try:
        child = subprocess.Popen(command, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, start_new_session=True, cwd=env["HOME"])
    except OSError:
        return False
    with child.stdin, child.stdout:
        try:
            child.stdin.write(text.encode())
        except OSError:
            return False
        child.stdin.close()
        ready = select.select([child.stdout], [], [], SHOW_WAIT)[0]
        return bool(ready) and child.stdout.readline().strip() == READY

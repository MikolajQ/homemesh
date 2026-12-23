"""Asking a paired computer to do something on its desktop: show a message,
show its screen.

Both go over the SSH access that syncing the group uses: `homemesh
message-serve` and `homemesh screen-serve` run on the other computer. The
gate lets them through also where commands are off. Whatever a login
script prints before the answer is skipped: answers start with a mark.

A computer that refuses our key gets our letters of introduction and is asked
once more, as when syncing (settle).
"""

import os

from . import letters, share, state, sync, system
from .i18n import _
from .util import hostname

SERVES = ("message-serve", "screen-serve")


def command(alias, serve):
    program = os.environ.get("HOMEMESH_REMOTE_COMMAND", "homemesh")
    return sync.ssh_command(alias) + [f"{program} {serve}"]


def supported(peer):
    """Does that computer's HomeMesh know messages and the screen? Cards say
    "screen" from 0.9.0 on."""
    return isinstance(peer.get("screen"), bool)


def older_text(peer):
    return _("{name} has an older HomeMesh ({version}). Update it there first.").format(
        name=state.shown(peer), version=peer.get("version") or "?")


def refused(code, stderr):
    """Is it on, but did not take our key? 255: ssh's own error, not one of a
    program there."""
    return code == 255 and sync.refused(stderr)


def settle(peer, code, stderr):
    """After a request that did not work. True if it is worth another try: that
    computer had refused our key, but took our letters now."""
    if not refused(code, stderr):
        return False
    pid, st = peer["id"], state.load()
    if pid not in st["peers"]:
        return False
    reach = system.reach(st["peers"][pid], st["id"])
    state.note_reached(st, {pid: reach})  # `introduced` wants to know if this computer was removed
    again = sync.introduced(st, pid)
    with state.transaction() as st:
        state.note_reached(st, {pid: reach})
        if again or not reach.answers:
            state.note_known(st, {pid: again})
    return again


def refused_text(peer):
    """It is on, but did not take our key: what this computer knows about it."""
    peer = state.load()["peers"].get(peer["id"], peer)
    if peer.get("removed_us"):
        return letters.removed_text(peer)
    name = state.shown(peer)
    if peer.get("knows_us"):
        return _("{name} is on and knows this computer, but its SSH server did not accept this computer's key. "
                 "The system log on {name} says why (sshd).").format(name=name)
    return _("{name} is on, but did not accept this computer's key. Open HomeMesh there: if {this} is not in "
             "its list, pair the two again.").format(name=name, this=hostname())


def explain(peer, code, stderr):
    """Why a request did not work, for people."""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    last = lines[-1] if lines else ""
    if refused(code, stderr):
        return refused_text(peer)
    if code == 255:
        return _("{name} is not reachable: {error}").format(name=state.shown(peer), error=last or "ssh")
    if code == 127 or (code == 2 and "invalid choice" in last) or \
            (code == share.REFUSED and "HomeMesh:" in last):
        return older_text(peer)  # its HomeMesh does not know the command, or its gate refuses it
    return last or _("{name} answered with error {code}.").format(name=state.shown(peer), code=code)

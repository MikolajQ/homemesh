"""Asking a paired computer to do something on its desktop: show a message,
show its screen.

Both go over the SSH access that syncing the group uses: `homemesh
message-serve` and `homemesh screen-serve` run on the other computer. The
gate lets them through also where commands are off. Whatever a login
script prints before the answer is skipped: answers start with a mark.
"""

import os

from . import share, state, sync
from .i18n import _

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


def explain(peer, code, stderr):
    """Why a request did not work, for people."""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    last = lines[-1] if lines else ""
    if code == 255:
        return _("{name} is not reachable: {error}").format(name=state.shown(peer), error=last or "ssh")
    if code == 127 or (code == 2 and "invalid choice" in last) or \
            (code == share.REFUSED and "HomeMesh:" in last):
        return older_text(peer)  # its HomeMesh does not know the command, or its gate refuses it
    return last or _("{name} answered with error {code}.").format(name=state.shown(peer), code=code)

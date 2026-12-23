"""Letters of introduction: a member gets to know a new computer without the
member that introduced it.

Members tell each other about new computers whenever they talk (sync.py).
That fails when the computer that paired a new one and some other member are
never on at the same time, such as two systems that take turns on one
laptop: the other member refuses the new computer's key, and nobody who could
tell it about the new computer ever talks to it.

So whenever two members sync, each signs the other's card, as it knows it,
with its HomeMesh key (ssh-keygen -Y sign): a letter. A computer keeps the
letters about itself, the newest one from each member. When a member it knows
of does not answer its questions (presence.py), or refuses its key, it sends
that member its letters, one UDP packet each, to the watcher there
(watch.py). A member that knows the one who signed checks the signature and
takes the card in as if that one had told it (state.merge): the newer card
wins, and a card older than a removal stays removed. Its answer is a pong.

The signature covers the whole card, so a letter carries nothing the signer
did not see. Whoever picks one up on the network can pass on that card and
nothing else.

    intro  {from, to, n, by, card, sig}   card: the sender's, sig: by `by`
"""

import base64
import binascii
import os
import socket
import subprocess
import tempfile
import time

from . import keys, netroute, paths, presence, render, state, system
from .i18n import _
from .state import ID_RE
from .util import can_pair_from, canonical

NAMESPACE = "homemesh-letter"
ARMOR = ("-----BEGIN SSH SIGNATURE-----", "-----END SSH SIGNATURE-----")
MOST = 6  # kept: the newest from as many members
OFFER = 3  # sent to one computer at a time
MAX_SIGNATURE = 1024  # base64; an Ed25519 one takes about 400
WAIT = 0.8  # seconds for an answer, twice: the other computer runs ssh-keygen first


def _text(by, card):
    """What the signature covers."""
    return canonical({"letter": 1, "by": by, "card": card})


def write(me, card):
    """A letter about the computer with this card, signed here. None if signing fails."""
    try:
        done = subprocess.run(["ssh-keygen", "-Y", "sign", "-q", "-f", str(paths.identity()), "-n", NAMESPACE],
                              input=_text(me, card), capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    lines = done.stdout.decode(errors="replace").strip().splitlines()
    if done.returncode != 0 or len(lines) < 3 or (lines[0], lines[-1]) != ARMOR:
        return None
    return {"card": card, "sig": "".join(line.strip() for line in lines[1:-1])}


def _sound(signature):
    if not isinstance(signature, str) or not 0 < len(signature) <= MAX_SIGNATURE:
        return False
    try:
        base64.b64decode(signature, validate=True)
    except (binascii.Error, ValueError):
        return False
    return True


def genuine(st, by, card, signature):
    """Did the member `by` sign exactly this card?"""
    signer = st["peers"].get(by) if isinstance(by, str) and ID_RE.match(by) else None
    if not signer or not isinstance(card, dict) or not _sound(signature):
        return False
    try:
        state.validate_card(card)
    except ValueError:
        return False
    armored = "\n".join([ARMOR[0], *(signature[at:at + 70] for at in range(0, len(signature), 70)), ARMOR[1], ""])
    with tempfile.TemporaryDirectory(prefix="homemesh-letter-") as folder:
        signers, signed = os.path.join(folder, "signers"), os.path.join(folder, "signature")
        with open(signers, "w") as f:
            f.write(f'{by} namespaces="{NAMESPACE}" {signer["userkey"]}\n')
        with open(signed, "w") as f:
            f.write(armored)
        try:
            done = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", signers, "-I", by, "-n", NAMESPACE,
                                   "-s", signed], input=_text(by, card), capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            return False
    return done.returncode == 0


def _ours(st, card):
    """Is it this computer's card, with the keys it has now?"""
    return (isinstance(card, dict) and card.get("id") == st["id"]
            and card.get("userkey") == keys.ensure_identity() and card.get("hostkey") == keys.host_key())


def keep(st, by, letter):
    """Keep a letter about this computer that the member `by` sent. True if kept."""
    if not isinstance(letter, dict) or not _ours(st, letter.get("card")):
        return False
    mine = st.setdefault("letters", {})
    known = mine.get(by)
    if known and known.get("sig") == letter.get("sig") and known.get("card") == letter["card"]:
        return False  # the same again: nothing to check
    if known and known["card"].get("updated", 0) > letter["card"].get("updated", 0):
        return False
    if not genuine(st, by, letter["card"], letter.get("sig")):
        return False
    mine[by] = {"card": letter["card"], "sig": letter["sig"], "got": time.time()}
    for signer in [signer for signer in mine if signer not in st["peers"]]:
        del mine[signer]  # it has left the group: nobody would take its word
    for signer in sorted(mine, key=lambda signer: mine[signer].get("got", 0))[:-MOST]:
        del mine[signer]
    return True


def offer(st, pid):
    """[(signer, letter)] to show the peer `pid`, the likeliest to work first:
    from the member that introduced it to us, then from directly paired ones."""
    peer = st["peers"].get(pid, {})
    found = []
    for by, letter in st.get("letters", {}).items():
        if by == pid or by not in st["peers"] or not _ours(st, letter.get("card")):
            continue
        found.append((by != peer.get("via"), st["peers"][by].get("via") != "direct", -letter.get("got", 0), by))
    return [(by, st["letters"][by]) for *_order, by in sorted(found)][:OFFER]


def addresses(peer, hint=None):
    """Where a peer that refuses our key may be: at home, and in the VPNs this computer is in."""
    found = [hint] if hint else []
    local = system.resolve(system.peer_host(peer), peer["port"])
    found += [local] if local and local not in found else []
    found += [item["addr"] for item in peer.get("vpn") or []
              if ":" not in item["addr"] and item["addr"] not in found and netroute.routed(item["addr"])]
    return found


def introduce(st, pid, where):
    """Show the peer `pid` our letters, at the addresses `where`. The address
    where it answered that it knows this computer now, or None."""
    letters = offer(st, pid)
    if not letters:
        return None
    for address in where:
        nonce = os.urandom(8).hex()
        notes = [presence.message("intro", st["id"], pid, n=nonce, by=by, card=letter["card"], sig=letter["sig"])
                 for by, letter in letters]
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect((address, presence.port()))
                for _attempt in range(2):
                    for note in notes:
                        sock.send(note)
                    if _answered(sock, pid, nonce, time.monotonic() + WAIT):
                        return address
        except OSError:  # nobody listens there, or no way to it
            continue
    return None


def _answered(sock, pid, nonce, deadline):
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            return False
        sock.settimeout(left)
        try:
            note = presence.read(sock.recv(4096))
        except socket.timeout:
            return False
        if note and note["t"] == "pong" and note["from"] == pid and note.get("n") == nonce:
            return True


def receive(note, address):
    """A letter that came in (watch.py). The id of the computer that it is
    about, when that computer is in the group now, or None: then no answer."""
    card, by = note.get("card"), note.get("by")
    if note.get("t") != "intro" or not can_pair_from(address) or not isinstance(card, dict) \
            or card.get("id") != note["from"] or by == note["from"]:
        return None
    st = state.load()
    if note["to"] != st["id"] or not genuine(st, by, card, note.get("sig")):
        return None
    with state.transaction() as st:
        if by not in st["peers"]:  # removed in the meantime
            return None
        state.merge(st, [card], {}, via=by)
        if note["from"] not in st["peers"]:
            return None
        # Also for a computer known before: it sends letters when its key is
        # refused here, so its line in authorized_keys may have got lost.
        render.apply(st)
        return note["from"]


def removed_text(peer):
    """For people: a peer says that this computer was removed from the group."""
    return _("{name} says that this computer was removed from the group, so it does not let it in. To connect "
             "them again, pair the two again.").format(name=state.shown(peer))


def learn_text(st, peer):
    """For people: when a peer that does not know this computer yet learns about it."""
    introducer = st["peers"].get(peer.get("via"))
    if introducer:
        return _("It will learn about it as soon as it is on at the same time as {introducer}; with HomeMesh "
                 "0.10 or later on all three, {introducer} need not be on then.").format(
                     introducer=introducer["name"])
    return _("It will learn about it as soon as it is on at the same time as a computer that knows both; with "
             "HomeMesh 0.10 or later, that one need not be on then.")

"""Invitations: pairing with a computer that is somewhere else.

Pairing shows a code on both screens, so it needs someone at each computer.
An invitation stands in for the person at this one: made here, it holds a
random key, and a computer that brings it back proves that it knows the key.
Then nobody has to confirm anything here, and the window may be closed.

The two computers still have to reach each other, through a VPN both are in
(HomeMesh makes no tunnels of its own, see vpn.py), such as Tailscale with one
account. The invitation names this computer's VPN addresses, IPv4 only, as
pairing runs over IPv4:

    homemesh:invite?from=desk&at=100.101.102.103&key=<26 letters: 128 bits>

There is one at a time: a new one replaces the last. It is gone once used or
cancelled, and after a day. The key stays in state.json, which only this
account can read; whoever can read it could as well change the file.

Who answers: the window while it is open, and the watcher (watch.py) as long
as there is an invitation. The computer with the invitation tries the pairing
ports one after the other (a second person on that computer has the next
one), and its hello names the invitation by an id, which says nothing of the
key. After the usual hellos and nonces (proto.py) come the proofs:

    asker -> answerer   proof  {mac: HMAC(key, "asker", transcript)}
    answerer -> asker   proof  {mac: HMAC(key, "answerer", transcript)}  or a refusal

The transcript is what the code is computed from otherwise: both offers, with
their keys, and both nonces. So a proof holds only for the keys that were
swapped, and only on this one connection. The asker proves first. Whoever
poses as the answerer learns nothing from that proof: a 128-bit key cannot be
guessed from it.
"""

import base64
import binascii
import hashlib
import hmac
import ipaddress
import os
import time
import urllib.parse
from collections import namedtuple

from . import PORT, PORT_SPAN, vpn
from .i18n import _
from .util import NAME_RE

SCHEME = "homemesh"
KEY_BYTES = 16
LIFETIME = 24 * 3600
MOST = 4  # addresses in one invitation


class Invitation(namedtuple("Invitation", "name at key")):
    """One read from a link: who made it, where it is, and the key."""

    @property
    def id(self):
        return ident(self.key)


def ident(key):
    """What the hello names the invitation by."""
    return hashlib.sha256(b"homemesh-invite-id\0" + key).hexdigest()[:16]


def _letters(key):
    return base64.b32encode(key).decode().rstrip("=").lower()


def _key(letters):
    letters = letters.upper()
    try:
        key = base64.b32decode(letters + "=" * (-len(letters) % 8))
    except (binascii.Error, ValueError):
        raise ValueError("bad key") from None
    if len(key) != KEY_BYTES:
        raise ValueError("bad key")
    return key


def link(name, at, key):
    return f"{SCHEME}:invite?from={name}&at={','.join(at)}&key={_letters(key)}"


def is_link(text):
    return isinstance(text, str) and text.strip().lower().startswith(SCHEME + ":")


def parse(text):
    """The invitation in a link, or ValueError. A mail program may have broken
    the link into lines, so spaces and line breaks do not count."""
    text = "".join(str(text).split())
    parts = urllib.parse.urlsplit(text)
    if parts.scheme.lower() != SCHEME or (parts.netloc or parts.path).strip("/").lower() != "invite":
        raise ValueError("not an invitation")
    query = urllib.parse.parse_qs(parts.query)

    def field(name):
        values = query.get(name, [])
        if len(values) != 1:
            raise ValueError(f"no {name}")
        return values[0]
    name = field("from").lower()
    if not NAME_RE.match(name):
        raise ValueError("bad name")
    at = []
    for item in field("at").split(","):
        try:
            address = ipaddress.IPv4Address(item)
        except ValueError:
            raise ValueError("bad address") from None
        # Never where an invitation could send this computer out to the internet.
        if not vpn.allowed(str(address)):
            raise ValueError("bad address")
        if str(address) not in at:
            at.append(str(address))
    if not 0 < len(at) <= MOST:
        raise ValueError("bad addresses")
    return Invitation(name, tuple(at), _key(field("key")))


def addresses(links=None):
    """Where a computer from elsewhere reaches this one: its VPN addresses, IPv4."""
    return [item["addr"] for item in vpn.addresses(links) if ":" not in item["addr"]][:MOST]


def ports():
    """Where the invited computer knocks, in turn."""
    base = int(os.environ.get("HOMEMESH_PORT", PORT))
    return range(base, base + PORT_SPAN)


# ---------------------------------------------------------------- here

def create(st, at, now=None):
    """A new invitation in the state, in place of the last one."""
    now = time.time() if now is None else now
    key = os.urandom(KEY_BYTES)
    st["invite"] = {"id": ident(key), "key": key.hex(), "at": list(at)[:MOST], "made": now,
                    "expires": now + LIFETIME}
    return st["invite"]


def current(st, now=None):
    """The invitation that still holds, or None."""
    item = st.get("invite")
    now = time.time() if now is None else now
    if not isinstance(item, dict) or not isinstance(item.get("expires"), (int, float)) or item["expires"] <= now:
        return None
    try:
        key = bytes.fromhex(item.get("key", ""))
    except (TypeError, ValueError):
        return None
    if len(key) != KEY_BYTES or item.get("id") != ident(key) or not isinstance(item.get("at"), list):
        return None
    return item


def link_of(item, name):
    return link(name, item["at"], bytes.fromhex(item["key"]))


def key_of(item):
    return bytes.fromhex(item["key"])


def take(st, wanted):
    """Use the invitation up. False when it is no longer there."""
    item = current(st)
    if item is None or item["id"] != wanted:
        return False
    del st["invite"]
    return True


def cancel(st):
    return st.pop("invite", None) is not None


def until_text(expires, now=None):
    """When an invitation expires, for people: within a day, so today or tomorrow."""
    when, today = time.localtime(expires), time.localtime(now)
    clock = time.strftime("%H:%M", when)
    if (when.tm_year, when.tm_yday) == (today.tm_year, today.tm_yday):
        return _("today at {time}").format(time=clock)
    return _("tomorrow at {time}").format(time=clock)


def tidy(st, now=None):
    """Drop an invitation that has expired. True if there was one."""
    if "invite" in st and current(st, now) is None:
        del st["invite"]
        return True
    return False


# -------------------------------------------------------------- proofs

def prove(key, role, digest):
    return hmac.new(key, b"homemesh-invite-v1\0" + role.encode() + b"\0" + digest, hashlib.sha256).hexdigest()


def proof(key, role, digest):
    return {"t": "proof", "mac": prove(key, role, digest)}


def genuine(message, key, role, digest):
    mac = message.get("mac")
    return message.get("t") == "proof" and isinstance(mac, str) and \
        hmac.compare_digest(mac.encode(errors="replace"), prove(key, role, digest).encode())

"""One pairing from start to finish, for the window and the terminal alike.

Runs in a worker thread and reports to `ui`, an object with the methods
code(card, code), remote_confirmed(), paired(card) and failed(message).
With an invitation (invite.py) there is no code: join() brings one to the
computer that made it, and answer_invite() takes it there.
"""

import socket
import sys

from . import invite, netroute, proto, render, state
from .i18n import _
from .proto import NotInvited, PairingError

CONNECT = 6  # seconds; whatever answers through a VPN does so at once


class Session:
    def __init__(self, ui):
        self.ui = ui
        self.chan = None
        self.conf = None
        self.cancelled = False

    def ask(self, host, port):
        """We start: connect to the other computer."""
        try:
            self.chan = proto.connect(host, port)
        except PairingError as error:
            self.ui.failed(str(error))
            return False
        return self._run(None)

    def answer(self, chan, hello):
        """The other computer started; `hello` is its first message."""
        self.chan = chan
        return self._run(hello)

    def join(self, invitation):
        """We bring an invitation (invite.Invitation) to the computer that made it."""
        return self._run(None, invitation)

    def _run(self, hello, invitation=None):
        try:
            with state.transaction() as st:
                offer = {"card": state.own_card(st, bump=True), "members": state.member_cards(st)}
            if offer["card"]["hostkey"] is None:
                raise PairingError(_("Enable sharing on this computer first."))
            if invitation is not None:
                theirs, digest = self._knock(invitation, offer)
            elif hello is None:
                theirs, code, digest = proto.initiate(self.chan, offer)
            else:
                theirs, code, digest = proto.respond(self.chan, hello, offer)
            try:
                card = state.validate_card(theirs["card"])
            except ValueError:
                raise PairingError(_("The other computer sent invalid data.")) from None
            if card["id"] == offer["card"]["id"]:
                raise PairingError(_("That is this computer."))
            if invitation is not None:
                self._prove(invitation, digest, card)
            else:
                self._confirm(card, code)
            with state.transaction() as st:
                state.pairing_apply(st, theirs["card"], theirs.get("members", []))
                render.apply(st)
            self.ui.paired(card)
            return True
        except PairingError as error:
            self.ui.failed(str(error))
            return False
        finally:
            if self.chan:
                self.chan.close()

    def _confirm(self, card, code):
        """The people compare the code on both screens."""
        self.conf = proto.Confirmation(self.chan)
        if self.cancelled:
            self.conf.decide(False)
        self.ui.code(card, code)
        if not self.conf.wait_remote():
            raise PairingError(_("On {name}, “Does not match” was clicked. If the codes "
                                 "differed, someone may have posed as one of the computers.")
                               .format(name=card["name"]))
        self.ui.remote_confirmed()
        if not self.conf.wait_local():
            raise PairingError(_("Cancelled."))

    def _knock(self, invitation, offer):
        """Find the computer that made the invitation: at each of its addresses
        that this computer has a way to, on the pairing ports one after another."""
        routed = [address for address in invitation.at if netroute.routed(address)]
        if not routed:
            raise PairingError(not_in_vpn_text(invitation.name))
        stale, trouble = False, None
        for address in routed:
            for port in invite.ports():
                if self.cancelled:
                    raise PairingError(_("Cancelled."))
                try:
                    sock = socket.create_connection((address, port), timeout=CONNECT)
                except ConnectionRefusedError:
                    continue  # nothing listens on this port
                except OSError:
                    break  # no answer at this address at all
                self.chan = proto.Channel(sock)
                try:
                    theirs, _code, digest = proto.initiate(self.chan, offer, invite=invitation.id)
                    return theirs, digest
                except NotInvited:
                    stale = True  # someone else's HomeMesh there, or the invitation is gone
                except PairingError as error:
                    trouble = trouble or error  # something else listens there, or it said why not
                self.chan.close()
                self.chan = None
        if stale:
            raise PairingError(proto.REFUSALS["no-invite"]())
        if trouble:
            raise trouble
        # Once the invitation is used, cancelled or expired, nothing listens there either.
        raise PairingError(_("{name} does not answer the invitation. Is it on, with you logged in there? Or the "
                             "invitation is no longer valid: it was used or cancelled, or it has expired.")
                           .format(name=invitation.name))

    def _prove(self, invitation, digest, card):
        """We know the key; then the other computer proves that it does too."""
        self.chan.send(invite.proof(invitation.key, "asker", digest))
        reply = self.chan.recv()
        if reply.get("t") == "refuse":
            raise proto.refusal(reply)
        if not invite.genuine(reply, invitation.key, "answerer", digest):
            raise PairingError(_("{name} could not prove that it made the invitation: someone may be posing as "
                                 "it. Stopped.").format(name=card["name"]))

    def decide(self, ok):
        if self.conf:
            self.conf.decide(ok)

    def cancel(self):
        self.cancelled = True
        if self.conf:
            self.conf.decide(False)
        elif self.chan:
            self.chan.close()


def not_in_vpn_text(name):
    return _("This computer is not in the same VPN as {name}. Turn on “Away from home” here and log in to "
             "Tailscale with the same account as on {name}.").format(name=name)


def wants_invite(hello):
    return "invite" in hello


def answer_invite(chan, hello, address):
    """Somebody brings an invitation that this computer made (invite.py). Nobody
    here confirms anything: the key does. The new computer's card, or None."""
    wanted = hello.get("invite")
    item = offer = None
    with state.transaction() as st:
        found = invite.current(st)
        if found and found["id"] == wanted:
            item = found
            offer = {"card": state.own_card(st, bump=True), "members": state.member_cards(st)}
    # Tailscale's addresses are also used inside some internet providers'
    # networks: only through the VPN itself, or from the local network.
    if item is None or not netroute.routed(address.split("%")[0]):
        proto.refuse(chan, "no-invite")
        return None
    if offer["card"]["hostkey"] is None:
        proto.refuse(chan, "not-ready")
        return None
    key = invite.key_of(item)
    try:
        theirs, _code, digest = proto.respond(chan, hello, offer, invite=wanted)
        card = state.validate_card(theirs["card"])
        if card["id"] == offer["card"]["id"]:
            raise PairingError("that is this computer")
        if not invite.genuine(chan.recv(), key, "asker", digest):
            proto.refuse(chan, "wrong-key")
            raise PairingError("wrong key")
        with state.transaction() as st:
            if not invite.take(st, wanted):  # used up in the meantime
                proto.refuse(chan, "no-invite")
                raise PairingError("used up")
            state.pairing_apply(st, theirs["card"], theirs.get("members", []))
            render.apply(st)
        try:
            chan.send(invite.proof(key, "answerer", digest))
        except OSError:
            pass  # paired here; there it says what went wrong
        return card
    except (PairingError, ValueError, OSError) as error:
        print(f"homemesh: invitation from {address}: {error}", file=sys.stderr, flush=True)
        return None

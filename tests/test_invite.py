"""Invitations: the link, the invitation kept here, the proofs, and both ends
of pairing with one over a socket pair (this computer is alfa, the one that
made it; beta brings it)."""

import os
import socket
import threading
import time
import unittest
from unittest import mock

from support import HomeTestCase, card

from homemesh import invite, pairing, proto, state, watch
from homemesh.proto import Channel, NotInvited, PairingError

KEY = bytes(range(16))


class LinkTest(unittest.TestCase):
    def test_round_trip(self):
        text = invite.link("desk", ["100.101.102.103", "10.147.17.5"], KEY)
        self.assertTrue(text.startswith("homemesh:invite?from=desk&at=100.101.102.103,10.147.17.5&key="))
        self.assertEqual(len(text.rsplit("=", 1)[1]), 26)  # 128 bits, no padding
        got = invite.parse(text)
        self.assertEqual(got, invite.Invitation("desk", ("100.101.102.103", "10.147.17.5"), KEY))
        self.assertEqual(got.id, invite.ident(KEY))
        self.assertTrue(invite.is_link(text))
        self.assertFalse(invite.is_link("--demo"))

    def test_forms_that_reach_the_window(self):
        text = invite.link("desk", ["100.101.102.103"], KEY)
        query = text.split("?", 1)[1]
        # GLib hands a link over as a file, and its URI then reads so.
        for form in (f"homemesh:///invite?{query}", f"homemesh://invite/?{query}", f"HomeMesh:invite?{query}",
                     "  " + text[:30] + "\n  " + text[30:] + " \n",  # broken into lines by a mail program
                     text.replace(",", "%2C")):
            self.assertEqual(invite.parse(form).key, KEY, form)

    def test_refused(self):
        good = invite.link("desk", ["100.101.102.103"], KEY)
        key = good.rsplit("=", 1)[1]
        for text in ("https://example.com/invite?from=desk&at=100.101.102.103&key=" + key,
                     "homemesh:pair?from=desk&at=100.101.102.103&key=" + key,
                     good.replace("key=" + key, "key=" + key[:-2]),  # cut short
                     good.replace("key=" + key, "key=" + key + "aa"),
                     good.replace("key=" + key, "key=1" + key[1:]),  # not base32
                     good.replace("&key=" + key, ""),
                     good + "&key=" + key,  # twice
                     good.replace("from=desk", "from=desk_top"),
                     good.replace("100.101.102.103", "8.8.8.8"),  # out to the internet: never
                     good.replace("100.101.102.103", "fd7a:115c:a1e0::1"),
                     good.replace("100.101.102.103", ""),
                     good.replace("100.101.102.103", ",".join(f"10.0.0.{n}" for n in range(1, 6))),
                     "homemesh:", ""):
            with self.assertRaises(ValueError, msg=text):
                invite.parse(text)

    def test_ports(self):
        with mock.patch.dict(os.environ, {"HOMEMESH_PORT": "50000"}):
            self.assertEqual(list(invite.ports()), list(range(50000, 50010)))

    def test_addresses_are_the_vpns_ipv4(self):
        links = [{"ifname": "tailscale0", "addr_info": [
            {"local": "100.101.102.103", "scope": "global"}, {"local": "fd7a:115c:a1e0::1", "scope": "global"}]},
            {"ifname": "wlan0", "addr_info": [{"local": "192.168.1.20", "scope": "global"}]}]
        with mock.patch.dict(os.environ):
            os.environ.pop("HOMEMESH_TEST_VPN", None)
            self.assertEqual(invite.addresses(links), ["100.101.102.103"])


class KeptTest(unittest.TestCase):
    def test_one_at_a_time_for_a_day(self):
        st = {}
        first = invite.create(st, ["100.101.102.103"], now=1000)
        self.assertIs(invite.current(st, now=1000), first)
        second = invite.create(st, ["100.101.102.103"], now=2000)
        self.assertNotEqual(first["key"], second["key"])
        self.assertEqual(st["invite"], second)
        self.assertIsNotNone(invite.current(st, now=2000 + invite.LIFETIME - 1))
        self.assertIsNone(invite.current(st, now=2000 + invite.LIFETIME))
        self.assertTrue(invite.tidy(st, now=2000 + invite.LIFETIME))
        self.assertNotIn("invite", st)

    def test_used_once(self):
        st = {}
        item = invite.create(st, ["100.101.102.103"])
        self.assertFalse(invite.take(st, "0" * 16))
        self.assertTrue(invite.take(st, item["id"]))
        self.assertFalse(invite.take(st, item["id"]))
        self.assertFalse(invite.cancel(st))

    def test_damaged_is_none(self):
        st = {}
        item = invite.create(st, ["100.101.102.103"])
        for broken in ({**item, "key": "zz"}, {**item, "id": "1" * 16}, {**item, "expires": "tomorrow"},
                       {**item, "at": "100.101.102.103"}, "invite"):
            self.assertIsNone(invite.current({"invite": broken}), broken)

    def test_link_of_kept(self):
        st = {}
        item = invite.create(st, ["100.101.102.103"])
        got = invite.parse(invite.link_of(item, "desk"))
        self.assertEqual((got.id, got.at), (item["id"], ("100.101.102.103",)))

    def test_until(self):
        now = time.mktime((2026, 12, 10, 9, 30, 0, 0, 0, -1))
        self.assertEqual(invite.until_text(now + 3600, now), "today at 10:30")
        self.assertEqual(invite.until_text(now + invite.LIFETIME, now), "tomorrow at 09:30")
        new_year = time.mktime((2026, 12, 31, 20, 0, 0, 0, 0, -1))
        self.assertEqual(invite.until_text(new_year + invite.LIFETIME, new_year), "tomorrow at 20:00")


class ProofTest(unittest.TestCase):
    def test_proof(self):
        digest = b"\x07" * 32
        made = invite.proof(KEY, "asker", digest)
        self.assertTrue(invite.genuine(made, KEY, "asker", digest))
        self.assertFalse(invite.genuine(made, KEY, "answerer", digest))  # not to be sent back
        self.assertFalse(invite.genuine(made, KEY, "asker", b"\x08" * 32))
        self.assertFalse(invite.genuine(made, bytes(16), "asker", digest))
        for odd in ({"t": "proof", "mac": 5}, {"t": "proof", "mac": "ź" * 64}, {"t": "confirm", "ok": True}, {}):
            self.assertFalse(invite.genuine(odd, KEY, "asker", digest))


def offer(char, name):
    return {"card": card(char, name, 10), "members": []}


class ExchangeTest(unittest.TestCase):
    """Both ends of the protocol, without the state."""

    def exchange(self, answer, invite_id="1" * 16, tamper=None):
        a, b = socket.socketpair()
        thread = threading.Thread(target=answer, args=(Channel(b),), daemon=True)
        thread.start()
        try:
            return proto.initiate(Channel(a), offer("b", "beta"), invite=invite_id)
        finally:
            a.close()
            thread.join(5)
            b.close()

    def test_not_invited(self):
        def answer(chan):
            proto.read_hello(chan)
            proto.refuse(chan, "no-invite")
        with self.assertRaisesRegex(NotInvited, "no longer valid"):
            self.exchange(answer)

    def test_an_older_homemesh_does_not_count(self):
        def answer(chan):  # 0.10: takes it for pairing by code
            try:
                proto.respond(chan, proto.read_hello(chan), offer("a", "alfa"))
            except PairingError:
                pass
        with self.assertRaises(NotInvited):
            self.exchange(answer)

    def test_the_answer_names_the_invitation(self):
        def answer(chan):
            hello = proto.read_hello(chan)
            self.assertEqual(hello["invite"], "1" * 16)
            try:
                proto.respond(chan, hello, offer("a", "alfa"), invite=hello["invite"])
            except PairingError:
                pass
        theirs, code, digest = self.exchange(answer)
        self.assertEqual(theirs["card"]["name"], "alfa")
        self.assertEqual(len(digest), 32)


class AnswerTest(HomeTestCase):
    """alfa made an invitation; beta brings it, or someone else tries."""

    def setUp(self):
        super().setUp()
        with state.transaction() as st:
            self.me = state.own_card(st)
            self.item = invite.create(st, ["127.0.0.1"])
        self.key = invite.key_of(self.item)

    def bring(self, key=None, invite_id=None, address="127.0.0.1", tamper_card=False):
        """beta's side in a thread, alfa's here. (alfa's result, what beta got)"""
        a, b = socket.socketpair()
        got = {}

        def beta():
            chan = Channel(a)
            try:
                mine = offer("b", "beta")
                theirs, _code, digest = proto.initiate(chan, mine, invite=invite_id or self.item["id"])
                got["card"] = theirs["card"]
                chan.send(invite.proof(key or self.key, "asker", digest))
                reply = chan.recv()
                if reply.get("t") == "refuse":
                    got["refused"] = reply["reason"]
                else:
                    got["genuine"] = invite.genuine(reply, key or self.key, "answerer", digest)
            except PairingError as error:
                got["error"] = error
        thread = threading.Thread(target=beta, daemon=True)
        thread.start()
        chan = Channel(b)
        try:
            hello = proto.read_hello(chan)
            if tamper_card:  # someone in between puts in his own key
                hello["card"] = {**hello["card"], "userkey": card("e", "evil", 10)["userkey"]}
            result = pairing.answer_invite(chan, hello, address)
        finally:
            chan.close()
            thread.join(5)
            a.close()
        return result, got

    def test_beta_joins(self):
        result, got = self.bring()
        self.assertEqual(result["name"], "beta")
        self.assertTrue(got.get("genuine"), got)
        self.assertEqual(got["card"]["id"], self.me["id"])
        st = state.load()
        self.assertEqual(st["peers"]["b" * 32]["via"], "direct")
        self.assertNotIn("invite", st)  # used up
        self.assertIn("homemesh:" + "b" * 32, (self.home / ".ssh/authorized_keys").read_text())
        result, got = self.bring()  # the same link again
        self.assertIsNone(result)
        self.assertIsInstance(got.get("error"), NotInvited)

    def test_wrong_key(self):
        result, got = self.bring(key=bytes(16))
        self.assertIsNone(result)
        self.assertEqual(got.get("refused"), "wrong-key")
        st = state.load()
        self.assertEqual(st["peers"], {})
        self.assertIsNotNone(invite.current(st))  # still there for the right one

    def test_a_key_swapped_in_between_does_not_fit(self):
        result, got = self.bring(tamper_card=True)
        self.assertIsNone(result)
        self.assertEqual(got.get("refused"), "wrong-key")
        self.assertEqual(state.load()["peers"], {})

    def test_another_invitation(self):
        result, got = self.bring(invite_id="2" * 16)
        self.assertIsNone(result)
        self.assertIsInstance(got.get("error"), NotInvited)

    def test_expired(self):
        with state.transaction() as st:
            st["invite"]["expires"] = time.time() - 1
        result, got = self.bring()
        self.assertIsNone(result)
        self.assertIsInstance(got.get("error"), NotInvited)

    def test_tailscale_range_from_the_internet(self):
        # 100.64.0.0/10 is used inside some providers' networks too: only through the VPN.
        with mock.patch("homemesh.netroute.routed", return_value=False):
            result, got = self.bring(address="100.70.1.2")
        self.assertIsNone(result)
        self.assertIsInstance(got.get("error"), NotInvited)
        self.assertIsNotNone(invite.current(state.load()))


class JoinTest(HomeTestCase):
    """beta's side: where it knocks, and what it says when nothing answers."""

    name = "beta"

    def test_not_in_that_vpn(self):
        invitation = invite.Invitation("desk", ("100.101.102.103",), KEY)
        reports = []
        ui = mock.Mock(failed=reports.append)
        with mock.patch("homemesh.netroute.routed", return_value=False):
            self.assertFalse(pairing.Session(ui).join(invitation))
        self.assertIn("not in the same VPN as desk", reports[0])

    def test_nothing_answers(self):
        with socket.socket() as probe:  # a port where nothing listens
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        reports = []
        ui = mock.Mock(failed=reports.append)
        with mock.patch.dict(os.environ, {"HOMEMESH_PORT": str(port)}), \
                mock.patch("homemesh.invite.ports", return_value=[port]):
            self.assertFalse(pairing.Session(ui).join(invite.Invitation("desk", ("127.0.0.1",), KEY)))
        self.assertIn("desk does not answer the invitation", reports[0])

    def test_skips_someone_elses_homemesh(self):
        """The first port has another person's HomeMesh, the second the invitation's."""
        servers = []
        for _n in range(2):
            server = socket.socket()
            server.bind(("127.0.0.1", 0))
            server.listen(1)
            servers.append(server)

        def other(server):
            conn, _addr = server.accept()
            chan = Channel(conn)
            proto.read_hello(chan)
            proto.refuse(chan, "no-invite")
            conn.close()

        def made_it(server):
            conn, _addr = server.accept()
            chan = Channel(conn)
            hello = proto.read_hello(chan)
            _theirs, _code, digest = proto.respond(chan, hello, offer("a", "alfa"), invite=hello["invite"])
            if invite.genuine(chan.recv(), KEY, "asker", digest):
                chan.send(invite.proof(KEY, "answerer", digest))
            conn.close()
        for server, serve in zip(servers, (other, made_it)):
            threading.Thread(target=serve, args=(server,), daemon=True).start()
        paired = []
        ui = mock.Mock(paired=paired.append, failed=self.fail)
        ports = [server.getsockname()[1] for server in servers]
        with mock.patch("homemesh.invite.ports", return_value=ports):
            self.assertTrue(pairing.Session(ui).join(invite.Invitation("alfa", ("127.0.0.1",), KEY)))
        for server in servers:
            server.close()
        self.assertEqual(paired[0]["name"], "alfa")
        self.assertEqual(state.load()["peers"]["a" * 32]["via"], "direct")


class WatcherTest(HomeTestCase):
    def test_listens_only_while_an_invitation_waits(self):
        port = None
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        os.environ["HOMEMESH_PORT"] = str(port)
        with state.transaction() as st:
            state.own_card(st)
            st["login"] = False  # it runs for the invitation only
        watcher = watch.Watcher(check=lambda *a: None, sync_all=lambda **k: {}, introduce=lambda *a: None)
        self.assertFalse(watcher.refresh())
        self.assertIsNone(watcher.inviter)
        with state.transaction() as st:
            invite.create(st, ["127.0.0.1"])
        self.assertTrue(watcher.refresh())
        self.assertIsNotNone(watcher.inviter)
        self.assertEqual(watcher.seen, {})
        self.assertLess(watcher.invite_due - time.monotonic(), invite.LIFETIME + 1)
        with socket.create_connection(("127.0.0.1", watcher.inviter.port), timeout=2):
            pass
        with state.transaction() as st:
            st["invite"]["expires"] = time.time() - 1
        self.assertFalse(watcher.refresh())
        self.assertIsNone(watcher.inviter)
        self.assertNotIn("invite", state.load())  # tidied away

    def test_start_for_an_invitation(self):
        st = {"peers": {}, "login": False}
        started = []
        with mock.patch.object(watch, "start", started.append), mock.patch.object(watch, "stop") as stop:
            watch.follow(st)
            self.assertEqual(started, [])
            stop.assert_called_once()
            invite.create(st, ["127.0.0.1"])
            watch.follow(st)
            self.assertEqual(started, [st])


if __name__ == "__main__":
    unittest.main()

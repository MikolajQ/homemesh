"""Letters of introduction: written, checked, kept, offered and taken in.

This computer is gamma. beta is a member it knows, with a real key, so that
it can sign; alfa is a new computer that beta paired with and gamma has
never heard of.
"""

import io
import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path

from support import HomeTestCase, card

from homemesh import keys, letters, paths, presence, render, state, sync, system, watch
from homemesh.util import canonical

ALFA, BETA, DELTA = "a" * 32, "b" * 32, "d" * 32


def real_key(directory, name):
    key = Path(directory) / f"{name}_ed25519"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    return key, keys.normalize(Path(f"{key}.pub").read_text())


def free_udp_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class LetterCase(HomeTestCase):
    name = "gamma"

    def setUp(self):
        super().setUp()
        self.beta_key, beta_public = real_key(self.tmp, "beta")
        self.beta = {**card("b", "beta", 10), "userkey": beta_public}
        self.alfa = card("a", "alfa", 20)
        with state.transaction() as st:
            state.merge(st, [self.beta], {}, via="direct")
            render.apply(st)
            self.me = st["id"]
            self.own = state.own_card(st)

    def by_beta(self, about):
        """A letter that beta writes."""
        saved = paths.identity
        paths.identity = lambda: self.beta_key
        try:
            return letters.write(BETA, about)
        finally:
            paths.identity = saved

    def intro(self, **more):
        letter = self.by_beta(self.alfa)
        return {"app": "homemesh", "v": 1, "t": "intro", "from": ALFA, "to": self.me, "n": "1", "by": BETA,
                "card": letter["card"], "sig": letter["sig"], **more}

    def peers(self):
        return state.load()["peers"]


class TakingInTest(LetterCase):
    def test_a_letter_from_a_member_brings_the_computer_in(self):
        self.assertEqual(letters.receive(self.intro(), "192.168.0.7"), ALFA)
        self.assertEqual(self.peers()[ALFA]["via"], BETA)
        self.assertIn(f"homemesh:{ALFA}", paths.authorized_keys().read_text())
        self.assertEqual(letters.receive(self.intro(), "192.168.0.7"), ALFA)  # known: just the answer

    def test_a_lost_line_for_a_known_computer_comes_back(self):
        letters.receive(self.intro(), "192.168.0.7")
        paths.authorized_keys().write_text("ssh-ed25519 AAAA mine\n")  # something else wrote the file
        self.assertEqual(letters.receive(self.intro(), "192.168.0.7"), ALFA)
        lines = paths.authorized_keys().read_text().splitlines()
        self.assertEqual(lines[0], "ssh-ed25519 AAAA mine")
        self.assertEqual(sum(f"homemesh:{ALFA}" in line for line in lines), 1)

    def test_what_is_not_taken(self):
        note = self.intro()
        odd = [({**note, "to": DELTA}, "192.168.0.7"),  # for another computer
               (note, "8.8.8.8"),  # from the internet
               ({**note, "by": DELTA}, "192.168.0.7"),  # someone this computer does not know
               ({**note, "card": {**note["card"], "name": "mallory"}}, "192.168.0.7"),  # not what beta signed
               ({**note, "card": {**note["card"], "updated": 99}}, "192.168.0.7"),
               ({**note, "from": DELTA}, "192.168.0.7"),  # someone else's card
               ({**note, "sig": "AAAA"}, "192.168.0.7"),
               ({**note, "sig": "not base64!"}, "192.168.0.7"),
               ({**note, "sig": None}, "192.168.0.7"),
               ({**note, "by": ALFA}, "192.168.0.7"),  # introducing itself
               ({**note, "by": ["x"]}, "192.168.0.7"), ({**note, "by": None}, "192.168.0.7"),
               ({**note, "card": "x"}, "192.168.0.7")]
        for packet, address in odd:
            self.assertIsNone(letters.receive(packet, address), packet)
        self.assertNotIn(ALFA, self.peers())

    def test_a_removed_computer_stays_removed(self):
        with state.transaction() as st:
            st["removed"][ALFA] = 30  # after its card (20)
        self.assertIsNone(letters.receive(self.intro(), "192.168.0.7"))
        self.assertNotIn(ALFA, self.peers())

    def test_a_newer_card_of_a_known_computer(self):
        with state.transaction() as st:
            state.merge(st, [{**self.alfa, "updated": 15, "name": "old"}], {}, via="direct")
        self.assertEqual(letters.receive(self.intro(), "100.101.102.103"), ALFA)  # Tailscale's addresses, too
        peer = self.peers()[ALFA]
        self.assertEqual((peer["name"], peer["updated"], peer["via"]), ("alfa", 20, "direct"))

    def test_a_signer_that_left_counts_no_more(self):
        note = self.intro()
        with state.transaction() as st:
            state.remove_peer(st, BETA)
        self.assertIsNone(letters.receive(note, "192.168.0.7"))


class KeepingTest(LetterCase):
    def test_letters_about_this_computer_are_kept(self):
        letter = self.by_beta(self.own)
        with state.transaction() as st:
            self.assertTrue(letters.keep(st, BETA, letter))
            self.assertFalse(letters.keep(st, BETA, letter))  # the same again
            self.assertEqual(st["letters"][BETA]["sig"], letter["sig"])
            older = self.by_beta({**self.own, "updated": self.own["updated"] - 5})
            self.assertFalse(letters.keep(st, BETA, older))
            self.assertEqual(st["letters"][BETA]["sig"], letter["sig"])

    def test_what_is_not_kept(self):
        letter = self.by_beta(self.own)
        with state.transaction() as st:
            for by, odd in ((BETA, self.by_beta(self.alfa)),  # about another computer
                            (BETA, {**letter, "card": {**letter["card"], "name": "x"}}),
                            (BETA, self.by_beta({**self.own, "hostkey": self.alfa["hostkey"]})),  # old keys
                            (DELTA, letter),  # from a stranger
                            (BETA, None), (BETA, "x"), (BETA, {"card": self.own})):
                self.assertFalse(letters.keep(st, by, odd))
            self.assertEqual(st["letters"], {})

    def test_the_likeliest_letters_are_offered_first(self):
        mine = {"card": self.own, "sig": "x"}
        with state.transaction() as st:
            for pid, via in (("d", BETA), ("e", "direct"), ("f", "e" * 32), ("g", "direct")):
                state.merge(st, [card(pid, pid * 3, 10)], {}, via=via)
            st["letters"] = {BETA: {**mine, "got": 1}, "e" * 32: {**mine, "got": 2}, DELTA: {**mine, "got": 3},
                             "g" * 32: {**mine, "got": 4, "card": self.alfa},  # not about us
                             "h" * 32: {**mine, "got": 5}}  # left the group
        st = state.load()
        # f came from e; then the directly paired ones, the newest first.
        self.assertEqual([by for by, _letter in letters.offer(st, "f" * 32)], ["e" * 32, BETA, DELTA])
        self.assertEqual([by for by, _letter in letters.offer(st, "e" * 32)], [BETA, DELTA])

    def test_learn_text(self):
        st = {"peers": {BETA: self.beta}}
        self.assertIn("same time as beta;", letters.learn_text(st, {"name": "alfa", "via": BETA}))
        self.assertIn("knows both", letters.learn_text(st, {"name": "alfa", "via": DELTA}))


class SendingTest(LetterCase):
    def setUp(self):
        super().setUp()
        os.environ["HOMEMESH_PORT"] = str(free_udp_port())
        with state.transaction() as st:
            state.merge(st, [card("d", "delta", 10)], {}, via=BETA)
            letters.keep(st, BETA, self.by_beta(state.own_card(st)))

    def answering(self, reply):
        server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        server.bind(("127.0.0.1", int(os.environ["HOMEMESH_PORT"])))
        server.settimeout(5)
        self.addCleanup(server.close)
        got = []

        def serve():
            try:
                data, where = server.recvfrom(4096)
            except OSError:
                return
            note = presence.read(data)
            got.append((note, len(data)))
            if reply:
                server.sendto(presence.pong(note, True), where)
        threading.Thread(target=serve, daemon=True).start()
        return got

    def test_the_letters_go_and_the_answer_counts(self):
        got = self.answering(reply=True)
        st = state.load()
        self.assertEqual(letters.introduce(st, DELTA, ["127.0.0.1"]), "127.0.0.1")
        note, size = got[0]
        self.assertEqual((note["t"], note["from"], note["to"], note["by"]), ("intro", self.me, DELTA, BETA))
        self.assertTrue(letters.genuine(st, BETA, note["card"], note["sig"]))
        self.assertLess(size, 1400)  # one packet, with room for VPN headers

    def test_no_answer(self):
        self.answering(reply=False)
        started = time.monotonic()
        self.assertIsNone(letters.introduce(state.load(), DELTA, ["127.0.0.1"]))
        self.assertLess(time.monotonic() - started, 2 * letters.WAIT + 1)
        started = time.monotonic()
        self.assertIsNone(letters.introduce(state.load(), DELTA, ["127.0.0.2"]))  # nobody listens
        self.assertLess(time.monotonic() - started, 0.5)

    def test_nothing_to_send(self):
        with state.transaction() as st:
            st["letters"] = {}
        self.assertIsNone(letters.introduce(state.load(), DELTA, ["127.0.0.1"]))

    def test_where_to_look(self):
        delta = {**card("d", "delta", 10), "address": "127.0.0.5",
                 "vpn": [{"addr": "127.0.0.6", "kind": "VPN"}, {"addr": "192.0.2.1", "kind": "VPN"},
                         {"addr": "::1", "kind": "VPN"}]}
        # Its address at home, and the VPN addresses this computer has a way to (IPv4: UDP below).
        self.assertEqual(letters.addresses(delta, "127.0.0.9"), ["127.0.0.9", "127.0.0.5", "127.0.0.6"])


class DeskTest(LetterCase):
    """The watcher takes letters in and answers."""

    def setUp(self):
        super().setUp()
        os.environ["HOMEMESH_ADVERTISE_ADDRESS"] = "127.0.0.1"
        os.environ["HOMEMESH_PORT"] = str(free_udp_port())
        self.watcher = watch.Watcher(check=lambda peer, me, hint: system.NOWHERE, sync_all=lambda only=None: {})
        self.addCleanup(self.close)
        self.watcher.refresh()
        self.watcher.listen()

    def close(self):
        for sock in (self.watcher.wake_in, self.watcher.wake_out, *self.watcher.sockets.values()):
            sock.close()
        self.watcher.selector.close()

    def send(self, note, seconds=5):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(sock.close)
        sock.connect(("127.0.0.1", int(os.environ["HOMEMESH_PORT"])))
        sock.setblocking(False)
        sock.send(canonical(note))
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.watcher.step(0.05)
            try:
                return presence.read(sock.recv(4096))
            except BlockingIOError:
                continue
        return None

    def test_a_letter_is_answered_and_the_computer_watched(self):
        answer = self.send(self.intro())
        self.assertEqual((answer["t"], answer["from"], answer["to"], answer["n"]), ("pong", self.me, ALFA, "1"))
        self.assertIn(ALFA, self.peers())
        self.watcher.refresh()
        self.assertIn(ALFA, self.watcher.seen)

    def test_a_bad_letter_gets_no_answer(self):
        note = self.intro()
        self.assertIsNone(self.send({**note, "card": {**note["card"], "name": "mallory"}}, seconds=1))
        self.assertNotIn(ALFA, self.peers())

    def test_a_flood_is_cut_short(self):
        desk = watch.Desk(lambda pid: None)
        desk.busy = True  # so that nothing is taken off the pile
        for _ in range(20):
            desk.offer({}, ("127.0.0.1", 1), None)
        self.assertEqual(len(desk.waiting), watch.Desk.WAITING)


class SyncTest(LetterCase):
    def setUp(self):
        super().setUp()
        self.calls = []
        saved = sync.exchange, letters.introduce, letters.addresses
        self.addCleanup(lambda: (setattr(sync, "exchange", saved[0]), setattr(letters, "introduce", saved[1]),
                                 setattr(letters, "addresses", saved[2])))
        letters.addresses = lambda peer, hint=None: ["127.0.0.9"]
        self.answers = []
        sync.exchange = lambda alias, payload: self.calls.append(payload) or self.answers.pop(0)

    def test_refused(self):
        self.assertTrue(sync.refused("miq@gamma.local: Permission denied (publickey)."))
        for other in (None, "timeout", "ssh: connect to host 10.0.0.1 port 22: Connection refused"):
            self.assertFalse(sync.refused(other))

    def test_letters_go_both_ways(self):
        self.answers = [(None, None)]
        self.assertEqual(sync.sync_all(), {BETA: None})
        letter = self.calls[0]["letter"]
        st = state.load()
        self.assertEqual(letter["card"], state.card_of(st["peers"][BETA]))
        self.assertIs(st["peers"][BETA]["knows_us"], True)

    def test_a_computer_that_refuses_our_key_gets_our_letters_first(self):
        introduced = []
        letters.introduce = lambda st, pid, where: introduced.append((pid, where)) or where[0]
        self.answers = [(None, "x@beta.local: Permission denied (publickey)."), (None, None)]
        self.assertEqual(sync.sync_all(), {BETA: None})
        self.assertEqual(introduced, [(BETA, ["127.0.0.9"])])
        self.assertIs(self.peers()[BETA]["knows_us"], True)

    def test_a_computer_that_removed_this_one_gets_no_letters(self):
        letters.introduce = lambda st, pid, where: self.fail("letters would undo the removal")
        with state.transaction() as st:
            state.note_reached(st, {BETA: system.Reach("lan", "127.0.0.9", False, gone=True)})
        self.answers = [(None, "x@beta.local: Permission denied (publickey).")]
        sync.sync_all()
        self.assertIs(self.peers()[BETA]["removed_us"], True)

    def test_and_if_that_does_not_help_it_is_noted(self):
        letters.introduce = lambda st, pid, where: None
        self.answers = [(None, "x@beta.local: Permission denied (publickey).")]
        self.assertTrue(sync.refused(sync.sync_all()[BETA]))
        self.assertIs(self.peers()[BETA]["knows_us"], False)
        self.answers = [(None, "timeout")]  # off: says nothing about it
        sync.sync_all()
        self.assertIs(self.peers()[BETA]["knows_us"], False)

    def test_the_far_end_writes_a_letter_and_keeps_ours(self):
        payload = {"from": self.beta, "peers": [], "removed": {}, "letter": self.by_beta(self.own)}
        out = io.StringIO()
        sync.serve(io.BytesIO(json.dumps(payload).encode()), out)
        answer = json.loads(out.getvalue().split(sync.MARK, 1)[1])
        st = state.load()
        self.assertIn(BETA, st["letters"])
        self.assertIs(st["peers"][BETA]["knows_us"], True)
        self.assertEqual(answer["letter"]["card"], state.card_of(st["peers"][BETA]))
        self.assertTrue(letters.genuine({"peers": {self.me: self.own}}, self.me, answer["letter"]["card"],
                                        answer["letter"]["sig"]))

    def test_an_odd_sender_is_answered_all_the_same(self):
        out = io.StringIO()
        sync.serve(io.BytesIO(json.dumps({"from": {"id": ["x"]}, "letter": "x"}).encode()), out)
        self.assertNotIn("letter", json.loads(out.getvalue().split(sync.MARK, 1)[1]))

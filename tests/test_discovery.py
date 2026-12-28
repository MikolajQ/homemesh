import socket
import time
import unittest
from unittest import mock

from support import ROOT  # noqa: F401  (puts the checkout on sys.path)

from homemesh import discovery
from homemesh.discovery import Discovery


def free_udp_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class DiscoveryTest(unittest.TestCase):
    def test_two_computers_find_each_other_and_forget(self):
        port_a, port_b = free_udp_port(), free_udp_port()
        info_a = {"id": "a" * 32, "name": "alfa", "user": "ania", "port": 41753, "ready": True}
        info_b = {"id": "b" * 32, "name": "beta", "user": "ania", "port": 41754, "ready": False}
        a = Discovery(lambda: info_a, port=port_a, targets=[("127.0.0.1", port_b)])
        b = Discovery(lambda: info_b, port=port_b, targets=[("127.0.0.1", port_a)])
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not (a.nearby() and b.nearby()):
                time.sleep(0.1)
            self.assertEqual([(e["name"], e["ready"], e["port"]) for e in a.nearby()],
                             [("beta", False, 41754)])
            self.assertEqual([e["name"] for e in b.nearby()], ["alfa"])
            self.assertEqual(a.nearby()[0]["ip"], "127.0.0.1")
        finally:
            a.close()
            b.close()

    def test_garbage_is_ignored(self):
        port = free_udp_port()
        disc = Discovery(lambda: {"id": "a" * 32, "name": "alfa", "user": "x", "port": 1, "ready": True},
                         port=port, targets=[("127.0.0.1", 9)])
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                for junk in (b"hello", b"{}", b'{"app":"homemesh","id":"zz","name":"x","port":1}',
                             b'{"app":"homemesh","t":"announce","id":"' + b"c" * 32 + b'","name":"Bad Name","port":1}'):
                    sock.sendto(junk, ("127.0.0.1", port))
            time.sleep(0.3)
            self.assertEqual(disc.nearby(), [])
        finally:
            disc.close()


class SearchTest(unittest.TestCase):
    """Searching for a while, then only answering those that search."""

    def setUp(self):
        for name, value in (("INTERVAL", 0.1), ("EXPIRE", 0.6)):
            patch = mock.patch.object(discovery, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.sent = {}

    def computer(self, letter, port, to, **kwargs):
        info = {"id": letter * 32, "name": "pc-" + letter, "user": "ania", "port": 41753, "ready": True}
        disc = Discovery(lambda: info, port=port, targets=[("127.0.0.1", to)], **kwargs)
        self.addCleanup(disc.close)
        self.sent[letter] = []
        send = disc.send
        disc.send = lambda kind, wanted=True: (self.sent[letter].append((kind, wanted)), send(kind, wanted))
        return disc

    def wait(self, condition, seconds=5):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if condition():
                return True
            time.sleep(0.02)
        return False

    def quiet(self, letter, seconds=0.5):
        before = len(self.sent[letter])
        time.sleep(seconds)
        return len(self.sent[letter]) == before

    def test_the_search_ends_and_says_so(self):
        changes = []
        a = self.computer("a", free_udp_port(), 9, seconds=0.3, on_change=lambda: changes.append(a.searching))
        self.assertTrue(a.searching)
        self.assertTrue(self.wait(lambda: changes == [False]))
        self.assertTrue(self.wait(lambda: self.quiet("a"), 3))
        a.search(0.3)
        self.assertTrue(a.searching)
        self.assertTrue(self.wait(lambda: not self.quiet("a", 0.1)))

    def test_a_paired_computer_that_does_not_search_answers_one_that_does(self):
        port_a, port_b = free_udp_port(), free_udp_port()
        a = self.computer("a", port_a, port_b, seconds=0, known=lambda: {"b" * 32})
        self.assertTrue(self.wait(lambda: self.quiet("a"), 3))
        b = self.computer("b", port_b, port_a, seconds=1.5, known=lambda: {"a" * 32})
        self.assertTrue(self.wait(b.nearby, 1))
        time.sleep(1)  # longer than EXPIRE
        self.assertTrue(b.nearby())
        # Both only answer now, and do not keep each other going.
        self.assertTrue(self.wait(lambda: self.quiet("a") and self.quiet("b"), 6))
        self.assertEqual((a.nearby(), b.nearby()), ([], []))

    def test_computers_not_paired_yet_stay_listed_after_the_search(self):
        port_a, port_b = free_udp_port(), free_udp_port()
        a = self.computer("a", port_a, port_b, seconds=0)
        self.assertTrue(self.wait(lambda: self.quiet("a"), 3))
        b = self.computer("b", port_b, port_a, seconds=0.2)
        self.assertTrue(self.wait(lambda: a.nearby() and b.nearby(), 1))
        time.sleep(1.5)
        self.assertFalse(b.searching)
        self.assertTrue(a.nearby() and b.nearby())
        b.close()
        self.assertTrue(self.wait(lambda: not a.nearby()))
        self.assertTrue(self.wait(lambda: self.quiet("a"), 3))

    def test_an_older_homemesh_is_answered_for_as_long_as_it_is_heard(self):
        port = free_udp_port()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as old:
            old.bind(("127.0.0.1", 0))
            old.settimeout(2)
            self.computer("a", port, old.getsockname()[1], seconds=0, known=lambda: {"b" * 32})
            self.assertTrue(self.wait(lambda: self.quiet("a"), 3))
            note = b'{"app":"homemesh","v":1,"t":"announce","id":"' + b"b" * 32 + \
                   b'","name":"beta","user":"x","port":1,"ready":true}'
            before = len(self.sent["a"])
            for _n in range(10):
                old.sendto(note, ("127.0.0.1", port))
                time.sleep(0.1)
            self.assertGreater(len(self.sent["a"]) - before, 5)
            self.assertTrue(self.wait(lambda: self.quiet("a"), 3))


if __name__ == "__main__":
    unittest.main()

"""Messages: what message-serve takes, what the sender hears back."""

import io
import json
import sys
from unittest import mock

from support import HomeTestCase, card

from homemesh import message, remote, state, system


class ServeTest(HomeTestCase):
    def serve(self, request, desktop_env={"HOME": "/h", "WAYLAND_DISPLAY": "wayland-0"}, shown=True):
        out = io.BytesIO()
        with mock.patch("homemesh.desktop.find", return_value=desktop_env), \
                mock.patch("homemesh.message._show", return_value=shown) as show, \
                mock.patch("homemesh.desktop.session_bus", return_value=None):
            code = message.serve(io.BytesIO(json.dumps(request).encode() + b"\n"), out)
        line = out.getvalue().decode()
        self.assertTrue(line.startswith(message.MARK))
        return code, json.loads(line[len(message.MARK):]), show

    def test_shows_it_with_a_known_sender(self):
        with state.transaction() as st:
            state.merge(st, [card("b", "beta", 10)], {}, via="direct")
        code, answer, show = self.serve({"text": " Obiad! ", "seconds": 30, "from": "beta"})
        self.assertEqual((code, answer), (0, {"shown": True, "locked": False}))
        command, env, text = show.call_args[0]
        self.assertEqual(command[-3:], ["--seconds", "30", "--from=beta"])
        self.assertEqual(text, "Obiad!")

    def test_an_unknown_sender_is_left_out(self):
        _code, _answer, show = self.serve({"text": "Hej", "seconds": 5, "from": "obcy"})
        self.assertNotIn("--from", show.call_args[0][0])

    def test_refuses_what_is_not_a_message(self):
        for request in ({"text": "", "seconds": 5}, {"text": "x" * (message.LIMIT + 1), "seconds": 5},
                        {"text": "a", "seconds": -1}, {"text": "a", "seconds": True}, {"text": 5}):
            code, answer, show = self.serve(request)
            self.assertEqual((code, answer), (1, {"error": "bad"}), request)
            show.assert_not_called()

    def test_nobody_logged_in(self):
        code, answer, _show = self.serve({"text": "a", "seconds": 5}, desktop_env=None)
        self.assertEqual((code, answer), (1, {"error": "no-desktop"}))

    def test_the_window_did_not_come_up(self):
        code, answer, _show = self.serve({"text": "a", "seconds": 5}, shown=False)
        self.assertEqual((code, answer), (1, {"error": "start"}))


class SendTest(HomeTestCase):
    peer = dict(card("b", "beta", 10), version="0.8.3")

    def send(self, script):
        """send() against a stand-in for `ssh … homemesh message-serve`."""
        with mock.patch("homemesh.remote.command", return_value=[sys.executable, "-c", script]):
            return message.send("beta.local", self.peer, "Hej", 10, "alfa")

    def test_shown_after_whatever_a_login_script_printed(self):
        script = ("import sys,json; r=json.loads(sys.stdin.readline()); assert r=={'text':'Hej','seconds':10,"
                  "'from':'alfa'}, r; print('Witaj w fish!'); print('HOMEMESH-MESSAGE ' + json.dumps("
                  "{'shown': True, 'locked': True}))")
        self.assertEqual(self.send(script), (True, True))

    def test_explains_what_went_wrong(self):
        older = "import sys; sys.stderr.write(\"homemesh: error: argument COMMAND: invalid choice: 'message-serve'\\n\"); sys.exit(2)"
        self.assertEqual(self.send(older), (False, remote.older_text(self.peer)))
        gate = "import sys; sys.stderr.write('HomeMesh: this computer shares only chosen folders, over SFTP.\\n'); sys.exit(126)"
        self.assertIn("older HomeMesh (0.8.3)", self.send(gate)[1])
        down = "import sys; sys.stderr.write('ssh: connect to host beta.local port 22: No route to host\\n'); sys.exit(255)"
        self.assertIn("not reachable: ssh: connect to host", self.send(down)[1])
        nobody = "print('HOMEMESH-MESSAGE {\"error\": \"no-desktop\"}')"
        self.assertEqual(self.send(nobody), (False, "Nobody is logged in to a desktop on beta."))

    REFUSED = "import sys; sys.stderr.write('ania@beta.local: Permission denied (publickey).\\n'); sys.exit(255)"
    SHOWN = "print('HOMEMESH-MESSAGE {\"shown\": true}')"

    def refused(self, scripts, reach, introduced=None):
        """send() to a peer that refuses our key: what came of it, who got our letters, what is noted."""
        with state.transaction() as st:
            state.merge(st, [self.peer], {}, via="direct")
        sent = []
        with mock.patch("homemesh.remote.command", side_effect=[[sys.executable, "-c", s] for s in scripts]), \
                mock.patch("homemesh.system.reach", return_value=reach), \
                mock.patch("homemesh.letters.addresses", return_value=["192.0.2.1"]), \
                mock.patch("homemesh.letters.introduce",
                           side_effect=lambda st, pid, where: sent.append(pid) or introduced):
            return message.send("beta.local", self.peer, "Hej", 10), sent, state.load()["peers"]["b" * 32]

    def test_a_refused_key_gets_our_letters_and_another_try(self):
        silent = system.Reach("vpn", "192.0.2.1", False)
        result, sent, peer = self.refused([self.REFUSED, self.SHOWN], silent, "192.0.2.1")
        self.assertEqual((result, sent, peer["knows_us"]), ((True, False), ["b" * 32], True))

    def test_a_refused_key_is_not_called_unreachable(self):
        silent = system.Reach("vpn", "192.0.2.1", False)
        (ok, why), sent, peer = self.refused([self.REFUSED], silent)
        self.assertEqual((ok, sent, peer["knows_us"]), (False, ["b" * 32], False))
        self.assertTrue(why.startswith("beta is on, but did not accept this computer's key."), why)
        self.assertIn("if alfa is not in its list", why)

    def test_it_knows_this_computer_and_refuses_all_the_same(self):
        answers = system.Reach("vpn", "192.0.2.1", True)
        (ok, why), _sent, peer = self.refused([self.REFUSED, self.REFUSED], answers, "192.0.2.1")
        self.assertEqual((ok, peer["knows_us"]), (False, True))
        self.assertIn("knows this computer, but its SSH server did not accept", why)

    def test_this_computer_was_removed_there(self):
        gone = system.Reach("vpn", "192.0.2.1", False, gone=True)
        (ok, why), sent, peer = self.refused([self.REFUSED], gone, "192.0.2.1")
        self.assertEqual((ok, sent, peer["removed_us"]), (False, [], True))  # letters must not undo it
        self.assertIn("was removed from the group", why)

    def test_a_refusal_of_a_program_there_is_not_ours(self):
        with mock.patch("homemesh.remote.system.reach", side_effect=AssertionError("not asked for")):
            self.assertIn("Permission denied", self.send(self.REFUSED.replace("255", "1"))[1])

    def test_supported_from_the_card(self):
        self.assertFalse(remote.supported(self.peer))
        self.assertTrue(remote.supported(dict(self.peer, screen=False)))

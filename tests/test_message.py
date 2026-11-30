"""Messages: what message-serve takes, what the sender hears back."""

import io
import json
import sys
from unittest import mock

from support import HomeTestCase, card

from homemesh import message, remote, state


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
        self.assertEqual(command[-4:], ["--seconds", "30", "--from", "beta"])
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

    def test_supported_from_the_card(self):
        self.assertFalse(remote.supported(self.peer))
        self.assertTrue(remote.supported(dict(self.peer, screen=False)))

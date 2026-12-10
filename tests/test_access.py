"""Names given to paired computers here, and what each of them may do here."""

import io
import json
import os
import shutil
import subprocess
import sys
import time
import xml.dom.minidom
from unittest import mock

from support import ROOT, HomeTestCase, card
from test_render import KDE_FILE

from homemesh import cli, message, paths, render, screen, share, state, sync, terminal

B, C = "b" * 32, "c" * 32


class Group(HomeTestCase):
    def group(self, *cards):
        with state.transaction() as st:
            for c in cards:
                state.merge(st, [c], {}, via="direct")
            render.apply(st)
        return state.load()

    def change(self, function):
        with state.transaction() as st:
            result = function(st)
            render.apply(st)
        return result


class NameTest(Group):
    def test_a_name_of_our_own_is_shown_and_found(self):
        self.group(card("b", "beta", 10))
        self.change(lambda st: state.set_label(st, B, "  Laptop \t Ani "))
        st = state.load()
        self.assertEqual(state.shown(st["peers"][B]), "Laptop Ani")
        self.assertEqual(state.find_peer(st, "laptop ani")[0], B)
        self.assertEqual(state.find_peer(st, "beta.local")[0], B)  # its own name still works
        # It stays when the computer sends a newer card, and is a name of this computer only.
        self.group(card("b", "beta", 20))
        st = state.load()
        self.assertEqual(state.shown(st["peers"][B]), "Laptop Ani")
        self.assertNotIn("label", state.view(st)["peers"][0])
        # Empty, or its own name: back to that.
        for text in ("", "beta", "   "):
            self.change(lambda st: state.set_label(st, B, "Inna"))
            self.change(lambda st, text=text: state.set_label(st, B, text))
            self.assertNotIn("label", state.load()["peers"][B], text)

    def test_what_a_name_may_be(self):
        self.assertEqual(state.clean_label("Mama & tata „<b>”"), "Mama & tata „<b>”")
        self.assertEqual(state.clean_label("(off) (off) laptop"), "laptop")  # it would read as the mark
        self.assertEqual(state.clean_label("dwa\nwiersze"), "dwa wiersze")
        for bad in ("x" * (state.LABEL_MAX + 1), "a\x00b", "a\x1bb", None):
            with self.assertRaises(ValueError, msg=bad):
                state.clean_label(bad)

    def test_the_bookmarks_take_the_new_name(self):
        paths.gtk_bookmarks().parent.mkdir(parents=True)
        paths.gtk_bookmarks().write_text("")
        paths.kde_places().parent.mkdir(parents=True)
        paths.kde_places().write_text(KDE_FILE)
        self.group(card("b", "beta", 10))

        def gtk():
            return paths.gtk_bookmarks().read_text().splitlines()

        def rename(text, marks=None):
            with state.transaction() as st:
                state.set_label(st, B, text)
                render.apply(st, relabel={B})
                if marks:
                    render.bookmarks(st, marks)
        rename("Mama & tata")
        self.assertEqual(gtk(), ["sftp://beta.local/home/ania Mama & tata"])
        kde = paths.kde_places().read_text()
        xml.dom.minidom.parseString(kde.encode())
        self.assertIn("<title>Mama &amp; tata</title>", kde)
        # Off, then renamed: the mark stays in front of the new name.
        with state.transaction() as st:
            render.bookmarks(st, {B: True})
        rename("Pracownia")
        self.assertEqual(gtk(), ["sftp://beta.local/home/ania (off) Pracownia"])
        self.assertIn("<title>(off) Pracownia</title>", paths.kde_places().read_text())
        # A name the person gives in the file manager stays, until the next rename here.
        paths.gtk_bookmarks().write_text("sftp://beta.local/home/ania (off) Moja nazwa\n")
        self.change(lambda st: None)
        self.assertEqual(gtk(), ["sftp://beta.local/home/ania (off) Moja nazwa"])
        rename("", {B: False})
        self.assertEqual(gtk(), ["sftp://beta.local/home/ania beta"])
        self.assertIn("<title>beta</title>", paths.kde_places().read_text())

    def test_messages_and_the_screen_name_the_sender_as_we_call_it(self):
        self.group(card("b", "beta", 10), card("c", "gamma", 10))
        self.change(lambda st: state.set_label(st, B, "-Laptop Ani"))
        st = state.load()
        self.assertEqual(message.sender_name(st, "beta"), "-Laptop Ani")
        self.assertEqual(message.sender_name(st, "gamma"), "gamma")
        self.assertIsNone(message.sender_name(st, "obcy"))
        self.assertIsNone(message.sender_name(st, "Laptop Ani"))  # only a computer's own name
        # Where the gate knows whose key it is, that one, whatever it says.
        self.assertEqual(message.sender_name(st, "gamma", caller=B), "-Laptop Ani")
        with mock.patch("homemesh.desktop.find", return_value={"HOME": str(self.home)}), \
                mock.patch("homemesh.message._show", return_value=True) as show, \
                mock.patch("homemesh.desktop.session_bus", return_value=None):
            message.serve(io.BytesIO(b'{"text": "Obiad", "seconds": 5, "from": "beta"}\n'), io.BytesIO())
        self.assertEqual(show.call_args[0][0][-1], "--from=-Laptop Ani")  # not an option of its own


class AccessTest(Group):
    def test_commands_go_with_files(self):
        self.group(card("b", "beta", 10))
        self.assertFalse(share.restricted(state.load()["peers"][B]))
        self.change(lambda st: state.set_may(st, B, {"files": False, "shell": True}))
        peer = state.load()["peers"][B]
        self.assertEqual(peer["may"], {"files": False, "shell": False})
        self.assertTrue(share.restricted(peer))
        self.assertEqual(share.grants(share.default(), peer),
                         {"files": False, "shell": False, "screen": True, "message": True})
        # Everything allowed again: nothing stored.
        self.change(lambda st: state.set_may(st, B, dict.fromkeys(state.KINDS, True)))
        self.assertNotIn("may", state.load()["peers"][B])

    def test_what_everyone_may_not_no_one_may(self):
        peer = {"may": {"message": False}}
        shared = dict(share.default(), shell=False, screen=False)
        self.assertEqual(share.grants(shared, peer), {"files": True, "shell": False, "screen": False,
                                                       "message": False})
        folders = {"mode": "folders", "folders": [], "shell": True, "screen": True}
        self.assertFalse(share.grants(folders, {})["shell"])

    def test_keys_of_computers_allowed_less_go_through_the_gate_with_their_id(self):
        self.group(card("b", "beta", 10), card("c", "gamma", 10))

        def lines():
            return {line.split(" homemesh:")[1][:32]: line for line in
                    paths.authorized_keys().read_text().splitlines()}
        self.assertNotIn("command=", lines()[B])
        self.change(lambda st: state.set_may(st, B, {"screen": False}))
        self.assertIn(f',restrict,pty,command="{share.gate_command()} {B}" ', lines()[B])
        self.assertNotIn("command=", lines()[C])  # the others as before
        self.change(lambda st: state.set_may(st, B, {"shell": False}))
        self.assertIn(f',restrict,command="{share.gate_command()} {B}" ', lines()[B])
        # Commands off for everyone: the others through the gate without an id, as before 0.13.
        self.change(lambda st: st.update(share=dict(share.default(), shell=False)))
        self.assertIn(f',restrict,command="{share.gate_command()}" ', lines()[C])
        self.assertIn(f',restrict,command="{share.gate_command()} {B}" ', lines()[B])

    def test_what_is_allowed_less_is_said_for_people(self):
        self.group(card("b", "beta", 10), card("c", "gamma", 10))
        self.assertEqual(share.limits_text(state.load()), "")
        self.change(lambda st: (state.set_may(st, B, {"files": False, "message": False}),
                                state.set_label(st, B, "Ania")))
        self.assertEqual(share.limits_text(state.load()), "Ania: no files, no terminal, no messages")
        # What nobody may anyway goes without saying.
        self.change(lambda st: st.update(share=dict(share.default(), shell=False)))
        self.assertEqual(share.limits_text(state.load()), "Ania: no files, no messages")


class GateTest(Group):
    """The gate with the id of whose key it is, as sshd runs it."""

    def gate(self, command, pid=B, data=""):
        env = dict(os.environ, PYTHONPATH=str(ROOT), SSH_ORIGINAL_COMMAND=command,
                   HOMEMESH_DESKTOP_RUNTIME="/nonexistent")
        return subprocess.run([sys.executable, "-m", "homemesh", "gate", *([pid] if pid else [])], env=env,
                              input=data, capture_output=True, text=True, timeout=30)

    def test_each_thing_on_its_own(self):
        self.group(card("b", "beta", 10))
        self.change(lambda st: state.set_may(st, B, {"screen": False}))
        # Commands are still allowed: through the account's shell, as sshd would.
        done = self.gate("echo przez powłokę")  # any shell: fish too
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "przez powłokę"), done.stderr)
        done = self.gate("homemesh screen-serve", data="{}\n")
        self.assertIn(screen.MARK.decode() + '{"error": "refused"}', done.stdout)
        self.assertEqual(done.returncode, share.REFUSED)
        # Messages go through (and find no desktop here).
        done = self.gate("homemesh message-serve", data='{"text": "a", "seconds": 5}\n')
        self.assertIn(message.MARK + '{"error": "no-desktop"}', done.stdout)

        self.change(lambda st: state.set_may(st, B, {"screen": True, "files": False, "message": False}))
        for command in ("echo hej", "/usr/lib/ssh/sftp-server", "internal-sftp"):
            done = self.gate(command)
            self.assertEqual(done.returncode, share.REFUSED, command)
            self.assertNotIn("hej", done.stdout)
            self.assertIn("HomeMesh: ", done.stderr, command)
        done = self.gate("homemesh message-serve", data='{"text": "a", "seconds": 5}\n')
        self.assertIn(message.MARK + '{"error": "refused"}', done.stdout)
        # Syncing always goes through, and says what that computer may do here.
        request = {"from": card("b", "beta", 10), "peers": [], "removed": {}}
        done = self.gate("homemesh sync-serve", data=json.dumps(request))
        answer = json.loads(done.stdout.split(sync.MARK, 1)[1])
        self.assertEqual(answer["grants"], {"files": False, "shell": False, "screen": True, "message": False})

    def test_a_computer_no_longer_in_the_group_may_nothing(self):
        self.group(card("b", "beta", 10))
        for command in ("echo hej", "internal-sftp"):
            self.assertEqual(self.gate(command, pid=C).returncode, share.REFUSED, command)
        done = self.gate("homemesh message-serve", pid=C, data='{"text": "a", "seconds": 5}\n')
        self.assertIn('{"error": "refused"}', done.stdout)

    def test_sessions_carry_whose_they_are(self):
        """On the command line: sftp-server does not let the account read its environment."""
        sleep = shutil.which("sleep")
        child = subprocess.Popen([share.marked("sleep", B), "30"], executable=sleep)
        plain = subprocess.Popen([share.marked("sleep", None), "30"], executable=sleep)
        try:
            time.sleep(0.1)
            self.assertEqual(share._peer_of(str(child.pid)), B)
            self.assertIsNone(share._peer_of(str(plain.pid)))
        finally:
            for process in (child, plain):
                process.kill()
                process.wait()


class GrantsTest(Group):
    """Each side of a sync tells the other what it lets it do."""

    def serve(self, request, caller=None):
        out = io.StringIO()
        sync.serve(io.BytesIO(json.dumps(request).encode()), out, caller=caller)
        return json.loads(out.getvalue().split(sync.MARK, 1)[1])

    def test_both_ways(self):
        paths.gtk_bookmarks().parent.mkdir(parents=True)
        paths.gtk_bookmarks().write_text("")
        self.group(card("b", "beta", 10))
        self.change(lambda st: state.set_may(st, B, {"message": False}))
        grants = {"files": False, "shell": False, "screen": True, "message": True}
        answer = self.serve({"from": card("b", "beta", 10), "grants": grants})
        self.assertEqual(answer["grants"], {"files": True, "shell": True, "screen": True, "message": False})
        peer = state.load()["peers"][B]
        self.assertEqual(peer["lets_us"], grants)
        # No files there for us: no bookmark, no Open, no terminal, no mounting at login.
        self.assertEqual(paths.gtk_bookmarks().read_text(), "")
        self.assertFalse(terminal.offered(peer))
        self.assertTrue(state.lets_us(peer, "screen"))
        # It shares its files again: the bookmark comes back.
        self.serve({"from": card("b", "beta", 10), "grants": dict(grants, files=True)})
        self.assertEqual(paths.gtk_bookmarks().read_text(), "sftp://beta.local/home/ania beta\n")

    def test_only_whose_key_it_is_tells_what_it_grants(self):
        self.group(card("b", "beta", 10), card("c", "gamma", 10))
        grants = dict.fromkeys(state.KINDS, False)
        answer = self.serve({"from": card("b", "beta", 10), "grants": grants}, caller=C)
        self.assertNotIn("lets_us", state.load()["peers"][B])
        self.assertEqual(answer["grants"], dict.fromkeys(state.KINDS, True))  # what gamma may
        # Half an answer, or none (before 0.13): nothing changes, the card decides.
        self.serve({"from": card("b", "beta", 10), "grants": {"files": False}})
        self.serve({"from": card("b", "beta", 10)})
        self.assertNotIn("lets_us", state.load()["peers"][B])
        self.assertTrue(state.lets_us(state.load()["peers"][B], "files"))

    def test_the_asking_side_takes_the_answer(self):
        self.group(card("b", "beta", 10))
        self.change(lambda st: state.set_may(st, B, {"screen": False}))
        sent = {}

        def exchange(alias, payload, timeout=40):
            sent.update(payload)
            return {"from": card("b", "beta", 10), "peers": [], "removed": {},
                    "grants": {"files": True, "shell": False, "screen": True, "message": False}}, None
        with mock.patch("homemesh.sync.exchange", side_effect=exchange):
            self.assertEqual(sync.sync_all(rounds=1), {B: None})
        self.assertEqual(sent["grants"], {"files": True, "shell": True, "screen": False, "message": True})
        self.assertEqual(state.load()["peers"][B]["lets_us"],
                         {"files": True, "shell": False, "screen": True, "message": False})


class CommandLineTest(Group):
    def run_cli(self, *argv):
        out = io.StringIO()
        # Never the real end_connections(): it would end this machine's own SFTP sessions.
        with mock.patch("sys.stdout", out), mock.patch("homemesh.sync.sync_all", return_value={B: None}), \
                mock.patch("homemesh.share.end_connections", return_value=0) as ended:
            code = cli.main(list(argv))
        self.ended = ended.call_args_list
        return code, out.getvalue()

    def test_nickname_and_access(self):
        self.group(card("b", "beta", 10))
        self.assertEqual(self.run_cli("nickname", "beta"), (0, "beta has no other name here.\n"))
        code, text = self.run_cli("nickname", "beta", "Laptop", "Ani")
        self.assertEqual(code, 0)
        self.assertIn("“Laptop Ani”", text)
        code, text = self.run_cli("access", "Laptop Ani", "terminal", "off")
        self.assertEqual(code, 0)
        self.assertIn("✗ terminal", text)
        self.assertIn("✓ files", text)
        self.assertEqual(state.load()["peers"][B]["may"], {"shell": False})
        self.assertEqual(self.ended, [mock.call(B)])  # its open folders close now
        # Commands on again bring files with them.
        self.run_cli("access", "beta", "files", "off")
        self.run_cli("access", "beta", "terminal", "on")
        self.assertNotIn("may", state.load()["peers"][B])
        code, text = self.run_cli("nickname", "beta", "--reset")
        self.assertEqual((code, text), (0, "beta goes by its own name again.\n"))

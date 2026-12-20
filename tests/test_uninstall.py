"""The questions before the package is removed, and what follows from the answers."""

import os
import pty
import pwd
import subprocess
import sys
import unittest
from unittest import mock

from support import ROOT

from homemesh import uninstall

ME = pwd.getpwuid(os.getuid())


class QuestionsTest(unittest.TestCase):
    """Terminal on a real pseudo-terminal, this test in its foreground."""

    def answer(self, typed, default, wait=5):
        """What yes() makes of `typed` (None: nobody answers)."""
        script = ("import sys; from homemesh import uninstall; uninstall.ANSWER_WAIT = float(sys.argv[2]); "
                  "t = uninstall.Terminal(); print('RESULT', t.fd is not None, t.yes('Really?', sys.argv[1] == 'True'))")
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(ROOT)
            os.execvp(sys.executable, [sys.executable, "-c", script, str(default), str(wait)])
        seen = b""
        while True:
            try:
                data = os.read(fd, 1024)
            except OSError:
                break
            if not data:
                break
            before, seen = seen, seen + data
            if typed is not None and b"N] " in seen.replace(b"n]", b"N]") and \
                    b"N] " not in before.replace(b"n]", b"N]"):
                os.write(fd, typed)
        os.close(fd)
        self.assertEqual(os.waitpid(pid, 0)[1], 0, seen)
        result = seen.decode().split("RESULT ")[1].split()
        self.assertEqual(result[0], "True")
        return result[1] == "True"

    def test_answers(self):
        for typed, default, expected in ((b"y\n", False, True), (b"Tak\n", False, True), (b"n\n", True, False),
                                         (b"\n", True, True), (b"\n", False, False), (b"?\n", False, False)):
            with self.subTest(typed=typed, default=default):
                self.assertEqual(self.answer(typed, default), expected)

    def test_nobody_answers(self):
        self.assertTrue(self.answer(None, True, wait=0.2))
        self.assertFalse(self.answer(None, False, wait=0.2))

    def test_no_terminal(self):
        done = subprocess.run([sys.executable, "-c", "from homemesh import uninstall; t = uninstall.Terminal(); "
                               "print(t.fd, t.yes('?', True), t.yes('?', False))"], cwd=ROOT, text=True,
                              capture_output=True, start_new_session=True, timeout=20)
        self.assertEqual(done.stdout.split(), ["None", "True", "False"], done.stderr)

    def test_noconfirm(self):
        for extra, expected in ((["--noconfirm"], True), ([], False)):
            manager = subprocess.Popen(["sh", "-c", "read x", "pacman", "-R", "homemesh", *extra],
                                       stdin=subprocess.PIPE)
            try:
                self.assertEqual(uninstall.noconfirm(str(manager.pid)), expected)
            finally:
                manager.communicate(b"\n")
        self.assertFalse(uninstall.noconfirm(None))


class RemovalTest(unittest.TestCase):
    """Who gets asked what, and in which order things are undone."""

    def removal(self, answers=(), users=(ME,), saved=None, backend="Running", reset_error=None, dropin=False):
        done, questions, answers = [], [], list(answers)

        def yes(_terminal, question, default):
            questions.append(question)
            return answers.pop(0) if answers else default

        with mock.patch.object(uninstall.os, "geteuid", return_value=0), \
                mock.patch.object(uninstall, "people", return_value=list(users)), \
                mock.patch.object(uninstall, "helper_state",
                                  return_value={"users": [ME.pw_name]} if saved is None else saved), \
                mock.patch.object(uninstall.paths, "SSHD_DROPIN", mock.Mock(exists=lambda: dropin)), \
                mock.patch.object(uninstall.tailscale, "backend_state", return_value=backend), \
                mock.patch.object(uninstall.Terminal, "yes", yes), \
                mock.patch.object(uninstall, "reset",
                                  side_effect=lambda user: done.append("reset " + user.pw_name) or reset_error), \
                mock.patch.object(uninstall, "run_helper", side_effect=lambda *args: done.append(" ".join(args))), \
                mock.patch("builtins.print"):
            self.assertEqual(uninstall.run(), 0)
        return done, len(questions)

    def test_defaults_undo_everything_but_tailscale(self):
        self.assertEqual(self.removal(), ([f"reset {ME.pw_name}", "disable --all"], 2))

    def test_tailscale_goes_last(self):
        self.assertEqual(self.removal([True, True]),
                         ([f"reset {ME.pw_name}", "disable --all", "tailscale-remove --keep-package"], 2))

    def test_no_keeps_everything(self):
        self.assertEqual(self.removal([False]), ([], 1))

    def test_no_question_about_a_tailscale_that_is_not_logged_in(self):
        for backend in ("missing", "down", "NeedsLogin"):
            self.assertEqual(self.removal(backend=backend)[1], 1)

    def test_never_set_up(self):
        self.assertEqual(self.removal(users=(), saved={}), ([], 0))

    def test_only_tailscale_set_up(self):
        self.assertEqual(self.removal([True], users=(), saved={"tailscale": {"how": "package"}}),
                         (["tailscale-remove --keep-package"], 1))

    def test_sharing_is_undone_even_when_leaving_the_group_fails(self):
        self.assertEqual(self.removal(reset_error="no answer")[0], [f"reset {ME.pw_name}", "disable --all"])

    def test_sharing_without_the_notes_about_it(self):
        self.assertEqual(self.removal(users=(), saved={}, dropin=True)[0], ["disable --all"])


if __name__ == "__main__":
    unittest.main()

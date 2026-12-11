"""Which terminal opens, and how it is told to run ssh."""

import fcntl
import os
import pty
import select
import shlex
import struct
import subprocess
import sys
import termios
import threading
import time
import unittest

from support import ROOT, HomeTestCase, card

from homemesh import paths, share, state, terminal


class TerminalTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        os.environ["PATH"] = str(self.bin)
        os.environ["XDG_CONFIG_HOME"] = str(self.tmp / "config")
        for key in ("TERMINAL", "XDG_CURRENT_DESKTOP"):
            os.environ.pop(key, None)

    def install(self, *names):
        for name in names:
            program = self.bin / name
            program.write_text("#!/bin/sh\n")
            program.chmod(0o755)

    def test_nothing_installed(self):
        self.assertIsNone(terminal.find())
        self.assertIsNone(terminal.command_line("beta.local", "b" * 32))

    def test_the_users_choice_comes_first(self):
        self.install("xterm", "konsole", "kgx", "xdg-terminal-exec")
        os.environ["XDG_CURRENT_DESKTOP"] = "GNOME"
        self.assertEqual(terminal.find(), ["xdg-terminal-exec"])
        (self.bin / "xdg-terminal-exec").unlink()
        self.assertEqual(terminal.find(), ["kgx"])
        os.environ["TERMINAL"] = "xterm -fa Mono"
        self.assertEqual(terminal.find(), ["xterm", "-fa", "Mono"])

    def test_plasma_setting(self):
        self.install("konsole", "kitty")
        os.environ["XDG_CURRENT_DESKTOP"] = "KDE"
        config = self.tmp / "config"
        config.mkdir()
        (config / "kdeglobals").write_text("[General]\nTerminalApplication=kitty\n"
                                           "[KDE]\nTerminalApplication=xterm\n")
        self.assertEqual(terminal.find(), ["kitty"])
        (config / "kdeglobals").write_text("[General]\nColorScheme=BreezeDark\n")
        self.assertEqual(terminal.find(), ["konsole"])

    def test_each_terminal_gets_the_command_its_way(self):
        command = ["sh", "-c", "echo 'a b'"]
        self.assertEqual(terminal.wrap(["gnome-terminal"], command), ["gnome-terminal", "--", *command])
        self.assertEqual(terminal.wrap(["konsole"], command),
                         ["konsole", "-p", "LocalTabTitleFormat=%w", "-e", *command])
        self.assertEqual(terminal.wrap(["xfce4-terminal"], command), ["xfce4-terminal", "-x", *command])
        self.assertEqual(terminal.wrap(["kitty"], command), ["kitty", *command])
        self.assertEqual(terminal.wrap(["/usr/bin/wezterm"], command),
                         ["/usr/bin/wezterm", "start", "--", *command])
        self.assertEqual(terminal.wrap(["tilix"], command), ["tilix", "-e", shlex.join(command)])
        self.assertEqual(terminal.wrap(["unknown-term"], command), ["unknown-term", "-e", *command])
        self.assertEqual(terminal.wrap(["xterm", "-e"], command), ["xterm", "-e", *command])

    def test_ssh_waits_only_when_something_went_wrong(self):
        fake_ssh = self.bin / "ssh"
        fake_ssh.write_text('#!/bin/sh\necho "args: $*"\nexit "$SSH_STATUS"\n')
        fake_ssh.chmod(0o755)
        command = terminal.ssh_command("beta.local")
        self.assertIn(str(paths.ssh_config()), command)
        for status, waits in ((0, False), (1, True), (255, True), (share.REFUSED, True)):
            done = subprocess.run(["/bin/sh", *command[1:]] if command[0] == "sh" else command,
                                  env=dict(os.environ, SSH_STATUS=str(status)), input="\n",
                                  capture_output=True, text=True, timeout=10)
            self.assertEqual(done.returncode, status)
            self.assertIn(f"-F {paths.ssh_config()} beta.local", done.stdout)
            self.assertEqual("Press Enter" in done.stdout, waits, status)

    def test_button_hides_only_where_turned_off(self):
        self.assertTrue(terminal.offered({"name": "beta", "shell": True}))
        self.assertTrue(terminal.offered({"name": "old", "version": "0.3.0"}))
        self.assertFalse(terminal.offered({"name": "beta", "shell": False}))

    def test_whole_line(self):
        self.install("konsole", "qterminal")
        line = terminal.command_line("beta.local", "b" * 32)
        self.assertEqual(line, ["konsole", "-p", "LocalTabTitleFormat=%w", "-e", *paths.program(),
                                "terminal-window", "beta.local", "b" * 32])
        os.environ["XDG_CURRENT_DESKTOP"] = "LXQt"
        line = terminal.command_line("beta.local", "b" * 32)
        self.assertEqual(line[:2], ["qterminal", "-e"])
        self.assertEqual(shlex.split(line[2]), [*paths.program(), "terminal-window", "beta.local", "b" * 32])


class ColorTest(HomeTestCase):
    """The window of a remote terminal in the other computer's color."""

    def test_each_computer_has_its_hue(self):
        hues = {terminal.hue(c * 32) for c in "0123456789abcdef"}
        self.assertGreater(len(hues), 4)
        self.assertTrue(all(h % 30 == 0 and 0 <= h < 360 for h in hues))
        self.assertEqual(terminal.hue("a" * 32), terminal.hue("a" * 32))

    def test_answers(self):
        parse = terminal.parse_background
        self.assertEqual(parse(b"\033]11;rgb:ffff/8080/0000\033\\\033[?62;22c"), (1.0, 128 / 255, 0.0))
        self.assertEqual(parse(b"\033]11;rgb:ff/00/80\007"), (1.0, 0.0, 128 / 255))
        self.assertEqual(parse(b"\033]11;rgba:f/0/0/f\007"), (1.0, 0.0, 0.0))
        self.assertIsNone(parse(b"\033[?62;22c"))
        self.assertIsNone(parse(b""))

    def test_light_stays_light_dark_stays_dark(self):
        light, text = terminal.tint(210, (1.0, 1.0, 1.0))
        self.assertIsNone(text)
        self.assertGreater(int(light[1:3], 16), 200)
        dark, text = terminal.tint(210, (0.1, 0.1, 0.1))
        self.assertIsNone(text)
        self.assertLess(int(dark[5:7], 16), 80)
        self.assertGreater(int(dark[5:7], 16), int(dark[1:3], 16))  # blue
        # Not knowing the window, the text gets a color too.
        self.assertEqual(terminal.tint(210, None), (dark, "#e8e8e8"))

    def test_hue_keeps_away_from_the_windows_own(self):
        plum = (0x1a / 255, 0x05 / 255, 0x13 / 255)
        back, _ = terminal.tint(300, plum)
        self.assertEqual(back, terminal.tint(120, (0.1, 0.1, 0.1))[0])  # across the circle
        self.assertEqual(terminal.tint(210, plum), terminal.tint(210, (0.1, 0.1, 0.1)))

    def test_sequences(self):
        self.assertEqual(terminal.title_prefix("Biurko\033]2;x\007 Moniki"), "[Remote: Biurko]2;x Moniki] ")
        start, again, restore = terminal.colors(0, "beta", (0.0, 0.0, 0.0))
        self.assertEqual(again, "\033]11;#391313\033\\")
        self.assertEqual(start, "\033]2;[Remote: beta] HomeMesh\033\\" + again)
        self.assertEqual(restore, "\033]11;#000000\033\\\033]111\033\\")
        start, again, restore = terminal.colors(0, "beta", None)
        self.assertEqual(again, "\033]11;#391313\033\\\033]10;#e8e8e8\033\\")
        self.assertEqual(restore, "\033]111\033\\\033]110\033\\")

    def answering(self, master, reply):
        """Play the terminal on `master`: read the questions, then send `reply`."""
        def run():
            asked = b""
            while b"\033[c" not in asked:
                asked += os.read(master, 100)
            self.asked = asked
            if reply:
                os.write(master, reply)
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return thread

    def test_asks_the_terminal(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        before = termios.tcgetattr(slave)
        self.answering(master, b"\033]11;rgb:ffff/ffff/ffff\033\\\033[?62;22c")
        self.assertEqual(terminal.ask_background(slave), (1.0, 1.0, 1.0))
        self.assertEqual(self.asked, b"\033]11;?\033\\\033[c")
        self.assertEqual(termios.tcgetattr(slave), before)
        # A terminal that does not know OSC 11 answers only the second question:
        # no waiting for the first.
        self.answering(master, b"\033[?1;2c")
        started = time.monotonic()
        self.assertIsNone(terminal.ask_background(slave, timeout=5))
        self.assertLess(time.monotonic() - started, 2)
        # No answer at all: as long as the timeout.
        self.answering(master, b"")
        self.assertIsNone(terminal.ask_background(slave, timeout=0.3))
        self.assertEqual(termios.tcgetattr(slave), before)

    def run_window(self, ssh_script, typed=b"", rows=33, columns=111):
        """homemesh terminal-window in a pseudo-terminal that plays the window:
        answers the color question, types `typed` once ssh is done. Returns
        (exit status, everything written to the window)."""
        pid = "b" * 32
        st = state.load()
        st["peers"][pid] = dict(card("b", "beta", 1), label="Biurko Moniki")
        state.save(st)
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir(exist_ok=True)
        fake_ssh = bin_dir / "ssh"
        fake_ssh.write_text("#!/bin/sh\n" + ssh_script)
        fake_ssh.chmod(0o755)
        env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}")
        child, master = pty.fork()
        if child == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
            os.execve(sys.executable, [sys.executable, str(ROOT / "bin" / "homemesh"), "terminal-window",
                                       "beta.local", pid], env)
        out = b""
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if not select.select([master], [], [], 1)[0]:
                continue
            try:
                chunk = os.read(master, 1000)
            except OSError:
                break
            if not chunk:
                break
            out += chunk
            if out.endswith(b"\033[c"):
                os.write(master, b"\033]11;rgb:0000/0000/0000\033\\\033[?62;22c")
            if typed and b"ssh done" in out:
                os.write(master, typed)
                typed = b""
        _, status = os.waitpid(child, 0)
        os.close(master)
        return os.waitstatus_to_exitcode(status), out.decode()

    def test_window(self):
        """Title and colors, ssh in a pseudo-terminal of the window's size,
        every title from the other side marked, colors back at the end."""
        code, text = self.run_window('echo "on the other computer: $*"; stty size; '
                                     "printf '\\033]2;~ — fish\\007\\033]0;vim\\033\\\\'\n")
        self.assertEqual(code, 0)
        start, again, restore = terminal.colors(terminal.hue("b" * 32), "Biurko Moniki", (0.0, 0.0, 0.0))
        self.assertTrue(text.startswith("\033]11;?\033\\\033[c" + start), text)
        self.assertIn(f"on the other computer: -F {paths.ssh_config()} beta.local", text)
        self.assertIn("33 111", text)
        self.assertIn("\033]2;[Remote: Biurko Moniki] ~ — fish\007\033]0;[Remote: Biurko Moniki] vim\033\\"
                      "\033]2;[Remote: Biurko Moniki] vim\033\\", text)
        self.assertTrue(text.endswith(restore), text)
        self.assertNotIn("Press Enter", text)

    def test_window_after_a_failure(self):
        """ssh fails: the message waits for Enter, typed through the pseudo-terminal."""
        code, text = self.run_window('echo "ssh done"; exit 255\n', typed=b"\r")
        self.assertEqual(code, 255)
        self.assertIn("Press Enter", text)

    def test_reset_brings_the_colors_back(self):
        code, text = self.run_window("printf '\\033c'\n")
        _, again, _ = terminal.colors(terminal.hue("b" * 32), "Biurko Moniki", (0.0, 0.0, 0.0))
        self.assertIn("\033c" + again, text)


class TitlesTest(unittest.TestCase):
    """Titles from the other computer on their way to the window."""

    def feed(self, data, pieces=None):
        titles = terminal.Titles(b"[R] ", b"<again>")
        if pieces is None:
            return titles.feed(data) + titles.flush()
        out = b""
        for i in range(0, len(data), pieces):
            out += titles.feed(data[i:i + pieces])
        return out + titles.flush()

    def check(self, data, expected):
        for pieces in (None, 1, 2, 3, 5, 7):
            self.assertEqual(self.feed(data, pieces), expected, pieces)

    def test_titles_get_the_prefix(self):
        self.check(b"a\033]2;~ \xe2\x80\x94 fish\007b", b"a\033]2;[R] ~ \xe2\x80\x94 fish\007b")
        self.check(b"\033]0;vim\033\\x", b"\033]0;[R] vim\033\\\033]2;[R] vim\033\\x")
        self.check(b"\033]2;\007", b"\033]2;[R] \007")
        self.check(b"\033]2;[R] once\007", b"\033]2;[R] once\007")

    def test_other_sequences_go_through(self):
        for data in (b"\033[1;31mred\033[0m \033]1;icon\007 \033]11;?\033\\ \033]8;;http://x\033\\link",
                     b"\033]10;#fff\007\033]112\007 plain text \033", b"\033]2"):
            self.check(data, data)

    def test_a_reset_brings_the_colors_back(self):
        self.check(b"x\033cy", b"x\033c<again>y")

    def test_broken_off_and_too_long(self):
        self.check(b"\033]2;half\033[0m", b"\033]2;half\033[0m")
        long = b"\033]2;" + b"x" * 5000 + b"\007"
        self.assertEqual(self.feed(long, 1000), long)

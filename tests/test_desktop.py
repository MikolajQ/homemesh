"""Finding the desktop from a process that SSH started, through a stand-in /proc."""

import os
import socket
import tempfile
from pathlib import Path

from support import HomeTestCase

from homemesh import desktop


class DesktopTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.proc = self.tmp / "proc"
        self.run_dir = Path(tempfile.mkdtemp(prefix="hm-rt-", dir="/tmp"))  # short: a socket path
        self.addCleanup(lambda: __import__("shutil").rmtree(self.run_dir, ignore_errors=True))
        self.sockets = []

    def tearDown(self):
        for sock in self.sockets:
            sock.close()
        super().tearDown()

    def listening(self, name):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(self.run_dir / name))
        sock.listen(4)
        self.sockets.append(sock)

    def process(self, pid, started, **env):
        directory = self.proc / str(pid)
        directory.mkdir(parents=True)
        (directory / "environ").write_bytes(b"".join(f"{k}={v}".encode() + b"\0" for k, v in env.items()))
        fields = ["S"] + ["0"] * 18 + [str(started)] + ["0"] * 10
        (directory / "stat").write_text(f"{pid} (proc) " + " ".join(fields) + "\n")

    def test_the_newest_desktop_that_answers(self):
        self.listening("wayland-1")
        runtime = str(self.run_dir)
        self.process(100, 50, WAYLAND_DISPLAY="wayland-0", XDG_RUNTIME_DIR=runtime, LANG="pl_PL.UTF-8")
        self.process(200, 70, WAYLAND_DISPLAY="wayland-1", XDG_RUNTIME_DIR=runtime, LANG="pl_PL.UTF-8",
                     DBUS_SESSION_BUS_ADDRESS="unix:path=/x", SECRET="no")
        self.process(300, 90, WAYLAND_DISPLAY="wayland-9", XDG_RUNTIME_DIR=runtime)  # gone: no socket
        self.process(400, 99, TERM="xterm")  # not of a desktop
        env = desktop.find(str(self.proc))
        self.assertEqual(env["WAYLAND_DISPLAY"], "wayland-1")
        self.assertEqual(env["XDG_SESSION_TYPE"], "wayland")
        self.assertEqual(env["LANG"], "pl_PL.UTF-8")
        self.assertEqual(env["DBUS_SESSION_BUS_ADDRESS"], "unix:path=/x")
        self.assertNotIn("SECRET", env)

    def test_none_without_a_desktop(self):
        self.process(100, 50, WAYLAND_DISPLAY="wayland-0", XDG_RUNTIME_DIR=str(self.run_dir))
        self.assertIsNone(desktop.find(str(self.proc)))

    def test_ssh_x_forwarding_is_not_a_desktop(self):
        self.assertIsNone(desktop.kind({"DISPLAY": "localhost:10.0"}))

    def test_limited_to_one_runtime_directory(self):
        self.listening("wayland-0")
        self.process(100, 50, WAYLAND_DISPLAY="wayland-0", XDG_RUNTIME_DIR=str(self.run_dir))
        os.environ["HOMEMESH_DESKTOP_RUNTIME"] = "/elsewhere"
        self.assertIsNone(desktop.find(str(self.proc)))
        os.environ["HOMEMESH_DESKTOP_RUNTIME"] = str(self.run_dir)
        self.assertEqual(desktop.find(str(self.proc))["WAYLAND_DISPLAY"], "wayland-0")

    def test_desktop_names(self):
        self.assertEqual(desktop.desktop_names({"XDG_CURRENT_DESKTOP": "LXQt:labwc:wlroots"}),
                         {"LXQT", "LABWC", "WLROOTS"})

"""Three computers on one machine: private sshd instances, real pairing and syncing.

Each "computer" has its own home directory, host key, sshd on a high port
(loopback only) and pairing port. sshd runs as the current user, so it only
lets the current user in, which is all the test needs. Nothing touches the
real ~/.ssh.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from support import ROOT, LibSSH, before_release, make_host_key

SSHD = "/usr/bin/sshd" if os.path.exists("/usr/bin/sshd") else "/usr/sbin/sshd"


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_port(port, timeout=10, address="127.0.0.1"):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((address, port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.1)
    return False


class Computer:
    def __init__(self, base, name, listen="127.0.0.1", **env):
        self.name = name
        self.listen = listen
        self.dir = base / name
        self.home = self.dir / "home"
        self.home.mkdir(parents=True)
        self.host_key = make_host_key(self.dir)
        self.ssh_port, self.pair_port = free_port(), free_port()
        dropin = self.dir / "dropin.conf"
        dropin.write_text("# test\n")
        self.env = {key: value for key, value in os.environ.items()
                    if not key.startswith(("XDG_", "SSH_AUTH_SOCK", "HOMEMESH_"))}
        self.env.update({
            "HOMEMESH_HOME": str(self.home), "HOMEMESH_NAME": name,
            "HOMEMESH_HOSTKEY": f"{self.host_key}.pub", "HOMEMESH_SSH_PORT": str(self.ssh_port),
            "HOMEMESH_ADVERTISE_ADDRESS": "127.0.0.1", "HOMEMESH_PORT": str(self.pair_port),
            "HOMEMESH_SSHD_DROPIN": str(dropin), "HOMEMESH_TEST_AUTOCONFIRM": "1",
            # Keep discovery off the real network.
            "HOMEMESH_DISCOVERY_TARGETS": "127.0.0.1:9",
            "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1",
        })
        self.env.update(env)
        wrapper = self.dir / "force-command"
        exports = " ".join(f"{k}='{v}'" for k, v in self.env.items() if k.startswith(("HOMEMESH_", "PYTHON")))
        # Messages: only that they arrive. The real thing would open a window on this desktop.
        wrapper.write_text("#!/bin/sh\n"
                           '[ "$SSH_ORIGINAL_COMMAND" = "homemesh message-serve" ] && '
                           "echo 'HOMEMESH-MESSAGE {\"shown\": true}' && exit\n"
                           f'[ "$SSH_ORIGINAL_COMMAND" = "homemesh sync-serve" ] || exit 64\n'
                           f"exec env {exports} {sys.executable} -m homemesh sync-serve\n")
        wrapper.chmod(0o755)
        config = self.dir / "sshd_config"
        config.write_text("\n".join([
            f"Port {self.ssh_port}", *(f"ListenAddress {a}" for a in sorted({"127.0.0.1", listen})),
            f"HostKey {self.host_key}",
            f"PidFile {self.dir / 'sshd.pid'}", f"AuthorizedKeysFile {self.home / '.ssh/authorized_keys'}",
            "StrictModes no", "UsePAM no", "PasswordAuthentication no", "KbdInteractiveAuthentication no",
            f"ForceCommand {wrapper}", "LogLevel ERROR", ""]))
        # OpenSSH 9.8 and later locks an address out for a while after a few refused keys. The tests
        # get those within seconds.
        self.options = ["-o", "PerSourcePenalties=no"]
        if subprocess.run([SSHD, "-t", *self.options, "-f", str(config)], capture_output=True).returncode != 0:
            self.options = []
        self.start()

    def start(self):
        with open(self.dir / "sshd.log", "w") as log:
            self.sshd = subprocess.Popen([SSHD, "-D", "-e", *self.options, "-f", str(self.dir / "sshd_config")],
                                         stdout=subprocess.DEVNULL, stderr=log)
        if not wait_port(self.ssh_port, address=self.listen):
            raise unittest.SkipTest(f"sshd did not start: {(self.dir / 'sshd.log').read_text()[-300:]}")

    def run(self, *args, timeout=60):
        return subprocess.run([sys.executable, "-m", "homemesh", *args], env=self.env,
                              capture_output=True, text=True, timeout=timeout)

    def wait_for_pairing(self):
        process = subprocess.Popen([sys.executable, "-m", "homemesh", "pair", "--wait"], env=self.env,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if not wait_port(self.pair_port):
            process.kill()
            raise AssertionError(f"{self.name} is not waiting: {process.stdout.read()}")
        return process

    def state(self):
        return json.loads((self.home / ".config/homemesh/state.json").read_text())

    def peers(self):
        return {peer["name"]: peer for peer in self.state()["peers"].values()}

    def authorized(self):
        path = self.home / ".ssh/authorized_keys"
        return path.read_text() if path.exists() else ""

    def watch(self, port):
        self.watcher = subprocess.Popen([sys.executable, "-m", "homemesh", "watch"], env={
            **self.env, "HOMEMESH_PORT": str(port), "HOMEMESH_TEST_PACE": "0.1"})

    def bookmarks(self):
        return (self.home / ".config/gtk-3.0/bookmarks").read_text()

    def stop(self):
        if getattr(self, "watcher", None):
            self.watcher.terminate()
            self.watcher.wait(5)
        self.sshd.terminate()
        self.sshd.wait(5)


@before_release
@unittest.skipUnless(os.path.exists(SSHD) and shutil.which("ssh"), "needs OpenSSH")
class GroupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="homemesh-group-"))
        cls.computers = []
        try:
            for name in ("alfa", "beta", "gamma"):
                cls.computers.append(Computer(cls.tmp, name))
        except BaseException:
            cls.tearDownClass()
            raise
        cls.alfa, cls.beta, cls.gamma = cls.computers

    @classmethod
    def tearDownClass(cls):
        for computer in cls.computers:
            computer.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def pair(self, asker, answerer):
        waiting = answerer.wait_for_pairing()
        asked = asker.run("pair", f"127.0.0.1:{answerer.pair_port}")
        waited, _ = waiting.communicate(timeout=60)
        self.assertEqual(asked.returncode, 0, asked.stdout + asked.stderr)
        self.assertEqual(waiting.returncode, 0, waited)
        codes = [line.split("Code:")[1].strip() for line in (asked.stdout + "\n" + waited).splitlines()
                 if "Code:" in line]
        self.assertEqual(len(codes), 2, codes)
        self.assertEqual(codes[0], codes[1])

    def test_group(self):
        alfa, beta, gamma = self.alfa, self.beta, self.gamma

        self.pair(alfa, beta)
        self.assertEqual(set(alfa.peers()), {"beta"})
        self.assertEqual(alfa.peers()["beta"]["via"], "direct")
        self.assertIn("homemesh:", beta.authorized())

        # gamma pairs with beta only; alfa is introduced.
        self.pair(gamma, beta)
        self.assertEqual(set(gamma.peers()), {"alfa", "beta"})
        self.assertEqual(gamma.peers()["alfa"]["via"], beta.state()["id"])
        self.assertEqual(set(alfa.peers()), {"beta", "gamma"})
        gamma_key = gamma.state()["id"]
        self.assertIn(f"homemesh:{gamma_key}", alfa.authorized())

        # alfa can now reach gamma, whom it never paired with.
        report = alfa.run("sync")
        self.assertEqual(report.returncode, 0)
        self.assertNotIn("✗", report.stdout, report.stdout)

        # Removing gamma on alfa spreads to beta.
        removed = alfa.run("remove", "gamma")
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        self.assertEqual(set(alfa.peers()), {"beta"})
        self.assertEqual(set(beta.peers()), {"alfa"})
        self.assertNotIn(f"homemesh:{gamma_key}", beta.authorized())
        self.assertNotIn(f"homemesh:{gamma_key}", alfa.authorized())

        # Pairing gamma again brings it back everywhere.
        self.pair(gamma, alfa)
        self.assertEqual(set(alfa.peers()), {"beta", "gamma"})
        self.assertIn("gamma", beta.peers())
        self.assertIn(f"homemesh:{gamma_key}", beta.authorized())

        # Bookmarks for the file manager.
        bookmarks = (alfa.home / ".config/gtk-3.0/bookmarks").read_text()
        self.assertIn(f"sftp://beta.local{beta.home} beta", bookmarks)


@before_release
@unittest.skipUnless(os.path.exists(SSHD) and shutil.which("ssh"), "needs OpenSSH")
class AwayTest(unittest.TestCase):
    """beta is "away": its local address does not answer, its VPN address does."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="homemesh-away-"))
        cls.computers = []
        try:
            cls.computers.append(Computer(cls.tmp, "alfa"))
            cls.computers.append(Computer(cls.tmp, "beta", HOMEMESH_ADVERTISE_ADDRESS="127.0.0.3",
                                          HOMEMESH_TEST_VPN="127.0.0.1"))
        except BaseException:
            cls.tearDownClass()
            raise
        cls.alfa, cls.beta = cls.computers

    @classmethod
    def tearDownClass(cls):
        for computer in cls.computers:
            computer.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_reached_through_vpn(self):
        GroupTest.pair(self, self.alfa, self.beta)
        beta = self.alfa.peers()["beta"]
        self.assertEqual(beta["vpn"], [{"addr": "127.0.0.1", "kind": "VPN"}])
        report = self.alfa.run("sync")
        self.assertEqual(report.returncode, 0)
        self.assertNotIn("✗", report.stdout, report.stdout + report.stderr)
        status = self.alfa.run("status")
        self.assertIn("through VPN", status.stdout)
        if LibSSH.available():  # Dolphin
            session = LibSSH("beta.local", self.alfa.home / ".config/homemesh/ssh_config")
            self.addCleanup(session.close)
            session.log_in()
        # The VPN is down on beta, such as right after it starts. Beta syncs
        # all the same, and its key must still be accepted from there.
        self.beta.env["HOMEMESH_TEST_VPN"] = ""
        report = self.beta.run("sync")
        self.assertNotIn("✗", report.stdout, report.stdout + report.stderr)
        self.assertEqual(self.alfa.peers()["beta"]["vpn"], beta["vpn"])
        self.assertEqual(self.alfa.peers()["beta"]["updated"], beta["updated"])
        self.assertIn("Away from home: not reachable", self.beta.run("status").stdout)  # which is true now


def wait_udp(address, port, timeout=10):
    """Until something listens there: then a stray packet gets no "port unreachable"."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((address, port))
            sock.settimeout(0.2)
            try:
                sock.send(b"?")
                sock.recv(16)
            except socket.timeout:
                return True
            except OSError:
                time.sleep(0.1)
    return False


@before_release
@unittest.skipUnless(os.path.exists(SSHD) and shutil.which("ssh"), "needs OpenSSH")
class IntroductionTest(unittest.TestCase):
    """beta paired with gamma and then with alfa, but beta and gamma are never
    on at the same time: two systems that take turns on one laptop."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="homemesh-letters-"))
        cls.computers = []
        try:
            for name, address in (("alfa", "127.0.0.1"), ("beta", "127.0.0.2"), ("gamma", "127.0.0.4")):
                cls.computers.append(Computer(cls.tmp, name, listen=address, HOMEMESH_ADVERTISE_ADDRESS=address))
        except BaseException:
            cls.tearDownClass()
            raise
        cls.alfa, cls.beta, cls.gamma = cls.computers

    @classmethod
    def tearDownClass(cls):
        for computer in cls.computers:
            computer.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_alfa_introduces_itself(self):
        alfa, beta, gamma = self.computers
        GroupTest.pair(self, gamma, beta)
        gamma.stop()  # the laptop starts its other system
        GroupTest.pair(self, alfa, beta)
        self.assertIn("gamma", alfa.peers())
        self.assertNotIn("alfa", gamma.peers())
        self.assertIn(beta.state()["id"], alfa.state()["letters"])
        beta.stop()
        gamma.start()
        port = free_port()
        alfa.env["HOMEMESH_PORT"] = str(port)  # where the watchers listen

        # Nobody on gamma to take the letter: alfa says what is going on.
        report = alfa.run("sync")
        self.assertIn("✗ gamma: does not know this computer yet", report.stdout, report.stdout + report.stderr)
        self.assertIs(alfa.peers()["gamma"]["knows_us"], False)
        status = alfa.run("status").stdout
        self.assertIn("gamma does not know this computer yet", status)
        self.assertIn("same time as beta;", status)

        gamma.watch(port)
        self.assertTrue(wait_udp("127.0.0.4", port))
        report = alfa.run("sync")
        self.assertIn("✓ gamma", report.stdout, report.stdout + report.stderr)
        self.assertEqual(gamma.peers()["alfa"]["via"], beta.state()["id"])
        self.assertIs(alfa.peers()["gamma"]["knows_us"], True)
        self.assertIn(gamma.state()["id"], alfa.state()["letters"])  # from now on gamma vouches for alfa, too
        self.assertNotIn("does not know", alfa.run("status").stdout)


@before_release
@unittest.skipUnless(os.path.exists(SSHD) and shutil.which("ssh"), "needs OpenSSH")
class RefusedTest(unittest.TestCase):
    """gamma does not take alfa's key: it has lost it, or removed alfa."""

    setUpClass = classmethod(IntroductionTest.setUpClass.__func__)
    tearDownClass = classmethod(IntroductionTest.tearDownClass.__func__)

    def test_messages_and_removal(self):
        alfa, beta, gamma = self.computers
        GroupTest.pair(self, gamma, beta)
        GroupTest.pair(self, alfa, beta)
        port = free_port()
        alfa.env["HOMEMESH_PORT"] = str(port)
        gamma.watch(port)
        self.assertTrue(wait_udp("127.0.0.4", port))
        beta.stop()
        sent = alfa.run("message", "gamma", "Hej")
        self.assertIn("Shown on gamma", sent.stdout, sent.stdout + sent.stderr)

        # Something else wrote gamma's authorized_keys: alfa's letter from beta brings its line back.
        (gamma.home / ".ssh/authorized_keys").write_text("")
        sent = alfa.run("message", "gamma", "Hej")
        self.assertIn("Shown on gamma", sent.stdout, sent.stdout + sent.stderr)
        self.assertIn(f"homemesh:{alfa.state()['id']}", gamma.authorized())

        # Removed on gamma, and nobody told alfa.
        removed = gamma.run("remove", "alfa")
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        time.sleep(1)  # the watcher there takes it in
        sent = alfa.run("message", "gamma", "Hej")
        self.assertIn("gamma says that this computer was removed from the group", sent.stdout, sent.stderr)
        self.assertNotIn("alfa", gamma.peers())  # the letters did not undo it
        self.assertIs(alfa.peers()["gamma"]["removed_us"], True)
        self.assertIn("removed this computer from the group", alfa.run("status").stdout)
        self.assertIn("✗ gamma: removed this computer from the group", alfa.run("sync").stdout)

        # Removing gamma on alfa now is no business of the others.
        gone = alfa.run("remove", "gamma")
        self.assertIn("no access to this computer any more", gone.stdout, gone.stderr)
        self.assertNotIn(gamma.state()["id"], alfa.state()["removed"])

        # Paired again: all is well.
        alfa.env["HOMEMESH_PORT"] = str(alfa.pair_port)
        GroupTest.pair(self, alfa, gamma)
        self.assertNotIn("removed_us", alfa.peers()["gamma"])
        sent = alfa.run("message", "gamma", "Hej")
        self.assertIn("Shown on gamma", sent.stdout, sent.stdout + sent.stderr)


@before_release
@unittest.skipUnless(os.path.exists(SSHD) and shutil.which("ssh"), "needs OpenSSH")
class MarksTest(unittest.TestCase):
    """Two computers with the watcher running; one is turned off and on again."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="homemesh-marks-"))
        cls.computers = []
        try:
            for name, address in (("alfa", "127.0.0.1"), ("beta", "127.0.0.2")):
                cls.computers.append(Computer(cls.tmp, name, listen=address, HOMEMESH_ADVERTISE_ADDRESS=address))
        except BaseException:
            cls.tearDownClass()
            raise
        cls.alfa, cls.beta = cls.computers

    @classmethod
    def tearDownClass(cls):
        for computer in cls.computers:
            computer.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def wait_for(self, what, seconds):
        line = f"sftp://beta.local{self.beta.home} {what}\n"
        deadline = time.monotonic() + seconds
        while line not in self.alfa.bookmarks() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertIn(line, self.alfa.bookmarks())

    def test_off_and_on_again(self):
        GroupTest.pair(self, self.alfa, self.beta)
        port = free_port()
        self.alfa.watch(port)
        self.beta.watch(port)
        time.sleep(2)
        self.wait_for("beta", 0)
        self.beta.stop()
        self.wait_for("(off) beta", 10)
        # Back on: noticed because beta asks alfa; alfa itself would look after 30 s only.
        self.beta.start()
        self.beta.watch(port)
        self.wait_for("beta", 5)
        # Without "bye", a computer that vanishes is noticed, too.
        self.beta.watcher.kill()
        self.beta.sshd.kill()
        self.wait_for("(off) beta", 20)
        self.alfa.watcher.terminate()
        self.assertEqual(self.alfa.watcher.wait(5), 0)
        self.wait_for("beta", 0)



@before_release
@unittest.skipUnless(os.path.exists(SSHD) and shutil.which("ssh"), "needs OpenSSH")
class InvitationTest(unittest.TestCase):
    """alfa, already in a group with gamma, invites beta, which is elsewhere:
    it reaches alfa only at alfa's VPN address. Nobody confirms anything on alfa."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="homemesh-invite-"))
        mark = cls.tmp / "firewall"
        mark.write_text('{"kind": "ufw", "invites": true}\n')
        cls.computers = []
        try:
            for name in ("alfa", "beta", "gamma", "delta"):
                cls.computers.append(Computer(cls.tmp, name, HOMEMESH_FIREWALL_MARK=str(mark),
                                              **({"HOMEMESH_TEST_VPN": "127.0.0.1"} if name == "alfa" else {})))
        except BaseException:
            cls.tearDownClass()
            raise
        cls.alfa, cls.beta, cls.gamma, cls.delta = cls.computers

    @classmethod
    def tearDownClass(cls):
        for computer in cls.computers:
            computer.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def invite(self, *args, display=True):
        env = {**self.alfa.env, "WAYLAND_DISPLAY": "wayland-test"} if display else \
            {k: v for k, v in self.alfa.env.items() if k not in ("WAYLAND_DISPLAY", "DISPLAY")}
        done = subprocess.run([sys.executable, "-m", "homemesh", "invite", *args], env=env,
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        links = [line.strip() for line in done.stdout.splitlines() if line.strip().startswith("homemesh:")]
        return links[0] if links else None

    def join(self, computer, link, port):
        computer.env["HOMEMESH_PORT"] = str(port)  # where the pairing ports start
        return computer.run("join", link, "--yes")

    def test_invite_and_join(self):
        alfa, beta, gamma, delta = self.computers
        GroupTest.pair(self, gamma, alfa)
        link = self.invite()
        self.assertTrue(link.startswith("homemesh:invite?from=alfa&at=127.0.0.1&key="), link)
        self.assertEqual(self.invite(), link)  # shown again, not replaced
        self.assertIn("Invitation: waits until", alfa.run("status").stdout)

        port = free_port()
        alfa.watch(port)  # waits for the invited computer; the window is closed
        self.assertTrue(wait_port(port))
        joined = self.join(beta, link, port)
        self.assertEqual(joined.returncode, 0, joined.stdout + joined.stderr)
        self.assertIn("Paired with alfa", joined.stdout)
        self.assertNotIn("Code:", joined.stdout)
        self.assertEqual(alfa.peers()["beta"]["via"], "direct")
        self.assertEqual(beta.peers()["alfa"]["via"], "direct")
        self.assertEqual(beta.peers()["gamma"]["via"], alfa.state()["id"])
        self.assertIn(f"homemesh:{beta.state()['id']}", alfa.authorized())
        self.assertNotIn("invite", alfa.state())
        deadline = time.monotonic() + 20  # alfa's watcher tells the group
        while "beta" not in gamma.peers() and time.monotonic() < deadline:
            time.sleep(0.2)
        self.assertIn("beta", gamma.peers())
        self.assertNotIn("Invitation:", alfa.run("status").stdout)

        again = self.join(delta, link, port)
        self.assertEqual(again.returncode, 1)
        self.assertIn("no longer valid", again.stdout)
        self.assertNotIn("delta", alfa.peers())

        # beta removed alfa, which has noticed: an invitation brings the two together again.
        beta.run("remove", "alfa")
        self.assertNotIn(f"homemesh:{alfa.state()['id']}", beta.authorized())
        subprocess.run([sys.executable, "-c", "from homemesh import state, system\n"
                        "with state.transaction() as st:\n"
                        "    pid = state.find_peer(st, 'beta')[0]\n"
                        "    state.note_reached(st, {pid: system.Reach('lan', '127.0.0.1', False, gone=True)})"],
                       env=alfa.env, check=True)
        self.assertIn("removed this computer from the group", alfa.run("status").stdout)
        link = self.invite()
        alfa.run("watch")  # what the invitation starts, too, outside of tests: it wakes the one that runs
        joined = self.join(beta, link, port)
        self.assertEqual(joined.returncode, 0, joined.stdout + joined.stderr)
        self.assertIn(f"homemesh:{alfa.state()['id']}", beta.authorized())
        self.assertNotIn("removed_us", alfa.peers()["beta"])
        self.assertNotIn("removed this computer", alfa.run("status").stdout)

        # Cancelled: it works no more.
        link = self.invite()
        self.assertIn("cancelled", alfa.run("invite", "--cancel").stdout)
        self.assertEqual(self.join(delta, link, port).returncode, 1)
        self.assertNotIn("delta", alfa.peers())

        # Without a desktop session there is no watcher: the command waits itself.
        alfa.watcher.terminate()
        alfa.watcher.wait(5)
        alfa.watcher = None
        env = {k: v for k, v in alfa.env.items() if k not in ("WAYLAND_DISPLAY", "DISPLAY")}
        waiting = subprocess.Popen([sys.executable, "-m", "homemesh", "invite"], env={**env, "HOMEMESH_PORT": str(port)},
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertTrue(wait_port(port))
        link = next(line.strip() for line in iter(waiting.stdout.readline, "") if line.strip().startswith("homemesh:"))
        joined = self.join(delta, link, port)
        self.assertEqual(joined.returncode, 0, joined.stdout + joined.stderr)
        out, _ = waiting.communicate(timeout=60)
        self.assertEqual(waiting.returncode, 0, out)
        self.assertIn("delta joined the group", out)
        self.assertIn("delta", alfa.peers())
        self.assertIn("beta", delta.peers())


if __name__ == "__main__":
    unittest.main()

"""Finding other computers with HomeMesh open on the local network.

Each one broadcasts a short UDP note every few seconds while it searches:
for some minutes after its window opens, or after a click on "Search", and
for as long as it sees a computer to pair with. After that it only listens,
and answers those that search, so searching on one of two computers is
enough. HomeMesh before 0.18 searches while its window is open, and forgets
whoever is silent for EXPIRE seconds; it is answered like the others.

This works without Avahi or systemd-resolved. (Computers that are already
paired are watched quietly instead: see presence.py.)
"""

import json
import os
import socket
import subprocess
import threading
import time

from . import PORT
from .state import ID_RE
from .util import NAME_RE, canonical, is_lan

INTERVAL = 3
EXPIRE = 10
SEARCH = 5 * 60  # seconds: time to go to the other computer and open HomeMesh there


def broadcast_addresses():
    try:
        out = subprocess.run(["ip", "-j", "-4", "addr", "show", "up"], capture_output=True,
                             text=True, timeout=3).stdout
        links = json.loads(out or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    found = []
    for link in links:
        for info in link.get("addr_info", []):
            if info.get("broadcast") and info.get("scope") == "global" and is_lan(info.get("local", "")):
                found.append(info["broadcast"])
    return found


def _targets_from_env():
    """HOMEMESH_DISCOVERY_TARGETS=host:port,... replaces broadcasting (tests)."""
    value = os.environ.get("HOMEMESH_DISCOVERY_TARGETS")
    if not value:
        return None
    targets = []
    for item in value.split(","):
        host, _, port = item.strip().rpartition(":")
        targets.append((host, int(port)))
    return targets


class Discovery:
    def __init__(self, info, on_change=None, port=None, targets=None, seconds=None, known=None):
        """info(): {"id", "name", "user", "port", "ready"} of this computer.
        seconds: how long to search; None: until close().
        known(): the ids of the paired computers, not worth searching on for."""
        self.info = info
        self.on_change = on_change
        self.known = known or (lambda: ())
        self.port = port or int(os.environ.get("HOMEMESH_PORT", PORT))
        self.targets = targets or _targets_from_env()
        self.lock = threading.Lock()
        self.seen = {}
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._last_answer = 0
        self._asked = None  # when somebody who searches was last heard
        self._queries = 0
        self.until = None
        self.search(seconds)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.bind(("", self.port))
        self.sock = sock
        threading.Thread(target=self._receive, daemon=True, name="discovery-rx").start()
        threading.Thread(target=self._announce, daemon=True, name="discovery-tx").start()

    def _destinations(self):
        if self.targets:
            return self.targets
        return sorted({("255.255.255.255", self.port)}
                      | {(address, self.port) for address in broadcast_addresses()})

    def search(self, seconds=None):
        """Search from now on, for so many seconds (None: until close())."""
        self.until = None if seconds is None else time.monotonic() + seconds
        self._queries = 2  # broadcasts get lost on Wi-Fi
        self._wake.set()

    @property
    def searching(self):
        """Is the time for searching not over yet?"""
        return self.until is None or time.monotonic() < self.until

    def _wanted(self):
        """Do we want to be answered? Also while there is somebody to pair with:
        neither may vanish from the other's list while people compare the two."""
        if self.searching:
            return True
        known = self.known()
        with self.lock:
            return any(pid not in known for pid in self.seen)

    def send(self, kind, wanted=True):
        message = canonical({"app": "homemesh", "v": 1, "t": kind, "searching": wanted, **self.info()})
        for destination in self._destinations():
            try:
                self.sock.sendto(message, destination)
            except OSError:
                pass

    def _announce(self):
        searching = self.searching
        while not self._stop.is_set():
            wanted = self._wanted()
            asked = self._asked is not None and time.monotonic() - self._asked < EXPIRE
            if self._queries:
                self._queries -= 1
                self.send("query")
            elif wanted or asked:
                self.send("announce", wanted)
            self._expire()
            if searching != self.searching:
                searching = not searching
                if self.on_change:
                    self.on_change()
            self._wake.wait(1 if self._queries else INTERVAL)
            self._wake.clear()

    def _receive(self):
        while not self._stop.is_set():
            try:
                data, (address, _port) = self.sock.recvfrom(4096)
            except OSError:
                return
            try:
                note = json.loads(data)
            except ValueError:
                continue
            if not isinstance(note, dict) or note.get("app") != "homemesh" or not is_lan(address):
                continue
            pid, name = str(note.get("id")), str(note.get("name"))
            port = note.get("port")
            if not ID_RE.match(pid) or not NAME_RE.match(name) or not isinstance(port, int):
                continue
            if pid == self.info()["id"]:
                continue
            if note.get("searching") is not False:
                self._asked = time.monotonic()
            if note.get("t") == "query" and time.monotonic() - self._last_answer > 0.5:
                self._last_answer = time.monotonic()
                self.send("announce", self._wanted())
            entry = {"id": pid, "name": name, "user": str(note.get("user", ""))[:32],
                     "port": port, "ready": note.get("ready") is True, "ip": address,
                     "seen": time.monotonic()}
            with self.lock:
                old = self.seen.get(pid)
                self.seen[pid] = entry
                changed = old is None or any(old[k] != entry[k] for k in ("name", "ready", "ip", "port"))
            if changed and self.on_change:
                self.on_change()

    def _expire(self):
        now = time.monotonic()
        with self.lock:
            gone = [pid for pid, entry in self.seen.items() if now - entry["seen"] > EXPIRE]
            for pid in gone:
                del self.seen[pid]
        if gone and self.on_change:
            self.on_change()

    def nearby(self):
        with self.lock:
            return sorted(self.seen.values(), key=lambda entry: entry["name"])

    def close(self):
        self._stop.set()
        self._wake.set()
        self.sock.close()

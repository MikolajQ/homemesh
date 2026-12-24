"""Shared test setup: a throwaway home directory per test."""

import ctypes
import ctypes.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Messages in English whatever the system language (also for the child processes).
os.environ["LANGUAGE"] = "en"

KEY_PREFIX = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI"

# Tests that take long or go out to the real network: for before a release
# (make test), not for every package build (check() in the PKGBUILD sets this).
before_release = unittest.skipIf(os.environ.get("HOMEMESH_QUICK_TESTS"), "run before a release: make test")


def fake_key(char):
    return KEY_PREFIX + char * 43


def make_host_key(directory):
    key = Path(directory) / "host_ed25519"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    return key


class HomeTestCase(unittest.TestCase):
    """Runs with HOMEMESH_HOME in a temporary directory; never touches the real home."""

    name = "alfa"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="homemesh-test-"))
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.saved_env = dict(os.environ)
        host_key = make_host_key(self.tmp)
        os.environ.update({"HOMEMESH_HOME": str(self.home), "HOMEMESH_NAME": self.name,
                           "HOMEMESH_HOSTKEY": f"{host_key}.pub"})
        os.environ.pop("XDG_CONFIG_HOME", None)
        os.environ.pop("XDG_DATA_HOME", None)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved_env)
        shutil.rmtree(self.tmp, ignore_errors=True)


def card(pid_char, name, updated, key_char=None, user="ania"):
    key = fake_key(key_char or pid_char)
    return {"id": pid_char * 32, "name": name, "user": user, "home": f"/home/{user}",
            "userkey": key, "hostkey": key, "port": 22, "updated": updated, "version": "0.1.0"}


class LibSSH:
    """What Dolphin (kio-extras) sees: a connection with libssh, which reads
    ~/.ssh/config in its own way. Use: only where `available()`."""

    HOST, USER, IDENTITY = 0, 4, 6  # enum ssh_options_e

    @staticmethod
    def available():
        return bool(ctypes.util.find_library("ssh"))

    def __init__(self, host, config):
        self.lib = lib = ctypes.CDLL(ctypes.util.find_library("ssh"))
        pointer = ctypes.c_void_p
        lib.ssh_new.restype = pointer
        lib.ssh_get_error.restype = ctypes.c_char_p
        lib.ssh_options_set.argtypes = [pointer, ctypes.c_int, pointer]
        lib.ssh_options_get.argtypes = [pointer, ctypes.c_int, ctypes.POINTER(pointer)]
        lib.ssh_options_get_port.argtypes = [pointer, ctypes.POINTER(ctypes.c_uint)]
        lib.ssh_options_parse_config.argtypes = [pointer, ctypes.c_char_p]
        lib.ssh_userauth_publickey_auto.argtypes = [pointer, ctypes.c_char_p, ctypes.c_char_p]
        for name in ("ssh_get_error", "ssh_connect", "ssh_session_is_known_server", "ssh_disconnect", "ssh_free"):
            getattr(lib, name).argtypes = [pointer]
        lib.ssh_string_free_char.argtypes = [pointer]
        self.session = lib.ssh_new()
        lib.ssh_options_set(self.session, self.HOST, ctypes.c_char_p(host.encode()))
        if lib.ssh_options_parse_config(self.session, str(config).encode()) != 0:
            raise AssertionError(self.error())

    def error(self):
        return self.lib.ssh_get_error(self.session).decode()

    def option(self, which):
        value = ctypes.c_void_p()
        if self.lib.ssh_options_get(self.session, which, ctypes.byref(value)) != 0 or not value.value:
            return None
        text = ctypes.string_at(value.value).decode()
        self.lib.ssh_string_free_char(value)
        return text

    def port(self):
        value = ctypes.c_uint()
        self.lib.ssh_options_get_port(self.session, ctypes.byref(value))
        return value.value

    def log_in(self):
        """Raises unless the host is known and takes our key."""
        if self.lib.ssh_connect(self.session) != 0:
            raise AssertionError(f"connect: {self.error()}")
        try:
            if self.lib.ssh_session_is_known_server(self.session) != 1:  # SSH_KNOWN_HOSTS_OK
                raise AssertionError(f"host key not known: {self.error()}")
            if self.lib.ssh_userauth_publickey_auto(self.session, None, None) != 0:  # SSH_AUTH_SUCCESS
                raise AssertionError(f"key not accepted: {self.error()}")
        finally:
            self.lib.ssh_disconnect(self.session)

    def close(self):
        self.lib.ssh_free(self.session)

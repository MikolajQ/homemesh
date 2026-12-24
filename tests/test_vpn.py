"""Away from home: VPN addresses on cards, keys, SSH fallback and the route check."""

import os
import shutil
import socket
import subprocess
import sys
import time
import unittest

from support import ROOT, HomeTestCase, LibSSH, before_release, card

from homemesh import netroute, paths, render, state, vpn

LINKS = [
    {"ifname": "lo", "addr_info": [{"local": "127.0.0.1", "scope": "host"}]},
    {"ifname": "enp2s0", "addr_info": [{"local": "192.168.1.20", "scope": "global"},
                                       {"local": "fe80::1", "scope": "link"}]},
    {"ifname": "tailscale0", "addr_info": [{"local": "fd7a:115c:a1e0::11", "scope": "global"},
                                           {"local": "100.101.102.103", "scope": "global"}]},
    {"ifname": "tun0", "addr_info": [{"local": "201:abcd::1", "scope": "global"}]},
    {"ifname": "tun1", "addr_info": [{"local": "10.8.0.2", "scope": "global"}]},  # a work VPN
    {"ifname": "wwan0", "addr_info": [{"local": "100.70.1.2", "scope": "global"}]},  # mobile CGNAT
]


class DetectTest(unittest.TestCase):
    def setUp(self):
        os.environ.pop("HOMEMESH_TEST_VPN", None)

    def test_known_vpns_only_ipv4_first(self):
        self.assertEqual(vpn.addresses(LINKS), [
            {"addr": "100.101.102.103", "kind": "Tailscale"},
            {"addr": "fd7a:115c:a1e0::11", "kind": "Tailscale"},
            {"addr": "201:abcd::1", "kind": "Yggdrasil"}])

    def test_validate(self):
        good = [{"addr": "100.101.102.103", "kind": "Tailscale"}]
        self.assertEqual(vpn.validate(good), good)
        for bad in ([{"addr": "8.8.8.8", "kind": "Tailscale"}],
                    [{"addr": "100.101.102.103\nHost *", "kind": "Tailscale"}],
                    [{"addr": "100.101.102.103", "kind": "Evil\nName"}],
                    "100.101.102.103", [good[0]] * 5):
            with self.assertRaises(ValueError, msg=repr(bad)):
                vpn.validate(bad)


def link(name, *addresses):
    return {"ifname": name, "addr_info": [{"local": a, "scope": "global"} for a in addresses]}


class RememberTest(unittest.TestCase):
    """A VPN that is down at the moment stays on the card."""

    def setUp(self):
        os.environ.pop("HOMEMESH_TEST_VPN", None)
        self.memory = vpn.remember([], LINKS, now=1000)

    def addresses(self):
        return [item["addr"] for item in self.memory]

    def test_up_then_down(self):
        self.assertEqual(vpn.for_card(self.memory), vpn.addresses(LINKS))
        before = self.memory
        # At boot the interface is there a moment before its address.
        self.memory = vpn.remember(self.memory, [link("tailscale0")], now=2000)
        self.assertEqual(self.memory, before)
        self.memory = vpn.remember(self.memory, LINKS, now=3000)
        self.assertEqual(self.memory, before)

    def test_another_address_replaces_the_old_one_of_that_vpn(self):
        self.memory = vpn.remember(self.memory, [link("tailscale0", "100.64.0.9")], now=2000)
        self.assertEqual(self.addresses(), ["100.64.0.9", "201:abcd::1"])

    def test_one_that_is_up_goes_first(self):
        self.memory = vpn.remember(self.memory, [link("wg0", "10.9.0.2")], now=2000)
        self.assertEqual(self.addresses()[0], "10.9.0.2")  # SSH tries only the first
        self.assertEqual(len(self.memory), vpn.MAX_ADDRESSES)
        self.memory = vpn.remember(self.memory, [link("wg0", "10.9.0.2"), link("zt1", "10.8.0.2")], now=2000)
        self.assertEqual(len(self.memory), vpn.MAX_ADDRESSES)
        self.assertEqual(vpn.validate(vpn.for_card(self.memory)), vpn.for_card(self.memory))

    def test_forgotten_after_half_a_year(self):
        self.assertEqual(vpn.remember(self.memory, [], now=1000 + vpn.KEEP - 1), self.memory)
        self.assertEqual(vpn.remember(self.memory, [], now=1000 + vpn.KEEP), [])
        self.assertEqual(vpn.remember(self.memory, [], now=10), self.memory)  # a clock not set yet

    def test_seen_changes_once_a_day(self):
        self.assertEqual(vpn.remember(self.memory, LINKS, now=1000 + vpn.DAY - 1), self.memory)
        later = vpn.remember(self.memory, LINKS, now=1000 + vpn.DAY)
        self.assertEqual({item["seen"] for item in later}, {1000 + vpn.DAY})

    def test_the_same_address_on_another_interface(self):
        self.memory = vpn.remember(self.memory, [link("tun5", "201:abcd::1")], now=2000)
        self.assertEqual(self.addresses().count("201:abcd::1"), 1)

    def test_odd_memory_is_ignored(self):
        good = self.memory[0]
        odd = [None, "x", {}, {**good, "addr": "8.8.8.8"}, {**good, "kind": "Evil"}, {**good, "seen": None},
               {**good, "interface": 3}]
        self.assertEqual(vpn.remember(odd + [good], [], now=1000), [good])


class RenderTest(HomeTestCase):
    def test_fallback_block_and_key_sources(self):
        peer = dict(card("b", "beta", 10), vpn=[{"addr": "100.101.102.103", "kind": "Tailscale"}])
        with state.transaction() as st:
            state.merge(st, [peer, card("c", "gamma", 10)], {}, via="direct")
            render.apply(st)
        config = paths.ssh_config().read_text()
        match = f'Match host beta.local exec "{paths.route_command()} --vpn 100.101.102.103 beta.local 22"\n' \
                "    HostName 100.101.102.103\n    AddressFamily any\n"
        self.assertIn(match, config)
        self.assertLess(config.index(match), config.index("Host beta.local"))
        self.assertNotIn("Match host gamma.local", config)
        keys = paths.authorized_keys().read_text().splitlines()
        beta = next(line for line in keys if "homemesh:" + "b" * 32 in line)
        gamma = next(line for line in keys if "homemesh:" + "c" * 32 in line)
        self.assertIn(",127.0.0.0/8,100.101.102.103\",restrict", beta)
        self.assertNotIn("100.101.102.103", gamma)

    def away(self, **more):
        """beta, whose local address does not answer; what connects to it takes the VPN."""
        with listening_port() as server:
            port = server.getsockname()[1]
        peer = dict(card("b", "beta", 10), address="127.0.0.1", port=port,
                    vpn=[{"addr": "127.0.0.2", "kind": "Tailscale"}], **more)
        with state.transaction() as st:
            state.merge(st, [peer], {}, via="direct")
            render.apply(st)
        return port

    @unittest.skipUnless(shutil.which("ssh"), "needs OpenSSH")
    def test_openssh_takes_the_vpn(self):
        port = self.away()
        out = subprocess.run(["ssh", "-G", "-F", str(paths.ssh_config()), "beta.local"],
                             capture_output=True, text=True, check=True).stdout.splitlines()
        for line in ("hostname 127.0.0.2", f"port {port}", "user ania", f"hostkeyalias homemesh-{'b' * 32}",
                     f"identityfile {paths.identity()}", "connecttimeout 5", "stricthostkeychecking true"):
            self.assertIn(line, out)
        self.assertEqual(sum(line.startswith("identityfile ") for line in out), 1)

    @unittest.skipUnless(LibSSH.available(), "needs libssh")
    def test_dolphin_takes_the_vpn(self):
        port = self.away()
        session = LibSSH("beta.local", paths.ssh_config())
        self.addCleanup(session.close)
        self.assertEqual(session.option(LibSSH.HOST), "127.0.0.2")
        self.assertEqual(session.option(LibSSH.USER), "ania")
        self.assertEqual(session.option(LibSSH.IDENTITY), str(paths.identity()))
        self.assertEqual(session.port(), port)

    def test_known_hosts_has_the_addresses_ssh_connects_to(self):
        port = self.away()
        names = paths.known_hosts().read_text().split(" ")[0].split(",")
        plain = ["beta.local", "127.0.0.1", "127.0.0.2"]
        self.assertEqual(names, [f"homemesh-{'b' * 32}", *plain, *(f"[{name}]:{port}" for name in plain)])


def listening_port():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    return server


class RouteTest(unittest.TestCase):
    ROUTE = [sys.executable, str(ROOT / "helper" / "homemesh-route")]

    def route(self, *args):
        started = time.monotonic()
        code = subprocess.run(self.ROUTE + [str(arg) for arg in args], capture_output=True).returncode
        return code, time.monotonic() - started

    def test_answers_on_local_network(self):
        with listening_port() as server:
            self.assertEqual(self.route("127.0.0.1", server.getsockname()[1])[0], 0)

    def test_closed_port_is_away(self):
        with listening_port() as server:
            port = server.getsockname()[1]
        code, took = self.route("127.0.0.1", port)
        self.assertEqual(code, 1)

    @before_release  # asks the local network
    def test_unknown_name_is_away_quickly(self):
        code, took = self.route("nie-ma-takiego-komputera.local", 22)
        self.assertEqual(code, 1)
        self.assertLess(took, 3)

    def test_public_address_is_not_local(self):
        self.assertEqual(self.route("192.0.2.1", 22)[0], 1)  # TEST-NET, not a LAN address

    def test_the_vpn_when_away_and_in_that_vpn(self):
        with listening_port() as server:
            port = server.getsockname()[1]
            self.assertEqual(self.route("--vpn", "127.0.0.2", "127.0.0.1", port)[0], 1)  # at home
        self.assertEqual(self.route("--vpn", "127.0.0.2", "127.0.0.1", port)[0], 0)  # away

    def test_no_way_to_the_vpn_keeps_the_local_name_at_once(self):
        code, took = self.route("--vpn", "192.0.2.1", "nie-ma-takiego-komputera.local", 22)
        self.assertEqual(code, 1)
        self.assertLess(took, 0.8)  # without even looking the name up
        code, took = self.route("--any", "192.0.2.1", 22)
        self.assertEqual(code, 1)
        self.assertLess(took, 0.8)  # rather than waiting 2.5 s for an answer that cannot come

    def test_wrong_arguments(self):
        for args in (["--vpn", "127.0.0.2", "x"], ["--vpn", "127.0.0.2", "--any", "x", "22"], ["x", "y"]):
            self.assertEqual(self.route(*args)[0], 2)


class NetrouteTest(unittest.TestCase):
    def test_the_kernel_knows(self):
        for address in ("127.0.0.1", "127.0.0.9", "::1"):
            self.assertTrue(netroute.routed(address), address)
        # TEST-NET-1 and Yggdrasil's range: the default route at most.
        for address in ("192.0.2.1", "200:1::1", "not an address", ""):
            self.assertFalse(netroute.routed(address), address)

    def test_without_netlink_the_address_is_tried(self):
        saved = netroute.socket.socket
        self.addCleanup(setattr, netroute.socket, "socket", saved)

        def refuse(*args):
            raise PermissionError("no netlink in this sandbox")
        netroute.socket.socket = refuse
        self.assertTrue(netroute.routed("192.0.2.1"))


if __name__ == "__main__":
    unittest.main()

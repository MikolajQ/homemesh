"""Waking a sleeping screen: the order of ways, the lid, and the Wayland messages."""

import os
import socket
import struct
import tempfile
import threading
from unittest import mock

from support import HomeTestCase

from homemesh import wake

ON, OFF = (("eDP-1",), ()), ((), ("eDP-1",))


class WakerTest(HomeTestCase):
    def wake(self, helps, lid=False, seen=ON):
        """What was done, for a screen that `helps` turns on."""
        done, waker = [], wake.Waker({"WAYLAND_DISPLAY": "w", "XDG_CURRENT_DESKTOP": "labwc"})

        def act(method, *arguments):
            done.append((method, *arguments))
            if method == "nudge" and helps == "no pointer":
                raise OSError
        with mock.patch.object(waker, "_wayland", side_effect=act), \
                mock.patch("homemesh.wake.NUDGED", 0.05), mock.patch("homemesh.wake.TURNED_ON", 0.05), \
                mock.patch("homemesh.wake.lid_closed", return_value=lid), \
                mock.patch("homemesh.screen.monitors", side_effect=lambda: seen if done[-1][0] == helps or
                           (helps == "no pointer" and done[-1][0] == "power") else OFF):
            woke = waker.wake()
            waker.close()
        return woke, done

    def test_a_nudge_is_enough(self):
        self.assertEqual(self.wake("nudge", lid=True), (True, [("nudge",)]))

    def test_turned_on_directly(self):
        self.assertEqual(self.wake("power"), (True, [("nudge",), ("power", True)]))
        self.assertEqual(self.wake("no pointer"), (True, [("nudge",), ("power", True)]))

    def test_off_again_behind_a_closed_lid(self):
        self.assertEqual(self.wake("power", lid=True)[1], [("nudge",), ("power", True), ("power", False)])
        docked = (("HDMI-A-1", "eDP-1"), ())  # someone may be using the other monitor
        self.assertEqual(self.wake("power", lid=True, seen=docked)[1], [("nudge",), ("power", True)])

    def test_nothing_helps(self):
        self.assertEqual(self.wake("nothing", lid=True), (False, [("nudge",), ("power", True)]))

    def test_lid(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch("homemesh.wake.LID", f"{folder}/*"):
            self.assertFalse(wake.lid_closed())
            for state in ("open", "closed"):
                with open(f"{folder}/state", "w") as f:
                    f.write(f"state:      {state}\n")
                self.assertEqual(wake.lid_closed(), state == "closed")


class WaylandTest(HomeTestCase):
    """The client against a stand-in compositor that reads what it is sent."""

    def talk(self, use, interfaces, answer_sync=True):
        got = []
        with tempfile.TemporaryDirectory() as folder:
            server = socket.socket(socket.AF_UNIX)
            server.bind(os.path.join(folder, "w"))
            server.listen(1)

            def serve():
                client, _address = server.accept()
                with client, client.makefile("rb") as stream:
                    while len(head := stream.read(8)) == 8:
                        target, word = struct.unpack("=II", head)
                        opcode, arguments = word & 0xFFFF, stream.read((word >> 16) - 8)
                        if (target, opcode) == (1, 1):
                            for number, name in enumerate(interfaces, 1):
                                text = name.encode() + b"\0"
                                body = struct.pack("=II", number, len(text)) + text + bytes(-len(text) % 4) \
                                    + struct.pack("=I", 4)
                                client.sendall(struct.pack("=II", 2, (8 + len(body)) << 16) + body)
                        elif (target, opcode) == (1, 0):
                            if not answer_sync:
                                return
                            client.sendall(struct.pack("=II", *struct.unpack("=I", arguments), 12 << 16) + bytes(4))
                        else:
                            got.append((target, opcode, arguments))
            thread = threading.Thread(target=serve, daemon=True)
            thread.start()
            try:
                client = wake.Wayland({"WAYLAND_DISPLAY": "w", "XDG_RUNTIME_DIR": folder})
                try:
                    result = use(client)
                finally:
                    client.close()
            finally:
                thread.join(5)
                server.close()
        return result, got

    def test_nudge(self):
        result, got = self.talk(lambda c: c.nudge(), ["wl_seat", "zwlr_virtual_pointer_manager_v1"])
        self.assertTrue(result)
        self.assertEqual(got[0][:2], (2, 0))  # bind, of the second global
        self.assertEqual(struct.unpack("=I", got[0][2][:4]), (2,))
        moves = [struct.unpack("=Iii", arguments)[1:] for _target, opcode, arguments in got[2:] if len(arguments) == 12]
        self.assertEqual(moves, [(256, 0), (-256, 0)])  # and back where it was

    def test_power_of_every_monitor(self):
        result, got = self.talk(lambda c: c.power(True), ["wl_output", "zwlr_output_power_manager_v1", "wl_output"])
        self.assertTrue(result)
        self.assertEqual([arguments for _target, _opcode, arguments in got if len(arguments) == 4],
                         [struct.pack("=I", 1)] * 2)

    def test_a_compositor_without_them(self):
        self.assertEqual(self.talk(lambda c: (c.nudge(), c.power(True)), ["wl_output"]), ((False, False), []))

    def test_a_compositor_that_hangs_up_or_is_not_there(self):
        with self.assertRaises(OSError):
            self.talk(lambda c: None, [], answer_sync=False)
        with self.assertRaises(OSError):
            wake.Wayland({"WAYLAND_DISPLAY": "nope", "XDG_RUNTIME_DIR": "/nonexistent"})

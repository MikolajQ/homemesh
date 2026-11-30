"""The screen: pictures in, the protocol, and fitting the pace to the network."""

import io
import json
import sys
import threading
from unittest import mock

from support import ROOT, HomeTestCase, card

from homemesh import screen, share, state


def pixels(width, height, value):
    return bytes([value % 256, 40, 200]) * (width * height)


class FakeGrabber:
    name = "fake"

    def __init__(self, frames):
        self.frames, self.closed = list(frames), False

    def grab(self):
        value = self.frames.pop(0) if len(self.frames) > 1 else self.frames[0]
        return pixels(64, 40, value), 64, 40, 64 * 3

    def close(self):
        self.closed = True


def answers(data):
    out = []
    while data:
        assert data.startswith(screen.MARK), data[:30]
        line, _sep, data = data.partition(b"\n")
        header = json.loads(line[len(screen.MARK):])
        if "size" in header:
            header["jpeg"], data = data[:header["size"]], data[header["size"]:]
        out.append(header)
    return out


class ServeTest(HomeTestCase):
    def serve(self, requests, grabber):
        out = io.BytesIO()
        stdin = io.BytesIO(b"".join(json.dumps(r).encode() + b"\n" for r in requests))
        with mock.patch("homemesh.desktop.find", return_value={"WAYLAND_DISPLAY": "w", "HOME": "/h"}), \
                mock.patch("homemesh.screen.open_grabber", return_value=grabber), \
                mock.patch("homemesh.screen.Sign") as sign:
            code = screen.serve(stdin, out)
        return code, answers(out.getvalue()), sign

    def test_pictures_and_same(self):
        with state.transaction() as st:
            state.merge(st, [card("b", "beta", 10)], {}, via="direct")
        grabber = FakeGrabber([1, 1, 2])
        code, got, sign = self.serve([{"from": "beta"}, {"scale": 1.0, "quality": 80},
                                      {"scale": 1.0, "quality": 80}, {"scale": 0.5, "quality": 50}], grabber)
        self.assertEqual(code, 0)
        self.assertEqual(got[0], {"ok": True, "backend": "fake"})
        self.assertEqual((got[1]["width"], got[1]["height"]), (64, 40))
        self.assertTrue(got[1]["jpeg"].startswith(b"\xff\xd8"))
        self.assertTrue(got[2]["same"])
        self.assertEqual((got[3]["width"], got[3]["height"], got[3]["screen"]), (32, 20, [64, 40]))
        self.assertEqual(sign.call_args[0][1], "beta")  # the notification names who looks
        sign.return_value.close.assert_called_once()
        self.assertTrue(grabber.closed)

    def test_off_here(self):
        with state.transaction() as st:
            st["share"] = dict(share.default(), screen=False)
        code, got, _sign = self.serve([{}], FakeGrabber([1]))
        self.assertEqual((code, got), (share.REFUSED, [{"error": "off"}]))

    def test_what_is_missing(self):
        out = io.BytesIO()
        with mock.patch("homemesh.desktop.find", return_value={"WAYLAND_DISPLAY": "w"}), \
                mock.patch("homemesh.screen.missing", return_value=["grim"]), \
                mock.patch("homemesh.screen.backend", return_value="grim"):
            code = screen.serve(io.BytesIO(b"{}\n"), out)
        self.assertEqual(code, 1)
        self.assertEqual(answers(out.getvalue())[0]["missing"], ["grim"])


class PictureTest(HomeTestCase):
    def test_ppm(self):
        raw = b"P6\n# grim\n2 1\n255\n" + bytes([1, 2, 3, 4, 5, 6])
        self.assertEqual(screen.parse_ppm(raw), (bytes([1, 2, 3, 4, 5, 6]), 2, 1))

    def test_x11_pixels(self):
        bgrx = bytes([3, 2, 1, 0, 6, 5, 4, 0])  # two pixels, padded rows of 8
        self.assertEqual(screen.bgrx_to_rgb(bgrx, 2, 1, 8), bytes([1, 2, 3, 4, 5, 6]))
        padded = bgrx[:4] + b"\0" * 4 + bgrx[4:] + b"\0" * 4
        self.assertEqual(screen.bgrx_to_rgb(padded, 1, 2, 8), bytes([1, 2, 3, 4, 5, 6]))

    def test_backends(self):
        self.assertEqual(screen.backend({"DISPLAY": ":0", "XDG_SESSION_TYPE": "x11"}), "x11")
        wayland = {"WAYLAND_DISPLAY": "wayland-0", "XDG_SESSION_TYPE": "wayland"}
        self.assertEqual(screen.backend(dict(wayland, XDG_CURRENT_DESKTOP="GNOME")), "portal")
        self.assertEqual(screen.backend(dict(wayland, XDG_CURRENT_DESKTOP="KDE")), "spectacle")
        self.assertEqual(screen.backend(dict(wayland, XDG_CURRENT_DESKTOP="LXQt:labwc:wlroots")), "grim")


class PaceTest(HomeTestCase):
    def test_a_slow_network_gets_smaller_then_fewer_pictures(self):
        pace = screen.Pace()
        for _ in range(len(screen.LEVELS)):
            pace.learn(2.0)
        self.assertEqual(pace.next(), screen.LEVELS[-1])
        self.assertGreater(pace.interval, 1.0)
        for _ in range(20):
            pace.learn(30.0)
        self.assertEqual(pace.interval, screen.SLOWEST)

    def test_a_fast_network_gets_more_then_better_ones(self):
        pace = screen.Pace()
        pace.level, pace.interval = 3, 2.0
        for _ in range(30):
            pace.learn(0.001)
        self.assertEqual((pace.level, pace.interval), (0, screen.FASTEST))

    def test_never_larger_than_the_window(self):
        self.assertEqual(screen._level({"scale": 1.0, "quality": 80, "fit": 960}, 1920), (0.5, 80))
        self.assertEqual(screen._level({"scale": 1.0, "quality": 80, "fit": 4000}, 1920), (1.0, 80))
        self.assertEqual(screen._level({"scale": 1.0, "fit": 10}, 1920)[0], screen.LEVELS[-1][0])
        self.assertEqual(screen._level({"scale": 7, "quality": 5}, 1920), (1.0, 70))


class ViewerTest(HomeTestCase):
    """The viewer against a stand-in for `ssh … homemesh screen-serve`: a real
    screen-serve in another process, with a fake grabber and a chatty login."""

    SERVER = """
import sys
sys.path.insert(0, {root!r})
from unittest import mock
sys.stdout.buffer.write(b"Welcome to fish\\n"); sys.stdout.flush()
from homemesh import screen
class G:
    name = "fake"
    n = 0
    def grab(self):
        self.n += 1
        return bytes([self.n % 3 * 90, 10, 10]) * 640 * 400, 640, 400, 640 * 3
    def close(self): pass
with mock.patch("homemesh.desktop.find", return_value={{"WAYLAND_DISPLAY": "w"}}), \\
        mock.patch("homemesh.screen.open_grabber", return_value=G()), mock.patch("homemesh.screen.Sign"):
    sys.exit(screen.serve())
"""

    def test_pictures_arrive_until_stopped(self):
        got, ended = [], threading.Event()
        command = [sys.executable, "-c", self.SERVER.format(root=str(ROOT))]

        def picture(jpeg, info):
            got.append((jpeg, info))
            if len(got) == 3:
                viewer.stop()

        def end(error):
            got.append(("end", error))
            ended.set()
        with mock.patch("homemesh.remote.command", return_value=command):
            viewer = screen.Viewer("beta.local", card("b", "beta", 10), "alfa", picture, end, lambda: 320)
            viewer.pace.interval = 0.05
            threading.Thread(target=viewer.run, daemon=True).start()
            self.assertTrue(ended.wait(30))
        pictures = [item for item in got if item[0] != "end"]
        self.assertEqual(len(pictures), 3)
        self.assertTrue(all(jpeg.startswith(b"\xff\xd8") for jpeg, _info in pictures))
        self.assertEqual(pictures[0][1]["width"], 320)  # the window is 320 wide: half of 640
        self.assertEqual(got[-1], ("end", None))

    def test_refusal_is_explained(self):
        script = ("import sys; sys.stdin.readline(); sys.stdout.buffer.write(b'HOMEMESH-SCREEN "
                  "{\"error\": \"missing\", \"missing\": [\"grim\"]}\\n'); sys.exit(1)")
        ended = []
        with mock.patch("homemesh.remote.command", return_value=[sys.executable, "-c", script]):
            screen.Viewer("beta.local", card("b", "beta", 10), "alfa", lambda *a: None, ended.append).run()
        self.assertIn("beta lacks grim", ended[0])

"""The screen: pictures in, the protocol, and fitting the pace to the network."""

import io
import json
import os
import sys
import tempfile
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

    def asleep(self, requests, seen, grabs, wakes=()):
        """Serve with a scripted grabber (None: it fails) and scripted monitors."""
        class Grabber(FakeGrabber):
            def grab(self):
                value = self.frames.pop(0)
                if value is None:
                    raise screen.Unavailable("failed", detail="no supported format found")
                return pixels(64, 40, value), 64, 40, 64 * 3
        grabber, seen = Grabber(grabs), list(seen)
        with mock.patch("homemesh.screen.monitors", side_effect=lambda: seen.pop(0)), \
                mock.patch("homemesh.wake.Waker") as waker:
            waker.return_value.wake.side_effect = wakes
            code, got, _sign = self.serve([{}] + requests, grabber)
        self.assertEqual(waker.return_value.wake.call_count, len(wakes))
        waker.return_value.close.assert_called_once()
        self.assertEqual((seen, grabber.frames), ([], []))  # and no screenshots in between
        return code, got[1:]

    def test_a_screen_that_is_off_is_waited_for(self):
        on, off = (("eDP-1",), ()), ((), ("eDP-1",))
        code, got = self.asleep([{"waits": True}] * 5, [off, off, on], [1, None, 1, 1])
        self.assertEqual(code, 0)
        self.assertIn("jpeg", got[0])
        self.assertTrue(got[1]["asleep"] and got[2]["asleep"] and "same" not in got[3])
        self.assertIn("jpeg", got[3])  # the same picture as before, but sent again
        self.assertTrue(got[4]["same"])

    def test_waking_it(self):
        on, off = (("eDP-1",), ()), ((), ("eDP-1",))
        look, wake = {"waits": True}, {"waits": True, "wake": True}
        # not while it is on; then a wake that fails; then one that works
        code, got = self.asleep([wake, look, wake, look, wake], [off, off, off, on], [1, None, 1], [False, True])
        self.assertEqual(code, 0)
        self.assertEqual([answer.get("failed") for answer in got], [None, False, True, False, None])
        self.assertIn("jpeg", got[4])

    def test_an_older_viewer_hears_that_the_screen_is_off(self):
        code, got = self.asleep([{}], [((), ("eDP-1",))], [None])
        self.assertEqual((code, got), (1, [{"error": "failed", "detail": "its screen is off"}]))

    def test_a_failure_with_the_screen_on_stays_one(self):
        for seen in ((("eDP-1",), ()), (("DP-1",), ("eDP-1",)), ((), ())):
            code, got = self.asleep([{"waits": True}], [seen], [None])
            self.assertEqual((code, got), (1, [{"error": "failed", "detail": "no supported format found"}]))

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


class MonitorsTest(HomeTestCase):
    def test_what_the_kernel_says(self):
        with tempfile.TemporaryDirectory() as drm, mock.patch("homemesh.screen.DRM", drm):
            self.assertEqual(screen.monitors(), ((), ()))
            self.assertFalse(screen.all_off(screen.monitors()))
            for name, status, dpms in (("card1-eDP-1", "connected", "Off"), ("card1-HDMI-A-1", "connected", "On"),
                                       ("card1-DP-1", "disconnected", "Off"), ("card1", None, None),
                                       ("renderD128", None, None), ("version", None, None)):
                os.mkdir(os.path.join(drm, name))
                for file, text in (("status", status), ("dpms", dpms)):
                    if text:
                        with open(os.path.join(drm, name, file), "w") as f:
                            f.write(text + "\n")
            self.assertEqual(screen.monitors(), (("HDMI-A-1",), ("eDP-1",)))
            self.assertFalse(screen.all_off(screen.monitors()))
            with open(os.path.join(drm, "card1-HDMI-A-1", "dpms"), "w") as f:
                f.write("Off\n")
            self.assertTrue(screen.all_off(screen.monitors()))
        with mock.patch("homemesh.screen.DRM", drm):  # gone: a kernel without it
            self.assertEqual(screen.monitors(), ((), ()))


class GrimTest(HomeTestCase):
    """grim with several monitors; `broken`: it fails when asked for all of them."""

    def grab(self, seen, broken, times=1):
        calls = []

        def run(command, _env, _timeout):
            calls.append(command[1:-3])
            if broken and "-o" not in command:
                raise screen.Unavailable("failed", detail="no supported format found")
            wide, tall = {"DP-1": (2, 1), "DP-2": (1, 2)}.get(command[2], (3, 2))
            return b"P6\n%d %d\n255\n" % (wide, tall) + bytes([wide]) * (wide * tall * 3)
        grim = screen.Grim({})
        with mock.patch("homemesh.screen.monitors", return_value=seen), \
                mock.patch("homemesh.screen._run", side_effect=run):
            for _ in range(times):
                got = grim.grab()
        return got, calls

    def test_monitors_that_are_on_are_shown_when_another_is_off(self):
        got, calls = self.grab((("DP-1", "DP-2"), ("eDP-1",)), True, times=2)
        self.assertEqual(calls, [[], ["-o", "DP-1"], ["-o", "DP-2"], ["-o", "DP-1"], ["-o", "DP-2"]])
        self.assertEqual(got, (bytes([2] * 6 + [1] * 3 + [0] * 6 + [1] * 3), 3, 2, 9))

    def test_all_at_once_when_grim_can(self):
        got, calls = self.grab((("DP-1", "DP-2"), ("eDP-1",)), False, times=2)  # the lid's monitor left the desktop
        self.assertEqual((got[1:3], calls), ((3, 2), [[], []]))

    def test_nothing_to_show(self):
        for seen in (((), ("eDP-1",)), (("DP-1",), ()), ((), ())):
            with self.assertRaises(screen.Unavailable):
                self.grab(seen, True)

    def test_a_screen_that_turns_on_just_then(self):
        grim, answers = screen.Grim({}), [screen.Unavailable("failed"), b"P6\n1 1\n255\nabc"]
        off, on = ((), ("eDP-1",)), (("eDP-1",), ())
        with mock.patch("homemesh.screen.monitors", side_effect=[off, on, on]), \
                mock.patch("homemesh.screen._run", side_effect=answers):
            self.assertEqual(grim.grab(), (b"abc", 1, 1, 3))

    def test_a_program_that_hangs_or_fails(self):
        for command in (["sleep", "5"], ["sh", "-c", "echo broken >&2; exit 1"]):
            with self.assertRaises(screen.Unavailable) as caught:
                screen._run(command, None, 0.3)
            self.assertEqual(caught.exception.reason, "failed")
            self.assertTrue(caught.exception.detail)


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

    REFUSED = "import sys; sys.stderr.write('x@beta.local: Permission denied (publickey).\\n'); sys.exit(255)"

    def test_a_refused_key_is_tried_once_more_after_our_letters(self):
        picture = ("import sys; r = sys.stdin.readline; w = sys.stdout.buffer; r()\n"
                   "def say(h, p=b''): w.write(b'HOMEMESH-SCREEN ' + h + b'\\n' + p); w.flush()\n"
                   "say(b'{\"ok\": true}'); r(); say(b'{\"size\": 3, \"width\": 1, \"height\": 1}', b'abc'); r()")
        for settled, scripts in ((True, [self.REFUSED, picture]), (True, [self.REFUSED, self.REFUSED]),
                                 (False, [self.REFUSED])):
            got, commands = [], [[sys.executable, "-c", script] for script in scripts]
            with mock.patch("homemesh.remote.command", side_effect=commands) as command, \
                    mock.patch("homemesh.remote.settle", return_value=settled) as settle:
                viewer = screen.Viewer("beta.local", card("b", "beta", 10), "alfa",
                                       lambda jpeg, _info: (got.append(jpeg), viewer.stop()), got.append)
                viewer.run()
            self.assertEqual((command.call_count, settle.call_count), (len(scripts), 1))
            if picture in scripts:
                self.assertEqual(got, [b"abc", None])
            else:
                self.assertEqual(len(got), 1)
                self.assertIn("beta is on, but did not accept this computer's key", got[0])

    ASLEEP = ("import sys; r = sys.stdin.readline; w = sys.stdout.buffer; r()\n"
              "def say(h, p=b''): w.write(b'HOMEMESH-SCREEN ' + h + b'\\n' + p); w.flush()\n"
              "say(b'{\"ok\": true}'); r(); say(b'{\"asleep\": true}'); r()\n"
              "say(b'{\"size\": 3, \"width\": 1, \"height\": 1}', b'abc'); r()")

    def test_wake_is_asked_for_at_once_and_once(self):
        got = []
        with mock.patch("homemesh.remote.command", return_value=[sys.executable, "-c", self.ASLEEP]), \
                mock.patch("homemesh.screen.ASLEEP", 30):  # the picture must not wait for that
            viewer = screen.Viewer("beta.local", card("b", "beta", 10), "alfa",
                                   lambda jpeg, _info: (got.append(jpeg), viewer.stop()), got.append,
                                   on_asleep=lambda failed: (got.append(failed), viewer.wake()))
            thread = threading.Thread(target=viewer.run, daemon=True)
            thread.start()
            thread.join(10)
        self.assertEqual((got[0], got[-1], viewer.waking), (False, None, False))
        self.assertEqual(len(got), 3)

    def test_a_screen_that_is_off_then_on(self):
        got = []
        with mock.patch("homemesh.remote.command", return_value=[sys.executable, "-c", self.ASLEEP]), \
                mock.patch("homemesh.screen.ASLEEP", 0.05):
            viewer = screen.Viewer("beta.local", card("b", "beta", 10), "alfa",
                                   lambda jpeg, _info: (got.append(jpeg), viewer.stop()),
                                   got.append, on_asleep=lambda _failed: got.append("asleep"))
            viewer.run()
        self.assertEqual(got, ["asleep", b"abc", None])

    def test_one_picture_of_a_screen_that_is_off(self):
        with mock.patch("homemesh.remote.command", return_value=[sys.executable, "-c", self.ASLEEP]), \
                mock.patch("homemesh.screen.ASLEEP", 0.05):
            self.assertEqual(screen.snapshot("beta.local", card("b", "beta", 10), "alfa", 20),
                             (None, "The screen of beta is off."))

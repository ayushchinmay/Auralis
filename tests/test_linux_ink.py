"""The regular suite never opens a real display or a desktop accessibility bus."""

from io import BytesIO
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

from skyfall.audit import public_row, timings
from skyfall.config import load_config, validate_config
from skyfall.linux_ink import Layer, X11Guide, current, indicator
from skyfall.linux_paint import badge_top, canvas, dart_position, describe, paint
from skyfall.ollama import ProbeError
from skyfall.session import Session
from skyfall.tabs import Strip


class GuideTests(unittest.TestCase):
    def test_paired_dismissal_evidence_requires_complete_matching_sweeps(self):
        from benchmarks.compare_linux_stop import REPORT, VERSIONS, compare
        data = json.loads(REPORT.read_text())
        scores = compare(data)
        for version in VERSIONS:
            batch = data[version]
            self.assertEqual(scores[version]["standard"]["n"], 24)
            self.assertEqual(scores[version]["instant"]["n"], 24)
            rows = batch["rows"]
            for change in (dict(recovered=False), dict(wheel_sha256="wrong"),
                           dict(rows=rows[1:]), dict(rows=[rows[1], *rows[1:]]),
                           dict(rows=[[*rows[0][:4], float("nan")], *rows[1:]])):
                with self.assertRaises(RuntimeError):
                    compare({**data, version: {**batch, **change}})

    def test_event_watch_cancels_on_input_or_broken_connection(self):
        for condition in (1, 2, 3, 4, 8):
            layer = Layer(Mock(), Mock())
            layer.activity, layer.clear = Mock(), Mock()
            glib = Mock(IO_IN=1, IO_HUP=2, IO_ERR=4, IO_NVAL=8, PRIORITY_HIGH=-100)
            glib.io_add_watch.return_value = 39
            layer.activity.connection.fileno.return_value = 17
            layer.watch_activity(glib)
            fd, priority, mask, ready = glib.io_add_watch.call_args.args
            self.assertEqual((fd, priority, mask), (17, -100, 15))
            self.assertTrue(ready(fd, 1))
            self.assertEqual(layer.watch, 39)
            layer.activity.verify.reset_mock()
            layer.activity.verify.side_effect = ProbeError("tabs_cancelled")
            self.assertFalse(ready(fd, condition))
            self.assertEqual(layer.activity.verify.call_count, int(condition == 1))
            self.assertIsNone(layer.watch)
            layer.clear.assert_called_once_with()

    def test_old_watch_cannot_cancel_replacement_overlay(self):
        layer = Layer(Mock(), Mock())
        layer.activity = old = Mock()
        glib = Mock(IO_IN=1, IO_HUP=2, IO_ERR=4, IO_NVAL=8)
        glib.io_add_watch.return_value = 12
        layer.watch_activity(glib)
        ready = glib.io_add_watch.call_args.args[-1]
        events = []
        glib.source_remove.side_effect = lambda source: events.append(source)
        old.close.side_effect = lambda: events.append("close")
        with patch.dict("sys.modules", {"gi.repository": SimpleNamespace(GLib=glib)}), \
                patch("skyfall.linux_ink.signal.alarm", create=True):
            layer.clear()
        self.assertEqual(events, [12, "close"])
        layer.activity, layer.watch = Mock(), 13
        self.assertFalse(ready(17, 2))
        self.assertEqual(layer.watch, 13)
        layer.activity.close.assert_not_called()

    def test_caption_clears_bottom_and_top_edge_pointer(self):
        for y in (0, 24, 80, 166, 180):
            for progress in (0, .25, .5, .75, 1):
                _, tip, _, sy = dart_position(80, y+10, 240, 200, progress)
                top = badge_top(y, 20, 200, 50, tip, sy)
                self.assertIsNotNone(top)
                self.assertTrue(3 <= top <= 147)
                self.assertTrue(top+50 <= y or top >= y+20)
                self.assertTrue(top+50 <= tip+min(-7, sy*36) or top >= tip+max(7, sy*36))
        self.assertIsNone(badge_top(2, 36, 40, 28, 10, 1))

    def test_rendered_edge_captions_and_pointer_have_separate_pixels(self):
        try:
            import cairo
        except ImportError:
            self.skipTest("Requires PyCairo in the Linux overlay lab")
        from skyfall import linux_paint
        for x in (0, 210, 420):
            for y in (0, 140, 280):
                box = (x, y, 180, 20)
                bounds = canvas(600, 300, box)
                args = (bounds, box, "Button", "point", 1)
                with patch.object(linux_paint, "pointer"):
                    label = paint(*args, name="Print", state="Selected")
                with patch.object(linux_paint, "badge_top", return_value=None):
                    dart = paint(*args)
                self.assertEqual(label.get_format(), cairo.FORMAT_ARGB32)
                import sys
                alpha = 3 if sys.byteorder == "little" else 0
                a, b = (bytes(s.get_data())[alpha::4] for s in (label, dart))
                self.assertGreater(a.count(255), 4000)
                self.assertGreater(b.count(255), 200)
                self.assertFalse(any(i and j for i, j in zip(a, b)))

    def test_only_fixed_names_and_states_in_captions(self):
        self.assertEqual(describe("Button", "Personal report", None, None, False, False), ("Button", None))
        self.assertEqual(describe("Button", "Print\nDelete", None, None, False, False), ("Button", None))
        self.assertEqual(describe("Button", "print...", None, None, False, False), ("Print button", None))
        self.assertEqual(describe("Tab", "Preview", "Selected", (2, 3), False, False),
                         ("Step 2 of 3", "Preview tab · Selected"))
        self.assertEqual(describe("Checkbox", "Grid", "Checked", None, True, False),
                         ("Possible checkbox", None))
        self.assertEqual(describe("Checkbox", "Grid", "Checked", None, False, True),
                         ("AI suggestion · checkbox", None))

    def test_state_uses_role_and_skips_uncertain_controls(self):
        api = SimpleNamespace(StateType=SimpleNamespace(CHECKED=1, SELECTED=2, INDETERMINATE=3))
        node = Mock()
        for request in ({"index": 1}, {"role": "button"}, {"role": "checkbox", "inferred": True},
                        {"role": "tab", "short": {}}):
            self.assertIsNone(indicator(api, node, request))
        node.get_state_set.assert_not_called()
        for role, states, expected in (("checkbox", {1, 3}, "Mixed"), ("radio", {1}, "Selected"),
                                       ("checkbox", set(), "Unchecked"), ("tab", {1}, "Not selected"),
                                       ("checkbox", {1}, "Checked"), ("tab", {2}, "Selected")):
            node.get_state_set.return_value.contains.side_effect = states.__contains__
            self.assertEqual(indicator(api, node, {"role": role}), expected)
        node.get_name.assert_not_called()

    def test_motion_config_migrates_without_changing_safety(self):
        config = load_config(Path("config.yaml"))
        safety = config["safety"].copy()
        del config["overlay"]
        self.assertEqual(validate_config(config)["overlay"], {"motion": "standard", "task_badge": True})
        for invalid in ("yes", None, 1):
            with self.assertRaisesRegex(ValueError, "overlay.task_badge"):
                validate_config(dict(config, overlay={"motion": "instant", "task_badge": invalid}))
        for mode in ("instant", "fast", "standard", "slow"):
            config["overlay"]["motion"] = mode
            self.assertEqual(validate_config(config)["safety"], safety)
        for invalid in (None, [], {}, {"motion": 0}, {"motion": "custom"}, {"motion": []}):
            with self.assertRaisesRegex(ValueError, "overlay.motion"):
                validate_config(dict(config, overlay=invalid))

    @patch.object(X11Guide, "available", return_value=True)
    def test_drawing_is_still_cancellable_and_motion_is_child_local(self, _):
        for reply in (b"cleared\n", b"scheduled\n"):
            guide = X11Guide(SimpleNamespace(motion="slow"))
            child = MagicMock(stdin=BytesIO(), stdout=BytesIO(b"scheduled\ndrawing\n" + reply))
            child.poll.return_value = None
            with (patch("subprocess.Popen", return_value=child) as launch,
                  patch.dict(os.environ, OCU_GUIDE_MOTION="instant"),
                  patch("select.select", return_value=([1], [], []))):
                self.assertEqual(guide.show({"tool": "ring"}), "scheduled")
                self.assertEqual(launch.call_args.kwargs["env"]["OCU_GUIDE_MOTION"], "slow")
                self.assertEqual(os.environ["OCU_GUIDE_MOTION"], "instant")
                self.assertFalse(guide.showing())
                self.assertTrue(guide.active)
                if reply.startswith(b"cleared"):
                    guide.dismiss()
                    self.assertFalse(guide.active)
                    self.assertTrue(child.stdin.getvalue().endswith(b"null\n"))
                else:
                    self.assertTrue(guide.showing())

    @patch("sys.platform", "linux")
    def test_local_display_only(self):
        guide = X11Guide()
        invalid = ({}, {"DISPLAY": "localhost:10.0"}, {"DISPLAY": ":1.2"},
                   {"DISPLAY": ":1", "WAYLAND_DISPLAY": "wayland-1"},
                   {"DISPLAY": ":1", "XDG_SESSION_TYPE": "wayland"},
                   {"DISPLAY": ":1", "SSH_CONNECTION": "remote"})
        for env in invalid:
            with patch.dict(os.environ, env, clear=True), patch("subprocess.Popen") as start:
                self.assertEqual(guide.show({}), "preview")
                start.assert_not_called()
        with patch.dict(os.environ, {"DISPLAY": ":12.0"}, clear=True):
            self.assertTrue(guide.available())

    @patch.object(X11Guide, "available", return_value=True)
    def test_pipe_timeout_and_unexpected_reply_close_only_the_child(self, _):
        for ready, line in (([], b""), ([1], b"cleared\n"), ([1], b"unexpected\n")):
            guide = X11Guide()
            child = MagicMock(stdin=BytesIO(), stdout=BytesIO(line))
            child.poll.return_value = None
            with (patch("subprocess.Popen", return_value=child) as launch,
                  patch("select.select", return_value=(ready, [], []))):
                self.assertEqual(guide.show({"name": "Private Label"}), "preview")
            self.assertNotIn("Private Label", str(launch.call_args.args))
            self.assertIn(b"Private Label", child.stdin.getvalue())
            child.terminate.assert_called_once()
            self.assertIsNone(guide.child)

    def test_stale_geometry_and_role_are_rejected_before_name_access(self):
        node = Mock()
        role = SimpleNamespace(PUSH_BUTTON=1, CHECK_BOX=2, RADIO_BUTTON=3, MENU_ITEM=4, PAGE_TAB=5, LINK=6)
        api = SimpleNamespace(Role=role, StateType=SimpleNamespace(
            DEFUNCT=1, EDITABLE=2, SHOWING=3, ENABLED=4), CoordType=SimpleNamespace(SCREEN=0))
        node.get_process_id.return_value = 15
        node.get_state_set.return_value.contains.side_effect = (3, 4).__contains__
        request = dict(pid=15, name="Print", role="button", box=[2, 3, 40, 22])
        node.get_role.return_value = "password"
        self.assertFalse(current(api, node, request))
        node.get_name.assert_not_called()
        node.get_extents.assert_not_called()
        node.get_role.return_value = role.PUSH_BUTTON
        node.get_name.return_value = "Print…"
        node.get_extents.return_value = SimpleNamespace(x=2, y=3, width=40, height=22)
        self.assertTrue(current(api, node, request))
        node.get_extents.return_value.x = 20
        self.assertFalse(current(api, node, request))

    def test_tab_hint_can_never_arm_an_action_and_is_cleared_on_disconnect(self):
        backend = Mock()
        backend.read.return_value = Strip(3, 1)
        backend.highlight.return_value = True
        session = Session({}, Mock())
        with patch("skyfall.session.os.name", "posix"), patch("skyfall.atspi.LinuxTabs", return_value=backend):
            session.attach(15)
            self.assertEqual(session.preview("circle tab 2", False)["result"], "guide")
            backend.highlight.assert_called_once_with(2, "ring")
            self.assertIsNone(session.pending)
            session.discard()
            backend.clear.assert_called_once()
            self.assertEqual(session.preview("next tab", False)["result"], "preview")
            with self.assertRaisesRegex(ProbeError, "tabs_stale"):
                session.confirm(None)
            session.close()
        backend.select.assert_not_called()
        backend.close.assert_called_once()

    def test_limit_surface_at_screen_edges_and_redact_geometry(self):
        self.assertEqual(canvas(800, 600, (0, 0, 60, 20)), (0, 0, 210, 126))
        self.assertEqual(canvas(800, 600, (750, 580, 50, 20)), (624, 474, 176, 126))
        row = dict(event="linux_lab", status="verified", guide_ms=20, dismiss_ms=1.2,
                   text="secret", pid=712, box=[1, 2, 3, 4], path="sensitive")
        self.assertEqual(set(public_row(row)), {"event", "status", "guide_ms", "dismiss_ms"})
        self.assertEqual(timings([row])["guide_ms"]["p50"], 20)
        self.assertEqual(timings([dict(row, status="failed")]), {})

    def test_published_samples_are_redacted_and_reproduce_timings(self):
        path = Path(__file__).resolve().parents[1] / "docs" / "linux-evidence.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(set(data), {"metrics", "samples"})
        self.assertEqual(len(data["samples"]), 80)
        self.assertEqual(data["samples"], [public_row(row) for row in data["samples"]])
        self.assertEqual(data["metrics"], timings(data["samples"]))
        for metric in ("lookup_ms", "guide_ms", "dismiss_ms"):
            self.assertEqual(data["metrics"][metric]["correct"], 40)


if __name__ == "__main__":
    unittest.main()

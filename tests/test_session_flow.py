"""Cross-cutting session invariants. No real desktop, microphone or model."""
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import interaction, operations, sketch
from skyfall.activation import Conversation
from skyfall.agent import Agent
from skyfall.ollama import ModelStop, ProbeError


def panel(revision, *buttons, hwnd=101):
    return dict(status="ok", hwnd=hwnd, revision=str(revision), window="Fixture", protectedContent=False,
                elements=[dict(id=i+1, role="button", label=b, focused=False) for i, b in enumerate(buttons)])


class SessionTests(TestCase):
    def setUp(self):
        self.stop = ModelStop()
        self.host = Mock()
        self.agent = Agent(self.host)
        self.agent.chat = Mock()
        self.host.act.return_value = dict(status="dispatched")

    def task(self, request, confirm=lambda message: False):
        return self.agent.run(request, self.stop, lambda stage: None, confirm, preview=True)

    def test_wake_alone_followup_repeat_and_idle(self):
        clock = Mock(return_value=0)
        session = Conversation("Hey cursor", clock)
        self.assertIsNone(session.accept("Open something"))
        self.assertEqual(session.accept("Hey, Cursor!"), "")
        self.assertTrue(session.active)
        self.assertEqual(session.accept("Open something"), "Open something")
        self.assertEqual(session.accept("Hey cursor, move down"), "move down")
        clock.return_value = 31
        self.assertIsNone(session.accept("move down"))
        self.assertEqual(session.accept("Stop.", busy=True), "Stop.")
        session.activate()
        self.assertEqual(session.accept("Press Continue."), "Press Continue.")
        session.idle()
        self.assertIsNone(session.accept("Press Continue."))

    def test_ordered_plan_survives_changed_screen_and_intermediate_read(self):
        self.agent.chat.return_value = 'use "Activity"\nwindows\nuse "Chart"'
        self.host.request.return_value = {"windows": ["Fixture"]}
        self.host.snapshot.side_effect = [panel(1, "Activity", "Chart"), panel(2, "Chart", "Back"),
                                         panel(3, "Cancel", "Plot")]
        self.task("Press Activity, list windows, then click Chart")
        self.assertTrue(self.agent.verified)
        self.assertEqual([(c.args[0]["revision"], c.args[2]) for c in self.host.act.call_args_list],
                         [("1", 1), ("2", 1)])

    def test_renamed_control_requires_review(self):
        self.host.snapshot.return_value = panel(1, "Options")
        self.agent.chat.side_effect = ['use "preferences"', "1"]
        reject = Mock(return_value=False)
        self.task("Select preferences", reject)
        self.assertIn("Options", reject.call_args.args[0])
        self.host.act.assert_not_called()

    def test_ambiguous_and_sensitive_targets_never_dispatch_silently(self):
        for label, buttons in (("Next", ["Next", "Next"]), ("Delete", ["Delete"])):
            self.agent.chat.return_value = f'use "{label}"'
            self.host.snapshot.return_value = panel(1, *buttons)
            self.task("Press "+label)
            self.host.act.assert_not_called()
            self.assertFalse(self.agent.verified)

    def test_close_checks_identity_after_switch_and_never_launches(self):
        self.agent.chat.return_value = 'close "Fixture"'
        self.host.snapshot.side_effect = [panel(1), panel(2, hwnd=204)]
        self.host.request.return_value = dict(status="ok", hwnd=203)
        self.task("Close Fixture")
        self.host.request.assert_called_once_with("switch", value="Fixture")
        self.assertFalse(self.agent.verified)

    def test_focus_change_stops_remaining_plan(self):
        self.agent.chat.return_value = 'use "Tools"\nuse "Next"'
        self.host.snapshot.side_effect = [panel(1, "Tools"), panel(2, "Next", hwnd=700)]
        self.task("Click Tools then Next")
        self.assertEqual(self.host.act.call_count, 1)
        self.assertFalse(self.agent.verified)

    def test_cancel_releases_visual_session(self):
        cleanup = Mock()
        self.agent.vision_stack.callback(cleanup)
        self.stop.stop()
        with self.assertRaises(ProbeError):
            self.task("A test request")
        cleanup.assert_called_once()
        self.assertFalse(self.agent.in_task)

    def test_map_cannot_be_used_on_an_unrelated_form(self):
        other = panel(1, *(str(n) for n in range(24)))
        self.assertIsNone(operations.keypad(self.agent, other, "12+1="))
        self.agent.chat.assert_not_called()

    def test_no_assumed_role_on_refresh(self):
        snap = panel(1, "Pick")
        updated = panel(2, "Pick")
        updated["elements"][0]["role"] = "text"
        self.assertTrue(interaction.changed(snap, updated))
        self.assertFalse(interaction.controls(updated, "Pick"))

    def test_geometry_is_bounded_and_data_only(self):
        for kind in sketch.KINDS:
            points = sketch.path(kind, [7, 12, 93, 87])
            self.assertTrue(2 <= len(points) <= 32)
            self.assertTrue(all(0 <= v <= 1000 for pt in points for v in pt))
        for bad in ("script", [2, 20, 80, 50], [4, 50, 90, 9000], [4, 20, 40.5, 30]):
            self.assertFalse(sketch.path("rectangle", bad))

    @patch("skyfall.operations.compose", return_value=[[[70, 90], [610, 840]]])
    def test_existing_work_must_be_reviewed_before_first_stroke(self, _):
        snap = panel(1, "Canvas")
        snap["elements"][0]["surface"] = True
        self.host.request.side_effect = [dict(status="ok"), dict(status="blocked")]
        confirm = Mock(return_value=False)
        ok, _ = operations.sketch(self.agent, snap, "an icon", self.stop, Mock(), confirm)
        self.assertFalse(ok)
        confirm.assert_called_once()
        self.assertEqual([c.args[0] for c in self.host.request.call_args_list], ["refocus", "blank"])

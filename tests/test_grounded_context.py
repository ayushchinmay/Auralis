"""User scope, live binding, and cancellation across voice and typed turns."""
from unittest import TestCase
from unittest.mock import Mock
from threading import Event
from queue import SimpleQueue

from skyfall import interaction, screen_task, session
from skyfall.agent import Agent, named, parse
from skyfall.live_pointer import trajectory
from skyfall.ollama import ModelStop, ProbeError
from skyfall.preview import Preview


def page(active="alpha", second=True):
    rows = [
        dict(id=1, role="button", label="Close", focused=False, tab="", content=False),
        dict(id=2, role="tabitem", label="First", tab="alpha", content=False,
             state="selected" if active == "alpha" else "not selected", focused=False),
        dict(id=3, role="button", label="Close", tab="alpha", content=False, focused=False),
        dict(id=4, role="document", label="Task", content=True, focused=False),
        dict(id=5, role="button", label="Close", content=True, focused=False),
        dict(id=6, role="button", label="Amber", content=True, focused=False),
        dict(id=7, role="button", label="Blue", content=True, focused=False)]
    if second:
        rows += [dict(id=8, role="tabitem", label="Next", tab="beta", content=False,
                      state="selected" if active == "beta" else "not selected", focused=False),
                 dict(id=9, role="button", label="Close tab", tab="beta", content=False, focused=False)]
    return dict(status="ok", revision="r", hwnd=50, pid=41, browser=True, window="Task",
                protectedContent=False, elements=rows)


class ContextTests(TestCase):
    def setUp(self):
        self.host = Mock()
        self.agent = Agent(self.host)
        self.agent.chat = Mock()
        self.stop = ModelStop()
        self.host.snapshot.return_value = page()

    def test_tab_scope_blocks_window_even_if_planner_is_wrong(self):
        self.agent.chat.return_value = 'close "Chrome"'
        self.agent.run("Close this Chrome tab.", self.stop, Mock(), preview=True)
        self.assertFalse(self.agent.verified)
        self.host.request.assert_not_called()
        self.host.act.assert_not_called()

    def test_close_uses_selected_child_only(self):
        self.agent.chat.return_value = 'tab "close" "Chrome"'
        self.host.request.side_effect = [dict(status="ok"), dict(status="ok", verified=True)]
        self.host.snapshot.side_effect = [page("beta"), page(second=False)]
        self.agent.run("Close this Chrome tab.", self.stop, Mock(), preview=True)
        self.host.request.assert_called_with("tabAction", id="9", revision="r", value="close", app="Chrome")
        self.assertTrue(self.agent.verified)

    def test_no_fallback_if_last_tab_or_no_owned_button(self):
        missing = page()
        missing["elements"][2]["tab"] = ""
        for snap in [page(second=False), missing]:
            result, _ = session.tab_operation(self.agent, snap, "Close this tab", "close", self.stop, Mock(), named)
            self.assertFalse(result)
        self.host.request.assert_not_called()

    def test_reference_expires_on_time_process_tab_or_protected_content(self):
        clock = Mock(return_value=5)
        memory = session.Memory(clock)
        for changed in (page("beta"), dict(page(), pid=42), dict(page(), protectedContent=True)):
            memory.remember(page(), "Next tab", ["tab"])
            self.assertTrue(memory.recall(page()))
            self.assertFalse(memory.recall(changed))
            self.assertFalse(memory.recall(page()))
        memory.remember(page(), "Next tab", ["tab"])
        clock.return_value = 96
        self.assertFalse(memory.recall(page()))

    def test_followup_is_scoped_to_selected_tab(self):
        self.agent.memory.remember(page("beta"), "Next tab", ["tab"])
        self.host.request.side_effect = [dict(status="ok"), dict(status="ok", verified=True)]
        self.assertTrue(session.tab_operation(self.agent, page("beta"), "Now close it", "close browser",
                                             self.stop, Mock(), named)[0])
        self.assertFalse(session.tab_operation(self.agent, page(), "Now close it", "close browser",
                                              self.stop, Mock(), named)[0])
        self.assertEqual(self.host.request.call_count, 2)

    def test_context_does_not_reuse_typed_or_sensitive_text(self):
        memory = self.agent.memory
        for action in ("type", "write", "search", "goto"):
            memory.remember(page(), "Private text", [action])
            self.assertNotIn("Private text", memory.prompt("continue", page()))

    def test_explicit_undo_does_not_require_an_approval(self):
        bar = Preview(SimpleQueue())
        before = page()
        before["elements"][5]["label"] = "Undo"
        self.host.snapshot.side_effect = [before, page()]
        self.host.act.return_value = dict(status="dispatched")
        bar.agent.chat = Mock(side_effect=["interact", "press #6", 'done "finished"'])
        ok, result = bar.open(self.host, Event(), "Undo")
        self.assertTrue(ok, result)
        self.host.act.assert_called_once()

    def test_unsafe_control_not_an_ordinary_choice(self):
        snap = page()
        snap["elements"].append(dict(id=71, role="button", label="Submit order", content=True))
        self.assertEqual([e["id"] for e in screen_task.options(snap)], [6, 7])
        self.assertFalse(interaction.routine_control(snap, snap["elements"][-1]))

    def test_toolbar_does_not_become_an_answer_during_browser_startup(self):
        snap = page()
        snap["browser"] = False
        snap["elements"][0]["label"] = "New Tab"
        self.assertEqual([e["id"] for e in screen_task.options(snap)], [6, 7])

    def test_mismatch_after_approach_does_not_dispatch(self):
        self.host.request.side_effect = [dict(status="ok"), dict(status="ok", image="pixels"),
                                         dict(status="ok", id=6, label="Amber"),
                                         dict(status="ok", id=6, label="Delete")]
        self.agent.chat.return_value = '{"id":6}'
        result, _ = screen_task.run(self.agent, "Solve it", page(), self.stop, Mock())
        self.assertIsNone(result)
        self.assertEqual(self.agent.chat.call_args.kwargs["image"], "pixels")
        self.host.act.assert_not_called()

    def test_cancellation_during_motion_stops_before_dispatch(self):
        snap = page()
        snap["elements"][5].update(x=50, y=50)
        self.host.snapshot.return_value = snap
        self.agent.pointer = lambda *_: self.stop.stop()
        self.host.request.side_effect = [dict(status="ok"), dict(status="ok", image="pixels"),
                                         dict(status="ok", id=6, label="Amber")]
        self.agent.chat.return_value = '{"id":6}'
        with self.assertRaises(ProbeError):
            screen_task.run(self.agent, "Select the right answer", snap, self.stop, Mock())
        self.host.act.assert_not_called()

    def test_resolution_and_trajectory(self):
        self.assertEqual(interaction.settings_page("Network", "Network settings").uri, "ms-settings:network-status")
        self.assertEqual(interaction.settings_page("Network and Internet", "Network settings").uri, "ms-settings:network-status")
        self.assertIsNone(interaction.settings_page("Network", "Sound settings"))
        self.assertEqual(parse('tab close "Chrome"', []).text, "close Chrome")
        self.assertEqual(trajectory((10, 0), (900, 0), 0)[0], (10, 0))
        self.assertGreater(trajectory((10, 0), (900, 0), .23)[0][1], 0)
        self.assertEqual(trajectory((10, 0), (900, 0), 1)[0], (900, 0))

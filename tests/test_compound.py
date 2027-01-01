"""Preview routing contracts. Browser fixture results do not establish live search."""
from queue import SimpleQueue
from threading import Event
import unittest
from unittest.mock import Mock

from skyfall.preview import Preview
from skyfall.capabilities import direct_operation
from skyfall import checkboxes, transfer
from skyfall.ollama import ModelStop


class ResultTransfer(unittest.TestCase):
    def setUp(self):
        self.agent = Mock()
        self.host = self.agent.desktop
        self.host.request.return_value = dict(status="ok", hwnd=7)
        self.host.act.return_value = dict(status="ok", verified=True)
        self.source = dict(status="ok", hwnd=1, pid=2, revision="source",
                           elements=[dict(role="text", label="Display is 36")])
        self.destination = transfer.document(self.editor())

    def editor(self, value="", tab="original", revision="initial"):
        return dict(status="ok", hwnd=7, pid=9, revision=revision, elements=[
            dict(role="tabitem", label="Untitled, Unmodified", runtime=tab, state="selected"),
            dict(role="document", value=value, id=2, runtime="field")])

    def finish(self, *views):
        self.host.snapshot.side_effect = [self.source, *views]
        return transfer.finish(self.agent, self.source, "6*6", self.destination, ModelStop(), Mock())[0]

    def test_change_between_point_and_type(self):
        self.assertFalse(self.finish(self.editor(), self.editor(tab="other")))
        self.host.act.assert_not_called()

    def test_occupied_document(self):
        self.assertFalse(self.finish(self.editor("draft")))
        self.host.act.assert_not_called()

    def test_no_replay_if_readback_differs(self):
        self.assertFalse(self.finish(self.editor(), self.editor(), self.editor("3")))
        self.assertEqual(self.host.act.call_count, 1)

    def test_wrong_source(self):
        self.source["elements"][0]["label"] = "Display is 63"
        self.assertFalse(self.finish())
        self.host.request.assert_not_called()

    def test_stopped_during_pointer(self):
        from skyfall.ollama import ProbeError
        self.agent.point.side_effect = lambda field, job: job.stop()
        with self.assertRaises(ProbeError):
            self.finish(self.editor())
        self.host.act.assert_not_called()

    def test_verified_once(self):
        latest = self.editor(revision="fresh")
        self.assertTrue(self.finish(self.editor(), latest, self.editor("36")))
        self.host.act.assert_called_once_with(latest, "type", 2, "36")


class NativeStates(unittest.TestCase):
    def setUp(self):
        self.agent = Mock()
        self.agent.chat.return_value = '{"request":"set","0":"On","1":"Off"}'
        self.host = self.agent.desktop
        self.host.request.return_value = {"status": "dispatched"}

    def view(self, states="010", hwnd=5):
        return dict(status="ok", pid=8, hwnd=hwnd, revision=states, elements=[
            dict(id=i+1, runtime=str(i), role="checkbox", label=name,
                 state="On" if states[i]=="1" else "Off")
            for i, name in enumerate(("Alpha", "Beta", "Gamma"))])

    def execute(self, view=None):
        return checkboxes.run(self.agent, "Check Alpha and uncheck Beta", view or self.view(),
                              ModelStop(), lambda _: None, 5)

    def test_ambiguous(self):
        screen = self.view()
        screen["elements"][2]["label"] = "Alpha"
        self.assertFalse(self.execute(screen)[0])
        self.agent.chat.assert_not_called()

    def test_explanation_is_not_permission(self):
        for goal in ("Explain how to turn on Alpha.", "Should I check Alpha?",
                     "Check Alpha if it is safe", "Check Alpha and erase the rest"):
            result = checkboxes.run(self.agent, goal, self.view(), ModelStop(), None, 5)
            self.assertFalse(result[0])
        self.agent.chat.assert_not_called()
        self.host.request.assert_not_called()

    def test_window_changed(self):
        self.host.snapshot.return_value = self.view(hwnd=9)
        self.assertFalse(self.execute()[0])
        self.host.request.assert_not_called()

    def test_unrelated_change(self):
        self.host.snapshot.side_effect = [self.view(), self.view("111")]
        self.assertFalse(self.execute()[0])
        self.assertEqual(self.host.request.call_count, 1)

    def test_already_satisfied(self):
        self.host.snapshot.return_value = self.view("100")
        self.assertTrue(self.execute(self.view("100"))[0])
        self.host.request.assert_not_called()

    def test_missing_field(self):
        self.agent.chat.return_value = '{"request":"set","0":"On"}'
        self.assertFalse(self.execute()[0])
        self.host.request.assert_not_called()


class Compound(unittest.TestCase):
    def setUp(self):
        self.session = Preview(SimpleQueue(), general=True)
        self.session.agent.chat = Mock(side_effect=AssertionError("unexpected inference"))
        self.host = Mock()
        self.host.snapshot.return_value = dict(status="ok", browser=True, hwnd=8,
                                                revision="test", elements=[])
        self.host.request.side_effect = self.request

    def request(self, op, **kw):
        if op == "resolve":
            if kw["value"].casefold() == "chrome":
                return dict(status="ok", app="Google Chrome")
            return dict(status="failed")
        if op == "open":
            self.assertEqual(kw["value"], "Google Chrome")
            return dict(status="ok", hwnd=8)
        if op == "refocus":
            return dict(status="ok")
        if op == "search":
            return dict(status="ok", verified=True)
        self.fail(op)

    def test_browser(self):
        ok, _ = self.session.open(self.host, Event(), "open chrome and search for youtube")
        self.assertTrue(ok)
        self.host.request.assert_called_with("search", revision="test", value="youtube")

    def test_wrong_window(self):
        self.host.snapshot.return_value["hwnd"] = 9
        ok, _ = self.session.open(self.host, Event(), "Open Chrome. Search for boats.")
        self.assertFalse(ok)
        self.assertNotIn("search", [c.args[0] for c in self.host.request.call_args_list])

    def test_offline_submission_does_not_claim_results_or_retry(self):
        self.host.request.side_effect = lambda op, **kw: (
            dict(status="ok", verified=True, offline=True) if op == "search" else self.request(op, **kw))
        ok, reply = self.session.open(self.host, Event(), "open chrome and search for gardens")
        self.assertFalse(ok)
        self.assertIn("offline", reply)
        self.assertEqual([c.args[0] for c in self.host.request.call_args_list].count("search"), 1)

    def test_protected(self):
        self.host.snapshot.return_value["protectedContent"] = True
        self.assertFalse(self.session.open(self.host, Event(), "Search for trees")[0])
        self.host.request.assert_not_called()

    def test_cancelled(self):
        event = Event()
        event.set()
        self.assertFalse(self.session.open(self.host, event, "Open Chrome and search for boats")[0])
        self.assertNotIn("open", [c.args[0] for c in self.host.request.call_args_list])

    def test_question(self):
        self.assertIsNone(direct_operation("How do I multiply 4 by 5?"))
        self.assertIsNone(direct_operation("Multiply 9 by 7 and save it"))

    def test_deferred_action_is_bound_and_consumed_once(self):
        ticket = Event()
        self.assertTrue(self.session.defer(ticket, "Search for maps"))
        self.session.last_launch = (ticket, 7)
        follow = self.session.take_followup(ticket, True)
        self.assertFalse(self.session.open(self.host, Event(), follow)[0])
        self.host.request.assert_not_called()
        self.assertIsNone(self.session.take_followup(ticket, True))

    def test_deferred_action_discarded_on_failure_or_stop(self):
        for stopped in (False, True):
            ticket = Event()
            self.session.last_launch = (ticket, 8)
            self.assertTrue(self.session.defer(ticket, "Multiply 8 by 3"))
            if stopped:
                ticket.set()
            self.assertIsNone(self.session.take_followup(ticket, stopped))

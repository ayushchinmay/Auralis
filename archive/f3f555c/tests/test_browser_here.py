"""Simulated native pipes for Quick bar actions on a single captured browser."""
from base64 import b64encode
from contextlib import nullcontext
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import ask, browser_shortcut, page_text, tab_titles
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError


STAMP = "a" * 64
SELECTED = "opened 0 2 " + STAMP
SWITCH = "Switch to the second Workshop tab"
UNDO = "Undo tab switch"
FIND = 'Find "action items" on this page'
COMBINED = 'Find "action items" in the second Workshop tab'
HEADING = "Go to the Roadmap section on this page"
NEXT, BACK = "Find the next one", "Find previous match"
RECEIPT = tab_titles.Receipt("chrome", 17, 22, 0, 2, STAMP)


class BrowserHere(TestCase):
    def setUp(self):
        self.work = ask.Workspace(Mock(config={"safety": {"max_batch": 2}}))
        self.stop = ApprovalStop()
        self.boundary = (123, 55)
        self.window = Mock(app="chrome", pid=17, handle=22)
        self.window.trusted_image.return_value = nullcontext()
        self.guard = Mock()
        self.guard.signal.key = "test"
        self.guard.check.side_effect = self.check
        self.dispatch = Mock(return_value=nullcontext(self.guard))
        self.helper = Mock()
        for module in (ask, tab_titles, page_text):
            self.enterContext(patch.object(module, "os", SimpleNamespace(name="nt")))
        for module in (tab_titles, page_text):
            self.enterContext(patch.object(module, "DispatchGuard", self.dispatch))
            self.enterContext(patch.object(module, "compiled_helper", return_value=nullcontext("BrowserNav")))
            self.enterContext(patch.object(module, "helper_process", self.helper))
        for module, name in ((tab_titles.launch, "executable"), (tab_titles.named_window, "Desktop"),
                             (tab_titles.named_window, "browser_group"), (tab_titles.named_window, "select"),
                             (page_text, "suggest")):
            self.enterContext(patch.object(module, name, side_effect=AssertionError("unexpected discovery or AI")))
        self.addCleanup(self.window.close.assert_not_called)
        self.addCleanup(self.work.session.model_call.assert_not_called)
        self.addCleanup(self.work.session._infer.assert_not_called)

    def check(self):
        if self.stop.is_set():
            raise ProbeError("tabs_cancelled")

    def turn(self, text, *replies, interrupt=None, ai=False, refinement=None):
        responses = iter(replies)

        def receive(*, cancelled, eof=False):
            self.assertIs(cancelled, self.stop)
            if not eof:
                value = next(responses)
                if interrupt == value:
                    self.stop.set()
                return value

        self.pipe = BytesIO()
        self.helper.return_value = nullcontext((SimpleNamespace(stdin=self.pipe), receive))
        return self.work.browser_here(text, self.window, boundary=self.boundary, stop=self.stop,
                                      ai=ai, refinement=refinement)

    def test_ambiguous_topic_can_be_narrowed_without_another_inference_or_switch(self):
        query = "Find the section about getting my money back in the Workshop tab"
        with patch.object(page_text, "suggest", return_value=("refund policy",)) as infer:
            first = self.turn(query, "ready", SELECTED, "ambiguous " + STAMP, ai=True)
            self.assertEqual(first.outcome, "ambiguous")
            pending = self.work.passage
            self.assertNotIn("refund", repr(pending))
            turn = browser_shortcut.Turn(self.work, self.window)
            self.assertFalse(turn.choice(self.work, "Under Online orders", 1))
            self.assertFalse(turn.choice(self.work, "Find next match", 1))
            for text in ("Under passwords", "Under orders then delete", "Under orders in Chrome"):
                self.assertFalse(turn.choice(self.work, text, 1, ai=True))
            action = turn.resolve(self.work, "Under Online orders", ai=True)
            self.assertIs(action.refinement, pending)
            result = self.turn(action.command, "ready", "opened", ai=True, refinement=pending)
            self.assertEqual(result.outcome, "opened")
            infer.assert_called_once()
            self.assertEqual(self.pipe.getvalue(), b"R " + STAMP.encode() + b" U " +
                             b64encode(b"refund policy") + b" " + b64encode(b"Online orders") + b"\nscroll\n")
            self.assertIsNone(self.work.passage)
            self.assertEqual(self.turn(action.command, ai=True, refinement=pending).outcome, "stale")

    def test_changed_document_or_window_cannot_consume_a_section_retry(self):
        self.turn(HEADING, "ambiguous " + STAMP)
        turn = browser_shortcut.Turn(self.work, self.window)
        action = turn.resolve(self.work, "Under Windows")
        self.assertIsNotNone(action)
        self.window.handle += 1
        self.assertFalse(turn.resolve(self.work, "Under Windows"))
        self.window.handle -= 1
        self.assertEqual(self.turn(action.command, "stale", refinement=action.refinement).outcome, "stale")
        self.assertNotIn(b"scroll", self.pipe.getvalue())
        self.assertFalse(turn.resolve(self.work, "Under Windows"))

    def test_topic_in_tab_only_sends_description_before_focus_and_rechecks_on_reuse(self):
        query = "Find the section about getting my money back in the Workshop tab"
        self.work.session.config["safety"]["max_batch"] = 1
        self.assertEqual(self.turn(query, ai=True).outcome, "abstain")
        self.work.session.config["safety"]["max_batch"] = 2

        def suggest(session, description, check):
            self.assertIs(session, self.work.session)
            self.assertEqual(description, "getting my money back")
            self.window.focus.assert_not_called()
            self.helper.assert_not_called()
            return ("refund policy",)

        with patch.object(page_text, "suggest", side_effect=suggest) as infer:
            for outcome in ("present", "ambiguous"):
                result = self.turn(query, "ready", SELECTED, outcome, ai=True)
                self.assertEqual(result.outcome, outcome)
                self.assertEqual(self.pipe.getvalue(), b"match " + b64encode(b"workshop") +
                                 b"\nselect\nM " + b64encode(b"refund policy") + b"\n")
            infer.assert_called_once()
        self.assertIsNone(self.work.suggestions)

    def test_no_topic_match_or_interrupted_inference_cannot_switch_tabs(self):
        query = "Find section about delivery times in the Workshop tab"
        with patch.object(page_text, "suggest", return_value=()):
            self.assertEqual(self.turn(query, ai=True).outcome, "abstain")
        with patch.object(page_text, "suggest", side_effect=lambda *_: self.stop.set() or ("shipping",)):
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                self.turn(query, ai=True)
        self.window.focus.assert_not_called()
        self.helper.assert_not_called()

    def test_classifier_uses_scope_and_fails_closed_for_unquoted_search(self):
        for text, task in ((SWITCH, "switch"), ("Find the tab named Workshop", "switch"), (UNDO, "undo_tab"),
                           ("Switch to the Work in Progress tab", "switch"),
                           (FIND, "find"), (HEADING, "find"), (COMBINED, "find_tab"),
                           ("Go to Roadmap heading in the Workshop tab", "find_tab"),
                           (NEXT, "next"), (BACK, "previous")):
            self.assertEqual(page_text.browser_task("chrome", text), task)
            self.assertEqual(page_text.browser_task("msedge", text), task)
            self.assertIsNone(page_text.browser_task("code", text))
        for text in ("Find action items in the Meeting Notes tab", "Find notes in Workshop tab",
                     "Find section about sending an order on this page",
                     "Find section about sending an order in the Workshop tab",
                     "Find the API key tab", "Find the API-key tab", "Find the API   key tab",
                     "Find secrets tab", 'Find "password" on this page',
                     'Find "shipping" in the PIN tab', "Find the private key tab", "Open Chrome",
                     SWITCH + " across Chrome windows", "Switch to Workshop tab across Chrome windows",
                     SWITCH + " in Edge", FIND + " in Edge", COMBINED + " in Edge", NEXT + " then open Downloads",
                     "Open the permissions settings", FIND + "\n", None):
            with self.subTest(text=text):
                self.assertIsNone(page_text.browser_task("chrome", text))
                with self.assertRaisesRegex(ProbeError, "tabs_invalid_request"):
                    self.turn(text)
        self.window.trusted_image.assert_not_called()
        self.helper.assert_not_called()

    def test_combined_search_cannot_overwrite_a_replaced_tab_receipt(self):
        self.window.focus.side_effect = lambda _: setattr(self.work, "title_receipt", RECEIPT)
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.turn(COMBINED, "ready", SELECTED)
        self.assertNotIn(b"select", self.pipe.getvalue())
        self.assertIs(self.work.title_receipt, RECEIPT)

    def test_ordered_switch_and_undo_use_only_the_original_browser(self):
        self.work.passage = Mock()
        result = self.turn(SWITCH, "ready", SELECTED)
        self.assertEqual((result.kind, result.outcome), ("navigation", "opened"))
        self.assertEqual(self.pipe.getvalue(), b"ordered second " + b64encode(b"workshop") + b"\nselect\n")
        self.assertEqual(self.helper.call_args.args, ("BrowserNav", "17", "22", "chrome", "tabtitle", "test"))
        self.dispatch.assert_called_once_with(self.boundary, self.stop, target_focus=22)
        self.window.trusted_image.assert_called_once_with(self.stop)
        self.window.focus.assert_called_once_with(self.guard)
        self.window.verify.assert_any_call(self.stop)
        self.window.verify.assert_called_with(None)
        self.assertEqual(self.work.title_receipt, RECEIPT)
        self.assertIsNone(self.work.passage)
        self.assertIsNone(self.work.pid)
        self.assertIsNone(self.work.check)
        self.work.passage = Mock()
        self.assertEqual(self.turn(UNDO, "ready", "undone").outcome, "undone")
        self.assertEqual(self.pipe.getvalue(), f"undo 0 2 {STAMP}\nselect\n".encode())
        self.assertIsNone(self.work.title_receipt)
        self.assertIsNone(self.work.passage)

    def test_no_other_window_group_or_missing_receipt_can_undo(self):
        for other in (None, replace(RECEIPT, app="msedge"), replace(RECEIPT, pid=18),
                      replace(RECEIPT, handle=23), replace(RECEIPT, grouped=True)):
            self.work.title_receipt = other
            self.assertEqual(self.turn(UNDO).outcome, "stale")
            self.assertIs(self.work.title_receipt, other)
        self.helper.assert_not_called()
        self.work.title_receipt = RECEIPT
        self.assertEqual(self.turn(UNDO, "stale").outcome, "stale")
        self.assertNotIn(b"select", self.pipe.getvalue())
        self.assertIsNone(self.work.title_receipt)
        self.window.focus.assert_not_called()

    def test_edge_page_match_and_follow_up_stay_bound_to_the_search(self):
        self.window.app = "msedge"
        result = self.turn(FIND + " in Edge", "present 1 " + STAMP)
        self.assertEqual(result.outcome, "present")
        self.assertEqual(self.helper.call_args.args, ("BrowserNav", "17", "22", "msedge", "pagetext", "test"))
        self.window.focus.assert_called_once_with(self.guard)
        self.assertEqual(self.turn(NEXT, "ready", "opened 2 " + "b"*64).outcome, "opened")
        self.assertEqual(self.pipe.getvalue(), b"N 1 " + STAMP.encode() + b" " + b64encode(b"action items") + b"\nscroll\n")
        self.assertEqual(self.turn(BACK, "ready", "opened 1 " + STAMP).outcome, "opened")
        self.assertTrue(self.pipe.getvalue().startswith(b"P 2 " + b"b"*64))
        self.assertEqual(self.turn(BACK).outcome, "first")
        self.assertEqual(self.work.passage.task.ordinal, 1)
        self.assertEqual(self.turn(NEXT, "stale").outcome, "stale")
        self.assertIsNone(self.work.passage)
        self.assertNotIn(b"scroll", self.pipe.getvalue())

    def test_no_prior_expired_or_foreign_passage_is_transmitted(self):
        self.turn(FIND, "present 1 " + STAMP)
        saved = self.work.passage
        self.helper.reset_mock()
        for saved_search in (None, saved._replace(expires=0), saved._replace(pid=21), saved._replace(handle=21),
                             saved._replace(task=saved.task._replace(app="msedge")),
                             saved._replace(task=saved.task._replace(ordinal="topic"))):
            self.work.passage = saved_search
            self.assertEqual(self.turn(NEXT).outcome, "stale")
        self.helper.assert_not_called()

    def test_no_scroll_after_continuation_expires_during_lookup(self):
        self.turn(FIND, "present 1 " + STAMP)
        self.work.passage = self.work.passage._replace(expires=11)
        with patch.object(page_text, "monotonic", side_effect=[10, 10, 10, 11]):
            self.assertEqual(self.turn(NEXT, "ready").outcome, "stale")
        self.assertNotIn(b"scroll", self.pipe.getvalue())

    def test_receipt_replaced_before_handoff_cannot_approve_undo(self):
        self.work.title_receipt = RECEIPT
        newer = replace(RECEIPT, stamp="b" * 64)
        self.window.focus.side_effect = lambda guard: setattr(self.work, "title_receipt", newer)
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.turn(UNDO, "ready")
        self.assertNotIn(b"select", self.pipe.getvalue())
        self.assertIs(self.work.title_receipt, newer)

    def test_heading_on_current_page_or_in_tab_never_uses_the_model(self):
        self.assertEqual(self.turn(HEADING, "present").title, "Section in view")
        self.assertEqual(self.pipe.getvalue(), b"H " + b64encode(b"Roadmap") + b"\n")
        query = "Go to the Roadmap heading in the Workshop tab"
        result = self.turn(query, "ready", SELECTED, "ready", "opened")
        self.assertEqual(result.title, "Section found")
        self.assertEqual(self.work.title_receipt, RECEIPT)
        self.assertIsNone(self.work.passage)
        self.assertEqual(self.helper.call_args.args, ("BrowserNav", "17", "22", "chrome", "tabtext", "test"))
        self.assertEqual(self.pipe.getvalue(), b"match " + b64encode(b"workshop") + b"\nselect\nH " +
                         b64encode(b"Roadmap") + b"\nscroll\n")

    def test_combined_search_budget_is_checked_before_focus_or_tab_selection(self):
        self.work.session.config["safety"]["max_batch"] = 1
        self.assertEqual(self.turn(COMBINED).outcome, "abstain")
        self.window.focus.assert_not_called()
        self.helper.assert_not_called()
        self.work.session.config["safety"]["max_batch"] = 2
        self.assertEqual(self.turn(COMBINED, "ambiguous").outcome, "tab_ambiguous")
        self.assertEqual(self.pipe.getvalue(), b"ordered second " + b64encode(b"workshop") + b"\n")

    def test_text_is_confined_to_private_pipe_and_short_lived_passage(self):
        self.assertEqual(self.turn(COMBINED, "ready", SELECTED, "present 1 " + STAMP).outcome, "present")
        self.assertEqual(self.work.title_receipt, RECEIPT)
        self.assertEqual(self.work.passage.task.phrase, "action items")
        visible = repr((self.helper.call_args, self.work.session.run.emit.call_args_list,
                        self.work.title_receipt, self.work.passage)).lower()
        self.assertNotIn(STAMP, visible)
        for private in (b"workshop", b"action items"):
            self.assertIn(b64encode(private), self.pipe.getvalue())
            self.assertNotIn(private.decode(), visible)
            self.assertNotIn(b64encode(private).decode().lower(), visible)

    def test_private_browser_refusal_is_terminal(self):
        for query in (SWITCH, FIND, COMBINED):
            self.assertIn(self.turn(query, "unavailable").outcome, ("unavailable", "tab_unavailable"))
            self.assertNotIn(b"select", self.pipe.getvalue())
            self.assertNotIn(b"scroll", self.pipe.getvalue())

    def test_interruption_stops_before_selection_scroll_or_second_step(self):
        for query in (SWITCH, FIND, COMBINED):
            self.stop.clear()
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                self.turn(query, "ready", interrupt="ready")
            self.assertNotIn(b"select", self.pipe.getvalue())
            self.assertNotIn(b"scroll", self.pipe.getvalue())
        self.stop.clear()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.turn(COMBINED, "ready", SELECTED, interrupt=SELECTED)
        self.assertEqual(self.work.title_receipt, RECEIPT)
        self.assertTrue(self.pipe.getvalue().endswith(b"select\n"))

    def test_rejects_other_apps_picked_workspace_and_untrusted_images(self):
        self.window.app = "code"
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.turn(SWITCH)
        self.window.app = "chrome"
        for key, value in (("pid", 17), ("check", Mock())):
            setattr(self.work, key, value)
            with self.assertRaisesRegex(ProbeError, "tabs_window"):
                self.turn(FIND)
            setattr(self.work, key, None)
        self.window.trusted_image.side_effect = ProbeError("launch_untrusted")
        for query in (SWITCH, FIND, COMBINED):
            with self.assertRaisesRegex(ProbeError, "launch_untrusted"):
                self.turn(query)
        self.helper.assert_not_called()
        self.window.focus.assert_not_called()

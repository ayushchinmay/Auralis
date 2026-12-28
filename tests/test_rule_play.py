"""No desktop, microphone, game or browser involved."""
from io import BytesIO
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import audit, panel, rule_play as play, voice
from skyfall.ask import Workspace
from skyfall.ollama import ProbeError
from skyfall.rule_solver import candidate


IDENTITY = "a"*64


class RulePlayTests(TestCase):
    def setUp(self):
        self.session = Mock(config={"safety": {"max_batch": 8}})
        self.work = Workspace(self.session)
        self.work.pid, self.work.handle = 25, 154
        self.stop = Event()

    def interact(self, rows, task="start", progress=None):
        io = BytesIO()
        replies = iter([f"ready {IDENTITY} {n}" if type(n) is int else n for n in rows])

        def receive(**_):
            line = next(replies, None)
            if line is None:
                raise ProbeError("native_incomplete")
            return line

        def check():
            if self.stop.is_set():
                raise ProbeError("tabs_cancelled")

        state = play.exchange(self.work, SimpleNamespace(stdin=io), receive, task, check, self.stop, progress)
        self.commands = io.getvalue().decode("ascii").splitlines()
        self.session.model_call.assert_not_called()
        return state

    def test_different_progressions_skip_unneeded_moves_and_handoff(self):
        for path in ((0, 3, 4, 5, 6, 7, 8, 9, 10), (1, 4, 7, 10), (0, 5, 8, 10)):
            seen = []
            self.assertEqual(self.interact(path, progress=seen.append), "handoff")
            self.assertEqual(seen, list(path[1:]))
            self.assertEqual(self.commands, ["start", *("set "+candidate(i) for i in path[:-1]), "stop"])
            old = self.work.rule_receipt
            self.assertTrue(old.valid(self.work))
            self.assertNotIn(old.answer, repr(old))
            self.assertEqual(self.interact([10], "continue"), "handoff")
            self.assertEqual(self.commands, [f"resume {IDENTITY} {old.answer}", "stop"])
            self.assertEqual(self.interact([10, "cleared"], "undo"), "undone")
            self.assertEqual(self.commands, [f"resume {IDENTITY} {old.answer}", "clear"])
            self.assertIsNone(self.work.rule_receipt)

    def test_bounded_progress_rechecks_and_preserves_prefix(self):
        self.session.config["safety"]["max_batch"] = 1
        self.assertEqual(self.interact([0, 3]), "limit")
        self.assertEqual(self.commands, ["start", "set "+candidate(0), "stop"])
        self.assertEqual(self.interact([3, 6], "continue"), "limit")
        self.assertEqual(self.commands, [f"resume {IDENTITY} {candidate(0)}", "set "+candidate(3), "stop"])
        self.assertEqual(self.interact([6, 6], "continue"), "paused")
        self.assertEqual(self.interact([6], "continue"), "paused")
        self.assertEqual(self.commands, [f"resume {IDENTITY} {candidate(6)}", "stop"])
        self.assertEqual(self.interact(["stale"], "undo"), "stale")
        self.assertIsNone(self.work.rule_receipt)
        self.assertNotIn("clear", self.commands)

    def test_cancellation_never_queues_another_move(self):
        self.assertEqual(self.interact([0, 3], progress=lambda _: self.stop.set()), "interrupted")
        self.assertEqual(self.commands, ["start", "set "+candidate(0)])
        self.assertTrue(self.work.rule_receipt.valid(self.work))
        self.stop.clear()
        self.assertEqual(self.interact([3, "cleared"], "undo"), "undone")

    def test_no_edit_for_unexpected_initial_or_wrong_surface(self):
        for value in ("page", "editor", 4, 10, 11, -1, "ready secret", "ready " + IDENTITY + " 03"):
            with self.subTest(value=value):
                self.assertIn(self.interact([value]), ("page", "editor", "changed", "stale"))
                self.assertIn(self.commands, (["start"], ["start", "stop"]))
                self.assertIsNone(self.work.rule_receipt)

    def test_no_retry_after_unverified_move(self):
        for reply in (None, "changed", 1, "ready " + "c"*64 + " 4", "cleared", 11):
            with self.subTest(reply=reply):
                self.assertEqual(self.interact([3, reply]), "uncertain")
                self.assertEqual(self.commands, ["start", "set "+candidate(3)])
                self.assertIsNone(self.work.rule_receipt)

    def test_receipt_refuses_custom_text_or_another_handle(self):
        for pid, hwnd, answer in ((26,154,candidate(0)), (25,153,candidate(0)), (25,154,"other")):
            self.assertFalse(play.Receipt(pid,hwnd,IDENTITY,answer,4).valid(self.work))

    def test_never_resumes_or_clears_without_a_matching_record(self):
        for action in ("continue", "undo", "other"):
            for prior in (None, play.Receipt(25, 154, IDENTITY, "unknown", 3)):
                self.work.rule_receipt = prior
                self.assertEqual(self.interact([3], action), "stale")
                self.assertEqual(self.commands, [])
                self.assertIsNone(self.work.rule_receipt)
        self.work.rule_receipt = play.Receipt(25, 154, IDENTITY, candidate(3), 5)
        self.assertEqual(self.interact([3], "undo"), "stale")
        self.assertEqual(self.commands[-1], "stop")
        self.assertIsNone(self.work.rule_receipt)

    def test_workspace_and_audit_never_log_content_or_claim_completion(self):
        self.work.check = Mock()
        with patch.object(play, "run", return_value="handoff"):
            out = self.work.play_rules("Play the Password Game", boundary=(1, 2), stop=self.stop)
        self.assertEqual(out.outcome, "handoff")
        self.assertIn("remaining", out.detail)
        self.session.run.emit.assert_called_once_with(dict(event="rule_play",status="handoff"))
        for state, status in (("handoff","verified"), ("undone","verified"), ("paused","incomplete")):
            row = dict(event="rule_play", status=state, answer=candidate(9), value=IDENTITY)
            self.assertEqual(audit.public_row(row), dict(event="rule_play", status=status))

    def test_picked_browser_and_manual_approval_even_when_every_auto_switch_is_on(self):
        self.enterContext(patch.object(panel, "os", SimpleNamespace(name="nt")))
        p = panel.Panel.__new__(panel.Panel)
        p.busy = p.closing = p.drawing = False
        p.session = self.session
        p.work = Mock(pid=25, handle=154, writable=True, rule_receipt=None)
        p.pid_text, p.text, p.entry, p.root = Mock(), Mock(), Mock(), Mock()
        p.pid_text.get.return_value = "25"
        p.root.focus_get.return_value = p.entry
        p.text.get.return_value = "Play the Password Game"
        p.target_image = "chrome.exe"
        p.message, p.dispatch, p.stop = Mock(), Mock(side_effect=lambda job, done: done(job())), self.stop
        p.ask_mode = p.auto_open = p.auto_sudoku = p.allow_start = p.auto_sites = p.ai = Mock()
        p.ask_mode.get.return_value = True
        for app in ("chrome.exe", "msedge.exe"):
            p.target_image = app
            grammar = voice.vocabulary(False, ask=True, browser=app)
            self.assertTrue(voice.grammar_frame(grammar))
            for phrase, task in play.COMMANDS.items():
                p.text.get.return_value = grammar[phrase]
                p.voice_draft(SimpleNamespace(text=grammar[phrase]))
                p.enter(None)
                p.open_destination(automatic=True)
                p.open_destination(preview=True)
                self.assertEqual(p.navigation_action(), play.LABELS[task])
                self.assertFalse(p.automatic_action())
        for app in ("named", "code.exe", None):
            self.assertTrue(play.COMMANDS.keys().isdisjoint(voice.vocabulary(False, ask=True, browser=app)))
        p.text.get.return_value = "Play the Password Game"
        for name, value in (("pid", None), ("writable", False), ("handle", 0)):
            with patch.object(p.work, name, value):
                self.assertIsNone(p.navigation_action())
                p.enter(None)
        p.dispatch.assert_not_called()
        with patch.object(panel, "input_boundary", return_value=(8, 9)):
            p.open_destination()
        self.assertEqual(p.work.play_rules.call_count, 1)
        p.work.preview.assert_not_called()

    def test_requests_do_not_accept_inline_content(self):
        for text in ("type in the password box", "play the password game with my text",
                     "solve the password game and submit", "play the password game\n", None):
            self.assertIsNone(play.request(text))

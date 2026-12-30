"""No desktop, microphone, game or browser involved."""
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import audit, panel, rule_play as play, voice
from skyfall.ask import Workspace
from skyfall.ollama import ProbeError
from skyfall.rule_solver import candidate, compact


IDENTITY = "a"*64


class RulePlayTests(TestCase):
    def setUp(self):
        self.session = Mock(config={"safety": {"max_batch": 8}})
        self.work = Workspace(self.session)
        self.work.pid, self.work.handle = 25, 154
        self.stop = Event()

    def interact(self, rows, task="start", progress=None, *, launched=False):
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

        state = play.exchange(self.work, SimpleNamespace(stdin=io), receive, task, check, self.stop, progress, launched=launched)
        self.commands = io.getvalue().decode("ascii").splitlines()
        self.session.model_call.assert_not_called()
        return state

    def test_solve_submits_one_complete_entry_and_never_rewrites_on_delayed_progress(self):
        self.assertEqual(play.request("Solve the Password Game"), "solve")
        for last in (0, 4, 9, 10):
            with self.subTest(last=last):
                self.assertEqual(self.interact([0, last], "solve"), "handoff" if last == 10 else "paused")
                self.assertEqual(self.commands, ["start", "set " + candidate(9), "stop"])
                self.assertTrue(self.work.rule_receipt.valid(self.work))
                self.assertEqual(self.interact([10], "continue"), "handoff")
                self.assertEqual(len(self.commands), 2)
                self.assertEqual(self.interact([10, "cleared"], "undo"), "undone")

    def test_partial_progress_is_sequential_and_only_for_a_new_game_window(self):
        native = Path(play.__file__).with_name("RuleEditor.cs").read_text(encoding="utf8")
        digest = sha256(candidate(9).encode("ascii")).hexdigest()
        self.assertIn(f'const string OpeningDigest = "{digest}";', native)
        self.assertIn(f'const string Opening = "{candidate(9)}";', native)
        self.assertIn(f'const string CompactOpening = "{compact()}";', native)
        lengths = sorted({len(candidate(i)) for i in range(10)})
        self.assertIn("{" + ",".join(map(str, lengths)) + "}.Contains(core.Length)", native)
        parts = [f"part {i}" for i in range(1, len(candidate(9)))]
        self.assertEqual(self.interact([0, *parts, 10], "solve", launched=True), "handoff")
        self.assertEqual(self.commands, ["start", "set "+candidate(9), *(["next"] * len(parts)), "stop"])
        for row in (["part 0"], ["part 2"], ["part 1","part 1"], ["part 1",10],
                    ["part 1","part 3"], [*parts, f"part {len(parts)+1}"]):
            self.assertEqual(self.interact([0, *row], "solve", launched=True), "uncertain")
            self.assertIsNone(self.work.rule_receipt)
        self.assertEqual(self.interact([0, *parts, 10], "solve"), "uncertain")
        self.assertNotIn("next", self.commands)
        self.assertEqual(self.interact([0, *parts, 10], "start", launched=True), "uncertain")
        self.assertNotIn("next", self.commands)

    def test_picked_group_requires_explicit_solve_and_every_verified_character(self):
        ready = f"ready {IDENTITY} 0 symbols stream"
        parts = [f"part {i}" for i in range(1, len(compact()) + 2)]
        self.assertEqual(self.interact([ready, *parts, 10], "solve"), "handoff")
        self.assertEqual(self.commands.count("next"), len(parts))
        self.assertIsNone(self.work.rule_receipt)
        for rows in ([ready, 10], [ready, *parts[:-1], 10], [ready, "part 2"], [ready, ready]):
            self.assertEqual(self.interact(rows, "solve"), "uncertain")
            self.assertIsNone(self.work.rule_receipt)
        for task, launched in (("start", False), ("solve", True)):
            self.assertEqual(self.interact([ready], task, launched=launched), "changed")
            self.assertEqual(self.commands, ["start"])

    def test_full_plan_uses_only_the_initial_capability_and_undo_keeps_original_phase(self):
        ready = f"ready {IDENTITY} 0 symbols"
        plan = f"{compact()}~4"
        with patch.object(play, "datetime") as clock:
            clock.now.return_value = datetime(2026, 2, 1, 22, 9, tzinfo=timezone.utc)
            self.assertEqual(self.interact([ready, 10], "solve"), "handoff")
            self.assertEqual(self.commands, ["start", "set " + plan, "stop"])
            self.assertTrue(self.work.rule_receipt.valid(self.work))
            self.assertEqual(self.interact([10, "cleared"], "undo"), "undone")
            self.assertEqual(self.commands, [f"resume {IDENTITY} {plan}", "clear"])
            clock.now.assert_called_once_with(timezone.utc)
            parts = [f"part {i}" for i in range(1, len(plan))]
            self.assertEqual(self.interact([ready, *parts, 10], "solve", launched=True), "handoff")
            self.assertEqual(self.commands, ["start", "set "+plan, *(["next"]*len(parts)), "stop"])
            self.assertEqual(self.interact([ready, ready], "solve"), "uncertain")
            self.assertIsNone(self.work.rule_receipt)
            self.assertEqual(self.interact([ready, 10], "start"), "handoff")
            self.assertEqual(self.commands, ["start", "set "+candidate(0), "stop"])
            self.assertEqual(self.interact([ready], "undo"), "changed")
            self.assertNotIn("clear", self.commands)
        for suffix in ("~8", "~１２", "~4~7", "~4\n", "\U0001f311"):
            self.assertFalse(play.Receipt(25,154,IDENTITY,candidate(9)+suffix,10).valid(self.work))

    def test_new_window_requires_explicit_verb_browser_and_no_existing_connection(self):
        for text in ("Play the Password Game", "Solve password game in Chrome", "Open and solve the Password Game",
                     "Open and solve the Password Game in Edge and submit", "Open and play password game in Chrome\n",
                     "Open and solve the Password Game in Chrome with my password", None):
            self.assertIsNone(play.new_game(text))
        with patch("skyfall.game_browser.run", return_value="handoff") as run:
            for title, app in (("Chrome", "chrome"), ("Edge", "msedge")):
                text = "Open and solve the Password Game in " + title
                self.assertEqual(play.new_game(text), app)
                for scope in ("named", "puzzle"):
                    self.assertEqual(voice.vocabulary(False, ask=True, browser=scope)[text.lower()], text)
                self.work.pid = 25
                with self.assertRaises(ProbeError):
                    self.work.play_rules(text, boundary=(5, 9), stop=self.stop)
                run.assert_not_called()
                self.work.pid = None
                self.assertEqual(self.work.play_rules(text, boundary=(5, 9), stop=self.stop).outcome, "handoff")
                run.assert_called_once_with(self.work, app, (5, 9), self.stop, None)
                self.assertIsNone(self.work.rule_receipt)
                run.reset_mock()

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

    def test_incremental_symbols_require_an_exact_verified_prefix_at_rule_nine(self):
        ready = f"ready {IDENTITY} 9 extend"
        prefix = candidate(8)
        with patch.object(play, "datetime") as clock:
            clock.now.return_value = datetime(2026, 2, 1, 22, 9, tzinfo=timezone.utc)
            self.assertEqual(self.interact([0, 3, 4, 5, 6, 7, 8, ready, 10]), "handoff")
            final = prefix + "~4VII"
            self.assertEqual(self.commands[-3:], ["set " + prefix, "set " + final, "stop"])
            self.assertEqual(self.interact([10, "cleared"], "undo"), "undone")
            self.assertEqual(self.commands, [f"resume {IDENTITY} {final}", "clear"])
            self.work.rule_receipt = play.Receipt(25, 154, IDENTITY, prefix, 9)
            self.assertEqual(self.interact([ready, 10], "continue"), "handoff")
            self.assertEqual(self.commands, [f"resume {IDENTITY} {prefix}", "set " + final, "stop"])
            clock.now.assert_called_with(timezone.utc)
        for reply in (ready, f"ready {IDENTITY} 8 extend", f"ready {IDENTITY} 9 symbols extend"):
            self.work.rule_receipt = play.Receipt(25, 154, IDENTITY, candidate(7), 8)
            self.assertEqual(self.interact([reply], "continue"), "changed")
            self.assertEqual(len(self.commands), 1)
        self.assertEqual(self.interact([0, ready]), "uncertain")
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

    def test_finish_after_stop_replaces_only_the_verified_partial_entry_once(self):
        self.assertEqual(play.request("Finish puzzle opening"), "finish")
        self.assertEqual(self.interact([0, 3], progress=lambda _: self.stop.set()), "interrupted")
        self.assertTrue(play.can_finish(self.work))
        ready = f"ready {IDENTITY} 3 symbols"
        self.assertEqual(self.interact([ready], "finish"), "interrupted")
        self.assertFalse(self.commands)
        self.stop.clear()
        for final in (3, 7, 10):
            self.work.rule_receipt = play.Receipt(25, 154, IDENTITY, candidate(0), 3)
            self.assertEqual(self.interact([ready, final], "finish"), "handoff" if final == 10 else "paused")
            plan = self.work.rule_receipt.answer
            self.assertTrue(plan.startswith(compact() + "~"))
            self.assertEqual(self.commands, [f"finish {IDENTITY} {candidate(0)} 3", "set " + plan, "stop"])
            self.assertFalse(play.can_finish(self.work))
            self.assertEqual(self.interact([], "finish"), "stale")
            self.assertFalse(self.commands)
            self.assertEqual(self.interact([final, "cleared"], "undo"), "undone")

    def test_finish_requires_same_rule_binding_and_symbol_support(self):
        prior = play.Receipt(25, 154, IDENTITY, candidate(0), 3)
        for reply in (3, "stale", "ready " + "b"*64 + " 3 symbols",
                      f"ready {IDENTITY} 4 symbols", f"ready {IDENTITY} 10 symbols"):
            self.work.rule_receipt = prior
            self.assertIn(self.interact([reply], "finish"), ("stale", "changed"))
            self.assertFalse(any(line.startswith("set ") for line in self.commands))
        self.work.rule_receipt = prior
        self.assertEqual(self.interact([], "finish", launched=True), "stale")
        self.assertFalse(self.commands)
        self.assertEqual(self.interact([f"ready {IDENTITY} 3 symbols", "changed"], "finish"), "uncertain")
        self.assertIsNone(self.work.rule_receipt)
        self.assertEqual(len(self.commands), 2)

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
        for action in ("continue", "finish", "undo", "other"):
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

"""Named Sudoku turns must never confer a general desktop connection."""
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import puzzle_window as puzzle, sudoku, voice
from skyfall.ask import Workspace
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError
from skyfall.panel import Panel


class Commands(TestCase):
    def test_named_board_is_distinct_from_new_board(self):
        for browser, exe in (("Chrome", "chrome"), ("Edge", "msedge")):
            for phrase in ("Solve this Sudoku", "Solve Sudoku", "Please finish my Sudoku puzzle"):
                self.assertEqual(puzzle.request(phrase + " in " + browser), puzzle.Puzzle(exe, "solve"))
            for phrase in ("Open and solve Sudoku", "Open Sudoku and solve it", "Open a practice Sudoku then solve it"):
                self.assertEqual(puzzle.request(phrase + " in " + browser + "."),
                                 puzzle.Puzzle(exe, "solve", sudoku.PRACTICE))
        self.assertEqual(puzzle.request("Open Sudoku"), puzzle.Puzzle("msedge", "open", sudoku.PRACTICE))
        self.assertIsNone(puzzle.request("Solve Sudoku"))
        board = puzzle.Board("chrome", 3, 5, "a"*64)
        self.assertEqual(puzzle.request("Resume Sudoku in Chrome", board),
                         puzzle.Puzzle("chrome", "resume", resume=board))
        self.assertIsNone(puzzle.request("Resume Sudoku in Edge", board).resume)
        self.assertEqual(puzzle.request("Next Sudoku move", board), puzzle.Puzzle("chrome", "step", resume=board))
        self.assertEqual(puzzle.request("Fix Sudoku mistakes in Chrome", board),
                         puzzle.Puzzle("chrome", "correct", resume=board))
        self.assertEqual(puzzle.request("Fix and solve Sudoku in Chrome", board),
                         puzzle.Puzzle("chrome", "repair", resume=board))
        self.assertEqual(puzzle.request("Undo Sudoku in Chrome", board),
                         puzzle.Puzzle("chrome", "undo", resume=board))
        self.assertEqual(puzzle.request("Solve this Sudoku in Edge", board), puzzle.Puzzle("msedge", "solve"))
        self.assertNotIn("a"*64, repr(board))

    def test_fresh_puzzle_is_distinct_from_a_named_or_supplied_board(self):
        with patch.object(sudoku, "generate") as generate:
            for app in ("chrome", "edge"):
                words = voice.vocabulary(False, ask=True, browser="named")
                for phrase, task in (("open a new sudoku", "open"), ("open and solve a new sudoku", "solve")):
                    command = puzzle.request(words[phrase + " in " + app])
                    self.assertTrue(command.fresh and not command.grid and not command.resume)
                    self.assertEqual(command.task, task)
                    self.assertEqual(command.fresh, "new")
                    hard = puzzle.request(words[phrase.replace("new", "hard") + " in " + app])
                    self.assertEqual((hard.task, hard.fresh), (task, "hard"))
            for text in ("Open a new Sudoku " + sudoku.PRACTICE, "Open a new Sudoku then submit",
                         "Open a new Sudoku in Firefox", "Open a new Sudoku in Edge in Chrome"):
                self.assertIsNone(puzzle.request(text))
            generate.assert_not_called()

    def test_given_rows_and_last_dot(self):
        grid = sudoku.PRACTICE[:-1] + "0"
        for separator in ("", "/", " "):
            clues = separator.join(grid[i:i+9] for i in range(0, 81, 9)).replace("0", ".")
            command = puzzle.request("Solve Sudoku " + clues)
            self.assertEqual(command, puzzle.Puzzle("msedge", "solve", grid))
            self.assertNotIn(grid, repr(command))
        for bad in ("Open Sudoku --new-window", "Open Sudoku in Chrome in Chrome", "Open Sudoku in Firefox",
                    "Open Sudoku then submit", "Open Sudoku then solve it and submit", "Open Sudoku in Edge\n",
                    "Solve Sudoku " + "9"*82, "Solve Sudoku " + "０"*81, "Open Sudoku https://example.org",
                    "Solve any puzzle in Edge", "Find my password in Chrome", None):
            self.assertIsNone(puzzle.request(bad), bad)

    def test_speech_only_permits_unscoped_moves_for_a_verified_board(self):
        for kind in ("named", "puzzle"):
            words = voice.vocabulary(False, ask=True, browser=kind)
            self.assertLessEqual(len(voice.grammar_frame(words)), 72 * 1024 + 4)
            self.assertEqual("solve sudoku" in words, kind == "puzzle")
            for app in ("chrome", "edge"):
                for phrase, action in (("open and solve sudoku", "Open and solve"), ("open sudoku", "Open board"),
                                       ("solve this sudoku", "Solve"), ("next sudoku move", "Fill one"),
                                       ("check my sudoku", "Check board"), ("sudoku hint", "Show hint"),
                                       ("undo sudoku", "Undo cells")):
                    self.assertEqual(puzzle.request(words[phrase+" in "+app]).action, action)

    def test_separate_permissions(self):
        panel = Mock()
        panel.auto_open.get.return_value = panel.auto_sites.get.return_value = True
        for can_start in (False, True):
            for can_edit in (False, True):
                panel.allow_start.get.return_value = can_start
                panel.auto_sudoku.get.return_value = can_edit
                for name, expected in (("Open and solve", can_start and can_edit),
                                       ("Open board", can_start and can_edit), ("Solve", can_edit),
                                       ("Fill one", can_edit), ("Undo cells", False)):
                    panel.navigation_action.return_value = name
                    self.assertEqual(Panel.automatic_action(panel), expected)


class BoardWindow(TestCase):
    def setUp(self):
        self.stop = ApprovalStop()
        self.work = Workspace(Mock(config={"safety": {"max_batch": 8}}))
        self.desktop = Mock()
        self.desktop.ready.return_value = True
        self.boundary = (11, 41)
        self.sample = self.enterContext(patch("skyfall.puzzle_window.interruption.input_reader"))
        self.sample.return_value.return_value = self.boundary
        self.enterContext(patch.object(puzzle, "os", SimpleNamespace(name="nt")))
        self.enterContext(patch.object(puzzle.named_window, "Desktop", return_value=self.desktop))
        self.caller = self.enterContext(patch.object(puzzle.target, "caller", return_value=nullcontext(Mock())))
        self.path = Path("Browser/chrome.exe")
        self.image = self.enterContext(patch.object(puzzle.launch, "executable", return_value=nullcontext(self.path)))
        self.launch = self.enterContext(patch.object(puzzle, "_launch"))
        self.turn = self.enterContext(patch.object(puzzle.sudoku, "run_verified"))

    def test_preflight_without_browser(self):
        for command, expected in (("Open Sudoku", "practice"), ("Open and solve Sudoku", "unique"),
                                  ("Solve Sudoku " + "1"*81, "invalid"), ("Undo Sudoku in Edge", "stale")):
            self.assertEqual(puzzle.run(self.work, puzzle.request(command), self.boundary, self.stop,
                                        preview=True)[0], expected)
        self.assertEqual(puzzle.run(self.work, puzzle.request("Solve Sudoku " + "."*81),
                                    self.boundary, self.stop)[0], "ambiguous")
        self.launch.assert_not_called()
        self.caller.assert_not_called()
        self.turn.assert_not_called()

    def test_generated_board_preview_and_generation_failure_never_launch(self):
        with patch.object(sudoku, "generate", return_value=None) as generate:
            command = puzzle.request("Open and solve a new Sudoku in Chrome")
            self.assertEqual(puzzle.run(self.work, command, self.boundary, self.stop, preview=True), ("fresh", 0))
            generate.assert_not_called()
            self.assertEqual(puzzle.run(self.work, command, self.boundary, self.stop), ("limit", 0))
            generate.assert_called_once()
        self.launch.assert_not_called()
        self.turn.assert_not_called()

    def test_only_a_new_stable_window(self):
        old = (10, 42, 3)
        new = (10, 43, 3)  # Chrome can hand off to an existing process.
        self.desktop.roots.side_effect = [[old], [old, new], [old, new]]
        self.assertEqual(puzzle._new_window(self.desktop, {42}, self.boundary, self.stop), new[:2])
        self.desktop.roots.side_effect = [[old, new]]
        with self.assertRaisesRegex(ProbeError, "named_ambiguous"):
            puzzle._new_window(self.desktop, set(), self.boundary, self.stop)
        for sample in ((12, 41), (11, 42)):
            self.desktop.roots.side_effect = [[old, new]]
            self.sample.return_value.return_value = sample
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                puzzle._new_window(self.desktop, {42}, self.boundary, self.stop)

    def test_never_rebind_or_launch_for_a_missing_or_changed_board(self):
        prior = self.work.sudoku_target = puzzle.Board("chrome", 10, 42, "e"*64)
        self.desktop.roots.return_value = [(10, 42, 3)]
        owner = Mock()
        owner.image_path.return_value = str(self.path)
        with patch.object(puzzle.target, "bind", return_value=nullcontext(owner)):
            cmd = puzzle.request("Solve Sudoku", prior)
            self.turn.return_value = ("stale", 0)
            self.assertEqual(puzzle.run(self.work, cmd, self.boundary, self.stop), ("stale", 0))
            accept = self.turn.call_args.kwargs["accept"]
            self.assertFalse(accept("a"*64, sudoku.PRACTICE))
            self.assertTrue(accept(prior.identity, sudoku.PRACTICE))
            self.desktop.roots.return_value = [(10, 43, 3)]
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                puzzle.run(self.work, cmd, self.boundary, self.stop)
            self.work.sudoku_target = None
            self.assertEqual(puzzle.run(self.work, cmd, self.boundary, self.stop), ("stale", 0))
        self.launch.assert_not_called()
        self.turn.assert_called_once()

    def test_no_write_for_unapproved_board_or_open_only(self):
        for task, valid, state in (("solve", False, "stale"), ("open", True, "opened")):
            proc = Mock(stdout=BytesIO(f"ready {'d'*64} {sudoku.PRACTICE}\n".encode()), stdin=BytesIO())
            result = sudoku.exchange(proc, task, None, False, Mock(), accept=lambda *_: valid)
            self.assertEqual(result, (state, 0, None))
            self.assertEqual(proc.stdin.getvalue(), b"stop\n")

    def test_stalled_helper_after_stop_gets_one_final_read(self):
        self.stop.set()
        for graceful in (True, False):
            finished = Mock()
            finished.wait.side_effect = [False, graceful]
            proc = Mock()
            proc.poll.return_value = None
            sudoku._watch_helper(proc, self.stop, finished)
            self.assertEqual(proc.kill.call_count, int(not graceful))
            self.assertEqual(finished.wait.call_args.args, (.55,))

    def test_missing_reply_preserves_only_the_verified_prefix(self):
        identity = "d" * 64
        proc = Mock(stdout=BytesIO(f"ready {identity} {sudoku.PRACTICE}\nclues {sudoku.PRACTICE}\nbatch 8\n".encode()), stdin=BytesIO())
        state, count, receipt = sudoku.exchange(proc, "solve", None, False, Mock())
        self.assertEqual((state, count), ("changed", 8))
        self.assertEqual(receipt.after.count("0"), sudoku.PRACTICE.count("0") - 8)
        self.assertEqual(sudoku.proposal("undo", identity, receipt.after, receipt, Mock()), ("restore", sudoku.PRACTICE))
        changed = receipt.after.replace("0", "1", 1)
        self.assertEqual(sudoku.proposal("undo", identity, changed, receipt, Mock()), ("stale", None))

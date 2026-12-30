"""Quick bar Sudoku uses the original browser lease through the real pipe protocol."""
from contextlib import nullcontext
from io import BytesIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import puzzle_window as puzzle, sudoku
from skyfall.ask import Workspace
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError


KEY = "a" * 64
GRID = sudoku.PRACTICE
BLANKS = GRID.count("0")


class SudokuHere(TestCase):
    def setUp(self):
        self.work = Workspace(Mock(config={"safety": {"max_batch": 8}}))
        self.stop = ApprovalStop()
        self.boundary = (78, 99)
        self.window = Mock(app="chrome", pid=15, handle=25)
        self.window.trusted_image.return_value = nullcontext()
        self.board = puzzle.Board("chrome", 15, 25, KEY)
        self.enterContext(patch.object(puzzle, "os", SimpleNamespace(name="nt")))
        for module, name in ((puzzle, "_launch"), (puzzle.named_window, "Desktop"),
                             (puzzle.named_window, "select"), (puzzle.launch, "executable")):
            self.enterContext(patch.object(module, name, side_effect=AssertionError("rediscovered browser")))
        self.guard = Mock(stop=self.stop)
        self.guard.signal.key = "test"
        self.guard.check.side_effect = self.check
        self.dispatch = self.enterContext(patch.object(sudoku, "DispatchGuard", return_value=nullcontext(self.guard)))
        self.enterContext(patch.object(sudoku, "compiled_helper", return_value=nullcontext("BrowserNav")))
        self.launch = self.enterContext(patch.object(sudoku, "subprocess")).Popen
        self.addCleanup(self.window.close.assert_not_called)

    def check(self):
        if self.stop.is_set():
            raise ProbeError("tabs_cancelled")

    def turn(self, task, reply="", *, grid=GRID, key=KEY, progress=None):
        clues = "" if task == "undo" else f"clues {GRID}\n"
        output = f"ready {key} {grid}\n{clues}{reply}\n".encode()
        self.pipe = BytesIO()
        proc = Mock(stdin=self.pipe, stdout=BytesIO(output))
        proc.wait.return_value = 0
        self.launch.return_value = nullcontext(proc)
        return self.work.sudoku_here(task, self.window, boundary=self.boundary, stop=self.stop, progress=progress)

    def test_edge_hint_then_check_stays_on_one_board_without_writes(self):
        self.window.app = "msedge"
        result = self.turn("hint", "verified")
        self.assertEqual((result.kind, result.outcome, result.title), ("sudoku", "hint", "Sudoku hint"))
        self.assertIn("Row ", result.detail)
        self.assertTrue(self.pipe.getvalue().startswith(b"inspect\nhint "))
        self.window.trusted_image.assert_called_once_with(self.stop)
        self.dispatch.assert_called_once_with(self.boundary, self.stop, target_focus=25)
        self.assertEqual(self.launch.call_args.args[0], ["BrowserNav", "15", "25", "msedge", "sudoku", "test", "8"])
        self.window.verify.assert_any_call(self.stop)
        self.window.verify.assert_called_with(None)
        self.window.focus.assert_called_once_with(self.guard)
        self.assertEqual(self.work.sudoku_target, puzzle.Board("msedge", 15, 25, KEY))
        self.assertEqual(self.turn("check", "verified").outcome, "checked")
        self.assertEqual(self.pipe.getvalue(), b"inspect\nchecked\n")
        self.assertIsNone(self.work.sudoku_receipt)
        self.assertIsNone(self.work.pid)
        self.assertIsNone(self.work.check)

    def test_one_cell_then_undo(self):
        result = self.turn("step", "done 1")
        self.assertEqual(result.outcome, "filled")
        self.assertIn("Row ", result.detail)
        receipt = self.work.sudoku_receipt
        self.assertEqual(self.turn("resume").outcome, "stale")
        self.assertEqual(self.turn("check", "verified", grid=receipt.after).outcome, "checked")
        self.assertIs(self.work.sudoku_receipt, receipt)
        self.assertEqual(self.turn("undo", "done 1", grid=receipt.after).outcome, "undone")
        self.assertEqual(self.pipe.getvalue(), f"undo {GRID}\n".encode())
        self.assertIsNone(self.work.sudoku_receipt)

    def interrupted(self):
        progress = Mock(side_effect=lambda *_: self.stop.set())
        result = self.turn("solve", "batch 8\nchanged 8", progress=progress)
        self.assertEqual(result.outcome, "interrupted")
        self.assertIn("Resume Sudoku", result.detail)
        progress.assert_called_once_with(8, BLANKS)
        self.assertTrue(self.pipe.getvalue().endswith(b"\nstop\n"))
        self.assertEqual(self.work.sudoku_target, self.board)
        receipt = self.work.sudoku_receipt
        self.assertEqual(receipt.continuation, "solve")
        self.stop.clear()
        return receipt

    def test_undo_verified_prefix_directly(self):
        receipt = self.interrupted()
        self.assertEqual(self.turn("undo", "done 8", grid=receipt.after).outcome, "undone")
        self.assertEqual(self.pipe.getvalue(), f"undo {GRID}\n".encode())
        self.assertIsNone(self.work.sudoku_receipt)

    def test_resume_then_restore_whole_board(self):
        receipt = self.interrupted()
        result = self.turn("resume", f"done {BLANKS - 8}", grid=receipt.after)
        self.assertEqual(result.outcome, "solved")
        self.assertIn(f"all {BLANKS} entries", result.detail)
        final = self.work.sudoku_receipt
        self.assertFalse(final.unfinished)
        self.assertEqual(final.before, GRID)
        self.assertEqual(self.turn("undo", f"done {BLANKS}", grid=final.after).outcome, "undone")
        self.assertEqual(self.pipe.getvalue(), f"undo {GRID}\n".encode())

    def test_stale_tab_or_edited_grid_stops_before_focus(self):
        receipt = self.interrupted()
        self.window.focus.reset_mock()
        for task in ("solve", "step"):
            self.assertEqual(self.turn(task, grid=receipt.after).outcome, "stale")
            self.assertEqual(self.pipe.getvalue(), b"")  # rejected even before the helper starts
            self.assertIs(self.work.sudoku_receipt, receipt)
        for task in ("hint", "check", "undo", "resume"):
            for key, grid in ((KEY, GRID), ("b" * 64, receipt.after)):
                self.assertEqual(self.turn(task, grid=grid, key=key).outcome, "stale")
                self.assertEqual(self.pipe.getvalue(), b"stop\n")
                self.assertIs(self.work.sudoku_receipt, receipt)
                self.assertEqual(self.work.sudoku_target, self.board)
        self.window.focus.assert_not_called()

    def test_solve_will_not_replace_a_single_move_on_another_board(self):
        self.turn("step", "done 1")
        receipt = self.work.sudoku_receipt
        self.window.focus.reset_mock()
        self.assertEqual(self.turn("solve", grid=receipt.after, key="b" * 64).outcome, "stale")
        self.assertEqual(self.pipe.getvalue(), b"stop\n")
        self.assertIs(self.work.sudoku_receipt, receipt)
        self.window.focus.assert_not_called()

    def test_window_mismatch_or_unrelated_undo_does_not_start_helper(self):
        receipt = self.work.sudoku_receipt = sudoku.Receipt(KEY, GRID, GRID)
        for prior in (None, puzzle.Board("msedge", 15, 25, KEY), puzzle.Board("chrome", 16, 25, KEY),
                      puzzle.Board("chrome", 15, 26, KEY), puzzle.Board("chrome", 15, 25, "b"*64)):
            self.work.sudoku_target = prior
            for task in ("step", "solve", "undo"):
                self.assertEqual(self.turn(task).outcome, "stale")
                self.assertIs(self.work.sudoku_receipt, receipt)
        self.window.trusted_image.assert_not_called()
        self.launch.assert_not_called()

    def test_replaced_undo_while_reading_board_cannot_be_overwritten_by_stale_reply(self):
        new_board = puzzle.Board("msedge", 51, 22, "f"*64)
        new_receipt = sudoku.Receipt(new_board.identity, GRID, GRID.replace("0", "4", 1))

        def replace_during_handshake(_):
            if self.window.verify.call_count == 2:
                self.work.sudoku_target, self.work.sudoku_receipt = new_board, new_receipt

        self.window.verify.side_effect = replace_during_handshake
        self.assertEqual(self.turn("solve").outcome, "stale")
        self.assertEqual(self.pipe.getvalue(), b"stop\n")
        self.window.focus.assert_not_called()
        self.assertIs(self.work.sudoku_target, new_board)
        self.assertIs(self.work.sudoku_receipt, new_receipt)

    def test_unverified_reply_never_drops_a_verified_prefix(self):
        receipt = self.interrupted()
        self.assertEqual(self.turn("step", grid=receipt.after).outcome, "stale")
        self.assertEqual(self.turn("resume", "done 99", grid=receipt.after).outcome, "changed")
        self.assertIs(self.work.sudoku_receipt, receipt)

    def test_no_repair_or_missing_continuation(self):
        self.assertEqual(self.turn("undo").outcome, "stale")
        self.assertEqual(self.turn("resume").outcome, "stale")
        self.work.sudoku_target = self.board
        for prior in ("repair", "correct"):
            receipt = self.work.sudoku_receipt = sudoku.Receipt(KEY, GRID, GRID, True, True, prior)
            for task in ("resume", "step", "solve", "undo"):
                self.assertEqual(self.turn(task).outcome, "stale")
                self.assertIs(self.work.sudoku_receipt, receipt)
        self.launch.assert_not_called()

    def test_only_approved_commands_on_unconnected_browser(self):
        for task in ("open", "correct", "repair", "solve sudoku", None):
            with self.assertRaisesRegex(ProbeError, "tabs_invalid_request"):
                self.turn(task)
        self.window.app = "code"
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.turn("step")
        self.window.app = "chrome"
        self.work.pid = 15
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.turn("solve")
        self.work.pid = None
        self.stop.set()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.turn("check")
        self.window.trusted_image.assert_not_called()
        self.launch.assert_not_called()

    def test_image_verification_failure_does_not_fallback(self):
        self.window.trusted_image.side_effect = ProbeError("launch_untrusted")
        with self.assertRaisesRegex(ProbeError, "launch_untrusted"):
            self.turn("solve")
        self.launch.assert_not_called()
        self.window.focus.assert_not_called()

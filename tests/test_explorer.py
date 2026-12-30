"""Selection, Windows sharing and the one-shot handshake. No live navigation."""
from contextlib import nullcontext
from datetime import date, datetime, timedelta
from io import BytesIO
import os
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from skyfall import audit, explorer, explorer_goals
from skyfall.ask import Workspace
from skyfall.explorer_goals import FOLDERS, Goal
from skyfall.ollama import ProbeError


class SelectionTests(TestCase):
    def setUp(self):
        # Avoid real user folder redirection and virtual shell aliases under TEMP.
        self.root = Path(self.enterContext(TemporaryDirectory(dir=Path.cwd()))).absolute()
        self.folder = self.root / "Folder"
        self.folder.mkdir()
        self.stop = Event()
        self.a, self.b = self.folder/"Draft.pdf", self.folder/"Chart.PDF"
        self.a.write_bytes(b"abc")
        self.b.write_bytes(b"d")
        os.utime(self.a, (1700000000, 1700000000))
        os.utime(self.b, (1700000060, 1700000060))

    def choose(self, order):
        return explorer._select(self.folder, Goal("documents", order, "pdf"), self.stop)[0]

    def test_rank_by_size_and_time_ignores_unrelated_entries_without_reading_bytes(self):
        (self.folder/"Other.pdf").mkdir()
        (self.folder/"Other.pdf"/"Latest.pdf").write_bytes(b"nested")
        for name in ("Passwords.pdf", "Draft.pdf.exe", "Other.docx", "Guide.lnk", "Plan.docx.pdf"):
            (self.folder/name).write_bytes(b"unrelated")
        with patch.object(Path, "open", side_effect=AssertionError("file contents")):
            for order, expected in (("newest", self.b), ("oldest", self.a),
                                    ("largest", self.a), ("smallest", self.b)):
                self.assertEqual(self.choose(order), expected.name)
            exact = Goal("documents", "exact", name="chart.pdf")
            self.assertEqual(explorer._select(self.folder, exact, self.stop)[0], self.b.name)
            with patch.object(explorer.os, "scandir", side_effect=AssertionError("folder enumeration")):
                self.assertIsNone(explorer._select(self.folder, Goal("desktop"), self.stop))

    def test_combined_rank_and_budget_are_global(self):
        other = self.root/"Other"
        other.mkdir()
        extra = other/self.a.name
        extra.write_bytes(b"ab")
        goal = explorer_goals.request("Select the second largest PDF across Documents and Downloads")
        self.assertIn("across Documents and Downloads", explorer.preview(goal, False))
        def choose():
            with patch.object(Path, "open", side_effect=AssertionError("read contents")):
                return explorer._select(self.folder, goal, self.stop, other)
        self.assertEqual(choose()[2], other)
        with patch.object(explorer, "_LIMIT", 2), self.assertRaisesRegex(ProbeError, "too_many"):
            choose()
        extra.write_bytes(b"abc")
        with self.assertRaisesRegex(ProbeError, "ambiguous"):
            choose()
        with self.assertRaisesRegex(ProbeError, "unavailable"):
            explorer._select(self.folder, goal, self.stop, self.folder)
        self.stop.set()
        with self.assertRaisesRegex(ProbeError, "cancelled"):
            choose()

    @skipUnless(os.name == "nt", "Windows file sharing")
    def test_competitor_in_other_folder_changes_before_handoff(self):
        other = self.root/"Other"
        other.mkdir()
        extra = other/"Other.pdf"
        extra.write_bytes(b"abcde")
        goal = explorer_goals.request("Select the largest PDF across Documents and Downloads")
        def intercept(run, folder, selected, stop, boundary, verify):
            self.assertEqual((folder, selected), (other, extra))
            self.a.write_bytes(b"now larger")
            verify()
            self.fail("changed winner accepted")
        with (patch.object(explorer, "_folder", side_effect={"documents": self.folder, "downloads": other}.__getitem__),
              patch.object(explorer.target, "caller", return_value=nullcontext(Mock())),
              patch.object(explorer, "DispatchGuard", return_value=nullcontext(Mock())),
              patch.object(explorer, "_launch", side_effect=intercept)):
            self.assertEqual(explorer.navigate(None, goal, self.stop, (11, 42)), "changed")

    def test_local_midnight_filters_before_ranking_and_never_falls_back(self):
        midnight = int(datetime(2025, 1, 1).timestamp())
        os.utime(self.a, (midnight - 1, midnight - 1))
        os.utime(self.b, (midnight, midnight))
        with (patch.object(explorer, "date", wraps=date) as clock,
              patch.object(Path, "open", side_effect=AssertionError("file contents"))):
            clock.today.return_value = date(2025, 1, 1)
            for day, winner in (("today", self.b), ("yesterday", self.a)):
                goal = Goal("documents", "largest", "pdf", day=day)
                self.assertEqual(explorer._select(self.folder, goal, self.stop)[0], winner.name)
                self.assertIn("modified " + day, explorer.preview(goal, False))
            clock.today.return_value += timedelta(days=2)
            with self.assertRaisesRegex(ProbeError, "missing"):
                explorer._select(self.folder, goal, self.stop)

    def test_second_and_third_rank_after_filtering_and_ties_on_either_side(self):
        def pick(words):
            goal = explorer_goals.request(words)
            return explorer._select(self.folder, goal, self.stop)[0]

        text = "Select the third-largest PDF in Downloads"
        with self.assertRaisesRegex(ProbeError, "missing"):
            pick(text)
        goal = explorer_goals.request(text)
        self.assertIn("Fewer than 3", explorer.outcome(goal, "missing")[1])
        self.assertIn("third largest", explorer.preview(goal, False))
        for index, size in enumerate((9, 2, 6, 4)):
            path = self.folder / f"Mix {size}.pdf"
            path.write_bytes(b"x" * size)
            os.utime(path, (1600000000 + index * 60,) * 2)
        with patch.object(Path, "open", side_effect=AssertionError("file contents")):
            for order, size in (("second most recent", 6), ("third oldest", 6),
                                ("second smallest", 4), ("third largest", 4)):
                words = f'Find the {order} PDF matching "Mix" in Downloads'
                self.assertEqual(pick(words), f"Mix {size}.pdf")
        (self.folder / "Equal.pdf").write_bytes(b"x" * 6)
        for order in ("second", "third"):
            with self.assertRaisesRegex(ProbeError, "ambiguous"):
                pick(f"Select the {order} largest PDF in Downloads")
        self.assertEqual(pick("Select the largest PDF in Downloads"), "Mix 9.pdf")

    def test_filename_filter_precedes_ranking_and_requires_unique_unranked_result(self):
        a, b = self.folder/"Grid Plan.pdf", self.folder/"Grid Plan (1).PDF"
        a.write_bytes(b"abc")
        b.write_bytes(b"d")
        os.utime(a, (1600000000, 1600000000))
        os.utime(b, (1600000060, 1600000060))
        for other in ("Grid Plan.png", "Grid Passwords.pdf", "Grid.exe.pdf"):
            (self.folder / other).write_bytes(b"other")
        with patch.object(Path, "open", side_effect=AssertionError("file contents")):
            for order, winner in (("newest", b), ("smallest", b), ("largest", a), ("oldest", a)):
                goal = Goal("documents", order, "pdf", fragment="gRID p")
                self.assertEqual(explorer._select(self.folder, goal, self.stop)[0], winner.name)
                self.assertNotIn("gRID p", explorer.preview(goal, False))
            goal = Goal("documents", "matching", "pdf", fragment="Grid")
            with self.assertRaisesRegex(ProbeError, "ambiguous"):
                explorer._select(self.folder, goal, self.stop)
            for fragment in ("pdf", "rid Pa", "exe"):
                with self.assertRaisesRegex(ProbeError, "missing"):
                    explorer._select(self.folder, Goal("documents", "matching", "pdf", fragment=fragment), self.stop)
            goal = Goal("documents", "matching", "pdf", fragment="raf")
            self.assertEqual(explorer._select(self.folder, goal, self.stop)[0], self.a.name)

    @skipUnless(os.name == "nt", "Windows file sharing")
    def test_screenshot_rechecks_winner_and_never_substitutes_an_older_png(self):
        chosen = self.folder / "Screenshot 20261230 103000.png"
        chosen.write_bytes(b"test")
        other = self.folder / "Other.jpg"
        with patch.object(explorer, "_folder", return_value=self.folder):
            with self.assertRaisesRegex(ProbeError, "changed"):
                with explorer.latest_screenshot(self.stop) as path:
                    self.assertEqual(path, chosen)
                    other.write_bytes(b"newer")
                    os.utime(other, (chosen.stat().st_mtime + 10,) * 2)
            with self.assertRaisesRegex(ProbeError, "format"):
                with explorer.latest_screenshot(self.stop):
                    self.fail("skipped the newest image")
            os.utime(other, ns=(chosen.stat().st_mtime_ns,) * 2)
            with self.assertRaisesRegex(ProbeError, "ambiguous"):
                with explorer.latest_screenshot(self.stop):
                    self.fail("picked one of two tied images")
            self.stop.set()
            with self.assertRaisesRegex(ProbeError, "cancelled"):
                with explorer.latest_screenshot(self.stop):
                    self.fail("continued after interruption")

    def test_stop_on_ties_no_match_scan_limit_and_interruption(self):
        os.utime(self.a, (1700000060, 1700000060))
        with self.assertRaisesRegex(ProbeError, "ambiguous"):
            self.choose("newest")
        self.assertEqual(self.choose("largest"), self.a.name)
        with self.assertRaisesRegex(ProbeError, "missing"):
            explorer._select(self.folder, Goal("downloads", "newest", "drawing"), self.stop)
        with patch.object(explorer, "_LIMIT", 1), self.assertRaisesRegex(ProbeError, "too_many"):
            self.choose("largest")
        self.stop.set()
        with self.assertRaisesRegex(ProbeError, "cancelled"):
            self.choose("newest")

    def test_only_local_regular_files_with_one_link_and_stable_identity(self):
        info = SimpleNamespace(st_mode=stat.S_IFREG, st_ino=1, st_nlink=1, st_dev=1, st_size=2, st_mtime_ns=3)
        self.assertEqual(explorer._stamp(info), (1, 1, 2, 3))
        for flag in (0x2, 0x4, 0x400, 0x1000, 0x40000, 0x400000):
            with patch.object(info, "st_file_attributes", flag, create=True):
                self.assertIsNone(explorer._stamp(info))
        for key, value in (("st_mode", stat.S_IFLNK), ("st_nlink", 2), ("st_ino", 0)):
            with patch.object(info, key, value):
                self.assertIsNone(explorer._stamp(info))

    @skipUnless(os.name == "nt", "Windows file sharing")
    def test_second_process_cannot_rename_directory_or_modify_winner_during_handoff(self):
        # All attempted changes are confined to our synthetic directory.
        code = """
from pathlib import Path
import sys
p = Path('Folder')
f = p/'Chart.PDF'
for action in (lambda: f.open('ab'), lambda: f.rename(p/'Other.pdf'), lambda: p.rename('Other')):
    try:
        action()
    except PermissionError:
        continue
    sys.exit(1)
"""
        with explorer.Folder(self.folder):
            with explorer._pin(self.b, explorer._stamp(self.b.lstat())):
                subprocess.run([sys.executable, "-I", "-S", "-B", "-c", code], cwd=self.root,
                               timeout=10, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
            self.b.rename(self.folder/"Other.pdf")
        self.folder.rename(self.root/"Other")

    @skipUnless(os.name == "nt", "Windows file sharing")
    def test_guard_rechecks_folder_identity_and_winner_before_dispatch(self):
        approval = (11, 42)
        goal = Goal("documents", "newest", "pdf")
        def intercept(run, folder, selected, stop, boundary, verify):
            self.assertEqual(selected, self.b)
            os.utime(self.a, (1700000120, 1700000120))
            verify()
            self.fail("winner changed")
        with (patch.object(explorer, "_folder", return_value=self.folder) as lookup,
              patch.object(explorer.target, "caller", return_value=nullcontext(Mock())),
              patch.object(explorer, "DispatchGuard", return_value=nullcontext(Mock())),
              patch.object(explorer, "_launch", side_effect=intercept)):
            self.assertEqual(explorer.navigate(None, goal, self.stop, approval), "changed")
            self.assertEqual(lookup.call_count, 2)
            lookup.side_effect = (self.folder, self.root/"Other")
            with patch.object(explorer, "_launch", side_effect=lambda *args: args[-1]()):
                self.assertEqual(explorer.navigate(None, goal, self.stop, approval), "changed")


class ExplorerProtocolTests(TestCase):
    def setUp(self):
        self.run, self.verify, self.stop = Mock(), Mock(), Event()
        self.folder = Path("SyntheticFolder")
        self.selected = self.folder/"Demo.pdf"
        self.enterContext(patch.object(explorer.named_window, "Desktop", return_value=Mock()))
        self.enterContext(patch.object(explorer.launch, "executable", return_value=nullcontext("signed")))
        self.pid = self.enterContext(patch.object(explorer.launch, "_shell_pid", return_value=701))
        self.enterContext(patch.object(explorer, "compiled_helper", return_value=nullcontext("trusted-helper")))
        self.child = self.enterContext(patch.object(explorer, "helper_process"))

    def send(self, *responses):
        self.pipe = BytesIO()
        self.receive = Mock(side_effect=responses)
        self.child.return_value = nullcontext((SimpleNamespace(stdin=self.pipe), self.receive))
        return explorer._launch(self.run, self.folder, self.selected, self.stop, (22, 71), self.verify)

    def test_private_pipe_success_and_unconfirmed_outcomes(self):
        for value in ("verified", "accepted", "failed", "cancelled", "bad", ProbeError("native_incomplete")):
            self.assertEqual(self.send("ready", value, None),
                             value if value in ("verified", "accepted", "failed", "cancelled") else "uncertain")
            self.child.assert_called_with("trusted-helper", run=self.run)
            self.assertEqual(self.pipe.getvalue(), explorer._prepared(self.folder, self.selected) + b"go 22 71\n")
        self.assertEqual(self.send("ready", "verified", ProbeError("native_failed")), "uncertain")

    def test_stop_after_dispatch_cannot_authorize_a_retry_or_report_success(self):
        for replies in (("ready",), ("ready", "verified")):
            self.assertEqual(self.send(*replies, ProbeError("control_cancelled")), "uncertain")
            waiting = self.receive.call_args.kwargs["cancelled"]
            self.assertIs(waiting.stop, self.stop)
            self.assertEqual(waiting.approved_tick, 22)
            self.assertEqual(self.pipe.getvalue().count(b"go "), 1)

    def test_cannot_dispatch_on_stale_shell_wrong_response_or_cancel(self):
        self.assertEqual(self.send("verified"), "unavailable")
        self.assertNotIn(b"go ", self.pipe.getvalue())
        self.pid.side_effect = (701, 702)
        self.assertEqual(self.send("ready"), "unavailable")
        self.assertNotIn(b"go ", self.pipe.getvalue())
        self.verify.assert_not_called()
        self.pid.side_effect = None
        self.verify.side_effect = self.stop.set
        self.assertEqual(self.send("ready"), "cancelled")
        self.assertNotIn(b"go ", self.pipe.getvalue())

    def test_workspace_and_critic_have_no_private_fields(self):
        self.assertEqual(set(explorer._IDS), set(FOLDERS))
        work = Workspace(SimpleNamespace(run=self.run))
        def ask(text):
            return work.show_in_explorer(text, boundary=(22, 71), stop=self.stop)
        text = "Select Demo.pdf in Documents"
        with patch.object(explorer, "navigate", return_value="accepted") as navigate:
            work.pid = 14
            with self.assertRaises(ProbeError):
                ask(text)
            work.pid = None
            self.assertEqual(ask("Select Tool.exe in Documents").outcome, "abstain")
            navigate.assert_not_called()
            self.assertEqual(ask(text).title, "Check File Explorer")
            self.run.emit.assert_called_once_with({"event": "explorer_navigation", "status": "accepted"})
        for status in ("verified", "accepted", "ambiguous", "missing", "failed", "changed", "uncertain"):
            row = audit.public_row(dict(event="explorer_navigation", status=status, request=text, filename="Demo.pdf"))
            self.assertEqual(row, dict(event="explorer_navigation", status="verified" if status == "verified" else "incomplete"))

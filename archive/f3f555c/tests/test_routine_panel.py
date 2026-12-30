"""Test saved navigation replay with a private input clock, without Tk, speech or an application."""
from contextlib import nullcontext
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import panel, routine_panel, voice
from skyfall.ask import Review, Workspace
from skyfall.system_status import Capacity
from skyfall.ollama import ProbeError
from skyfall.routines import from_command


class Value:
    def __init__(self, value):
        self.value = value

    def set(self, value):
        self.value = value

    def get(self):
        return self.value


class RoutinePanelTests(TestCase):
    def setUp(self):
        for module in (panel, routine_panel):
            self.enterContext(patch.object(module, "os", SimpleNamespace(name="nt")))
        self.input = self.enterContext(patch.object(routine_panel, "input_boundary", return_value=(5, 12)))
        p = self.p = panel.Panel.__new__(panel.Panel)
        p.ask_mode, p.auto_open, p.allow_start, p.ai = Value(True), Value(True), Value(False), Value(True)
        p.target_image, p.pid_text = None, Value("")
        p.work = Mock(pid=None, check=None)
        p.root, p.entry, p.detail, p.controls, p.message = (Mock() for _ in range(5))
        p.root.focus_get.return_value = p.entry
        p.stop, p.approved_routines, p.reviewed_routine = Event(), {}, None
        p.busy = p.closing = p.applying = p.drawing = False
        p.dispatch = Mock(side_effect=lambda job, done, **kw: done(job()))
        p.routine_store = Mock()
        p.routine_button = Mock()
        self.item = from_command("Morning setup", "Open Downloads in Chrome then Open Search in VS Code")
        p.text = Value("Run routine Morning setup")
        p.routine_store.read.return_value = 1, (self.item,)

    def pair(self, *, automatic=True):
        p = self.p
        alternative = from_command("Sound setup", "Open Settings in Chrome")
        p.routine_store.read.return_value = 2, (self.item, alternative)
        p.enable_routine(self.item, True)
        if automatic:
            p.enable_routine(alternative, True)
        p.text.set("If free RAM exceeds 8 GB, run routine Morning setup, otherwise run routine Sound setup")
        return alternative

    @patch("skyfall.system_status.read")
    def test_approval_covers_both_paths_and_sample_only_happens_on_run(self, read):
        p = self.p
        other = self.pair(automatic=False)
        p.enter(None)
        read.assert_not_called()
        p.dispatch.assert_not_called()
        detail = p.message.call_args.args[1]
        for word in ("8 GB", self.item.name, "Downloads", other.name, "Settings", "unavailable"):
            self.assertIn(word, detail)
        p.text.set(p.text.get().replace("8 GB", "8 GiB"))
        p.open_destination()
        read.assert_not_called()
        read.return_value = Capacity("ram", 12 << 30, 8 << 30)
        p.work.navigate_named.return_value = Review("navigation", "Done", "", "opened")
        p.open_destination()
        p.work.navigate_named.assert_called_once_with(other.command(), boundary=(5, 12), stop=p.stop,
                                                     ai=False, allow_start=False)
        p.work.navigate_sequence.assert_not_called()

    @patch("skyfall.system_status.read")
    def test_automatic_choice_resamples_on_replay_and_never_retries_another_branch(self, read):
        p = self.p
        other = self.pair()
        command = p.text.get()
        def run(text, **options):
            p.work.app_replay = text
            return Review("navigation", "Done", "", outcome)
        p.work.navigate_named.side_effect = p.work.navigate_sequence.side_effect = run
        read.side_effect = [Capacity("ram", 12*10**9, value) for value in (8*10**9, 8*10**9+1, 0)]
        outcome = "opened"
        p.enter(None)
        self.assertEqual(p.work.app_replay, command)
        self.assertEqual(p.work.navigate_named.call_args.args[0], other.command())
        p.enter(None)
        self.assertEqual(p.work.app_replay, command)
        self.assertEqual(p.work.navigate_sequence.call_args.args[0], self.item.command())
        outcome = "abstain"
        p.enter(None)
        self.assertIsNone(p.work.app_replay)
        self.assertEqual(p.work.navigate_named.call_count, 2)
        self.assertEqual(p.work.navigate_sequence.call_count, 1)
        self.assertEqual(read.call_count, 3)

    @patch("skyfall.system_status.read")
    def test_unavailable_capacity_and_stale_unselected_branch_fail_closed(self, read):
        p = self.p
        other = self.pair()
        read.side_effect = [None, Capacity("disk", 100, 0), Capacity("ram", 12*10**9, 9*10**9)]
        p.enter(None)
        p.enter(None)
        p.routine_store.read.return_value = 3, (self.item,)
        p.enter(None)
        self.assertFalse(p.routine_enabled(other) or p.routine_enabled(self.item))
        self.assertIsNone(p.work.app_replay)
        p.work.navigate_named.assert_not_called()
        p.work.navigate_sequence.assert_not_called()

    def test_malformed_choice_never_runs(self):
        p = self.p
        self.pair()
        for clause in ("", "If free RAM exceeds 0 GB, ", "If free RAM exceeds 2 MB, "):
            p.text.set(clause + "run routine Morning setup otherwise run routine Sound setup")
            p.enter(None)
        for other in ("Morning setup", "Missing", "Sound setup then open Chrome", "Sound setup otherwise run routine Test"):
            p.text.set("If free RAM exceeds 8 GB, run routine Morning setup, otherwise run routine " + other)
            p.enter(None)
        p.dispatch.assert_not_called()

    def test_choice_speech_aliases_fit_local_grammar(self):
        names = ("Morning setup", "Sound setup")
        self.pair()
        key = "if free ram exceeds eight gigabytes run morning setup otherwise sound setup"
        for browser in ("named", "puzzle"):
            words = voice.vocabulary(False, ask=True, browser=browser, routine_names=names)
            self.assertEqual(words[key], self.p.text.get())
            largest = tuple("A"*13 + c for c in "abcdefghijkl")
            self.assertTrue(voice.grammar_frame(voice.vocabulary(False, ask=True, browser=browser, routine_names=largest)))

    @patch("skyfall.system_status.read")
    def test_condition_bound_to_review_and_checked_at_execution(self, read):
        p = self.p
        p.text.set("If free disk space exceeds 10 GB, run routine Morning setup")
        p.enter(None)
        p.text.set("If free disk space exceeds 10 GiB, run routine Morning setup")
        p.open_destination()
        read.assert_not_called()
        p.work.navigate_sequence.assert_not_called()
        read.return_value = Capacity("disk", 20 << 30, 10 << 30)
        p.open_destination()
        read.assert_called_once_with("disk")
        p.work.navigate_sequence.assert_not_called()
        self.assertIsNone(p.work.app_replay)

    @patch("skyfall.system_status.read")
    def test_missing_wrong_or_interrupted_read_prevents_navigation(self, read):
        p = self.p
        p.enable_routine(self.item, True)
        p.text.set("If free VRAM exceeds 2 GB, run routine Morning setup")
        for sample in (None, Capacity("ram", 10**10, 10**10), object()):
            read.return_value = sample
            p.enter(None)
            read.assert_called_with("vram")
            self.assertIsNone(p.work.app_replay)
        read.side_effect = lambda kind: p.stop.set() or Capacity(kind, 6*10**9, 3*10**9)
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            p.enter(None)
        p.work.navigate_sequence.assert_not_called()

    @patch("skyfall.system_status.read")
    def test_single_app_replay_keeps_condition_only_after_verification(self, read):
        p = self.p
        item = from_command(self.item.name, "Open Chrome then open downloads")
        p.routine_store.read.return_value = 1, (item,)
        p.enable_routine(item, True)
        p.text.set("If free RAM exceeds 8 GB, run routine Morning setup")
        p.enter(None)
        read.assert_not_called()
        p.allow_start.set(True)
        read.return_value = Capacity("ram", 10**10, 8*10**9 + 1)

        def navigate(command, **kw):
            p.work.app_replay = command
            return Review("navigation", "Result", "", outcome)

        p.work.navigate_named.side_effect = navigate
        for outcome in ("opened", "abstain"):
            p.enter(None)
            self.assertEqual(p.work.app_replay, p.text.get() if outcome == "opened" else None)
        self.assertEqual(p.work.navigate_named.call_count, 2)

    def test_manual_review_is_single_use_and_startup_is_bound(self):
        p = self.p
        p.enter(None)
        self.assertEqual(p.reviewed_routine, (self.item, False, None))
        p.allow_start.set(True)
        p.open_destination()
        self.assertEqual(p.reviewed_routine, (self.item, True, None))
        p.dispatch.assert_not_called()
        p.open_destination()
        p.open_destination()
        p.work.navigate_sequence.assert_called_once()
        args, kw = p.work.navigate_sequence.call_args
        self.assertEqual(args, (self.item.command(),))
        self.assertTrue(kw["allow_start"])
        self.assertFalse(kw["ai"] or kw["explicit"])
        self.assertIsNone(p.reviewed_routine)

    def test_explicit_app_needs_both_switches_and_the_specific_routine(self):
        p = self.p
        item = from_command(self.item.name, "Open Chrome then open downloads")
        p.routine_store.read.return_value = 1, (item,)
        p.allow_start.set(True)
        p.enter(None)
        p.enable_routine(item, True)
        p.auto_open.set(False)
        p.enter(None)
        p.auto_open.set(True)
        p.allow_start.set(False)
        p.voice_draft(SimpleNamespace(text=p.text.get()))
        p.dispatch.assert_not_called()
        p.allow_start.set(True)
        p.voice_draft(SimpleNamespace(text=p.text.get()))
        p.work.navigate_named.assert_called_once_with(item.command(), boundary=(5, 12), stop=p.stop, ai=False,
                                                     allow_start=True)
        p.enable_routine(item, False)
        p.enter(None)
        self.assertEqual(p.dispatch.call_count, 1)

    def test_edit_ambiguous_or_connected_request_cannot_fall_through_to_model(self):
        p = self.p
        p.enable_routine(self.item, True)
        for phrase in ("If free RAM exceeds -8 GB, run routine Morning setup",
                       "If free RAM exceeds 8 GB, run routine Morning setup then open Chrome",
                       "Run routine Morning", "Run routine Morning setup then open Chrome",
                       "Run routine Morning setup!", "Run routine Morning  setup"):
            p.text.set(phrase)
            p.enter(None)
            p.preview_request()
        p.work.pid = 51
        p.voice_draft(SimpleNamespace(text="Run routine Morning setup"))
        p.dispatch.assert_not_called()
        p.work.navigate.assert_not_called()
        p.work.preview.assert_not_called()

    def test_voice_routine_cannot_refresh_an_interrupted_input_boundary(self):
        p = self.p
        p.enable_routine(self.item, True)
        with patch.object(panel, "input_boundary", return_value=(5, 12)):
            self.input.return_value = (6, 12)
            p.voice_draft(SimpleNamespace(text=p.text.get()), origin=(5, 12))
            p.dispatch.assert_not_called()
            self.assertEqual(p.message.call_args.args[0], "Voice action paused")
            self.input.return_value = (5, 12)
            p.voice_draft(SimpleNamespace(text=p.text.get()), origin=(5, 12))
            p.work.navigate_sequence.assert_called_once()
            self.assertEqual(p.work.navigate_sequence.call_args.kwargs["boundary"], (5, 12))

    def test_recheck_store_after_approval_before_any_dispatch_to_apps(self):
        p = self.p
        for problem in (ValueError(), OSError(), ProbeError("photo_changed"),
                        (2, ()), (3, (from_command(self.item.name, "Open Chrome"),))):
            with self.subTest(problem=problem):
                p.routine_store.read.side_effect = [problem]
                p.enable_routine(self.item, True)
                p.enter(None)
                self.assertFalse(p.routine_enabled(self.item))
                p.work.navigate_sequence.assert_not_called()
                p.work.navigate_named.assert_not_called()

    def test_input_change_while_rereading_records_cancels_execution(self):
        p = self.p
        p.enable_routine(self.item, True)
        self.input.side_effect = [(5, 12), (6, 12)]
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            p.enter(None)
        p.work.navigate_sequence.assert_not_called()

    def test_only_fully_verified_navigation_can_be_saved(self):
        work = Workspace(Mock(config={"safety": {"max_batch": 8}}))
        with (patch("skyfall.ask.os", SimpleNamespace(name="nt")),
              patch("skyfall.launch.acquire", return_value=nullcontext(((34, 56, Mock(), Mock()), False))),
              patch("skyfall.ask.bundled_helpers", return_value=False),
              patch("skyfall.navigation.navigate_many") as native):
            command = "Open VS Code then Open Search then Open Problems"
            native.return_value = ["opened", "present"]
            work.navigate_named(command, boundary=(11, 12), stop=Event())
            self.assertEqual(work.app_replay, command)
            for prior in ([], ["opened"], ["changed", "present"]):
                native.return_value = prior
                with self.assertRaises(ProbeError):
                    work.navigate_named(command, boundary=(11, 12), stop=Event())
                self.assertIsNone(work.app_replay)
            native.return_value = ["opened"]
            work.navigate_named("Where is the task manager in Chrome?", boundary=(11, 12), stop=Event())
            self.assertEqual(work.app_replay, "Open Browser Task Manager in Chrome")

    def test_voice_catalog_has_room_for_twelve_full_names_and_excludes_picked_windows(self):
        names = tuple("A" * 31 + c for c in "abcdefghijkl")
        key = "run routine " + names[0].lower()
        for browser in ("puzzle", "named"):
            words = voice.vocabulary(False, ask=True, browser=browser, routine_names=names)
            self.assertEqual(words[key], "Run routine " + names[0])
            self.assertTrue(voice.grammar_frame(words))
        for browser in ("chrome.exe", "code.exe", "desktop-tabs", None):
            self.assertNotIn(key, voice.vocabulary(False, ask=True, browser=browser, routine_names=names))
        for invalid in (names*2, ("valid|open chrome",), ("a"*33,), ("x\ny",)):
            with self.assertRaises(ProbeError):
                voice.vocabulary(False, ask=True, browser="named", routine_names=invalid)

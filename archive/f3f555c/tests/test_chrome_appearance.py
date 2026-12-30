from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall.ask import Workspace
from skyfall.audit import public_row
from skyfall.chrome_appearance import COMMANDS, Receipt, paired_phrases, plan, request
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError
from skyfall.panel import Panel
from skyfall.voice import grammar_frame, vocabulary


KEY = "b" * 64
FIRST = f"ready bar:{KEY}:1"
HOME = "a" * 64
BOTH = FIRST + f" home:{HOME}:0"
PAIR = "Show the bookmarks bar and show the Home button in Chrome"
UNDO = "Undo Chrome change"


class ChromeAppearance(unittest.TestCase):
    def test_exact_commands_no_chain_or_other_app(self):
        self.assertEqual(request("Please show the bookmark bar in Chrome.", "Chrome.exe"), ("bar", 0))
        self.assertEqual(request("Hide tab groups on the bookmarks bar", "chrome.exe"), ("groups", 0))
        self.assertEqual(request("Show bookmarks bar on new tabs only", "chrome.exe"), ("bar", 1))
        for text in ("Don't hide home button", "show bookmarks bar then hide home button",
                     "show bookmarks bar in Edge", "turn on sync", "turn off safe browsing",
                     "show home button?", "show home button\n", "show password", "undo", "undo all", None):
            self.assertIsNone(request(text, "chrome.exe"))
        for image in ("msedge.exe", "named", None):
            self.assertIsNone(request("Show home button", image))
            self.assertNotIn("show home button", vocabulary(False, ask=True, browser=image))

    def test_all_voice_commands_preview_even_with_automatic_navigation(self):
        words = vocabulary(False, ask=True, browser="chrome.exe")
        self.assertLessEqual(len(grammar_frame(words)), 72*1024 + 4)
        panel = Mock(target_image="chrome.exe", busy=False, closing=False)
        panel.ask_mode.get.return_value = True
        panel.work.pid = 15
        panel.pid_text.get.return_value = "15"
        panel.named_app.return_value = None
        panel.auto_open.get.return_value = panel.allow_start.get.return_value = panel.auto_sudoku.get.return_value = True
        panel.navigation_action.side_effect = lambda: Panel.navigation_action(panel)
        panel.automatic_action.side_effect = lambda: Panel.automatic_action(panel)
        for command in (*COMMANDS, *paired_phrases()):
            panel.text.get.return_value = words[command]
            self.assertEqual(plan(words[command], "chrome.exe"), plan(command, "chrome.exe"))
            self.assertIsNotNone(plan(command, "chrome.exe"))
            self.assertEqual(Panel.navigation_action(panel), "Change Chrome")
            self.assertFalse(Panel.automatic_action(panel))
            Panel.voice_draft(panel, SimpleNamespace(text=words[command]))
            Panel.open_destination(panel, preview=True)
            Panel.open_destination(panel, automatic=True)
        self.assertEqual(panel.preview_chrome.call_count, (len(COMMANDS) + len(tuple(paired_phrases())))*3)
        panel.open_destination.assert_not_called()
        panel.dispatch.assert_not_called()
        panel.pid_text.get.return_value = "16"
        self.assertIsNone(Panel.navigation_action(panel))

    def test_only_distinct_allowed_settings_in_the_picked_chrome_window(self):
        self.assertEqual(plan(PAIR, "chrome.exe"), (("bar", 0), ("home", 1)))
        self.assertEqual(plan("Show the bookmarks bar and the Home button", "chrome.exe"), plan(PAIR, "chrome.exe"))
        self.assertEqual(plan("Please hide home button, then turn on recent tab switching.", "chrome.exe"),
                         (("home", 0), ("recent", 1)))
        for invalid in ("show bookmarks bar and hide bookmarks bar", "Show home button then undo Chrome change",
                        "show home button or hide bookmarks bar", "hide bookmarks bar and turn off safe browsing",
                        "show home button and hide bookmarks bar in edge", "show home button in chrome and hide bookmarks bar",
                        "show home button then enter password", PAIR + " then save", PAIR + "\n", "don't " + PAIR):
            self.assertIsNone(plan(invalid, "chrome.exe"), invalid)
        for other in ("msedge.exe", None, "chrome", "named"):
            self.assertIsNone(plan(PAIR, other))

    def execute(self, work, text, replies, stop=None):
        self.pipe = BytesIO()
        child = SimpleNamespace(stdin=self.pipe)
        messages = iter(replies)

        def receive(*, cancelled, eof=False):
            value = next(messages, None)
            if callable(value):
                value = value()
            if eof and value is not None or not eof and value is None:
                raise ProbeError("native_incomplete")
            return value

        with (patch("skyfall.chrome_appearance.os", SimpleNamespace(name="nt")),
              patch("skyfall.chrome_appearance.named_window.Desktop"),
              patch("skyfall.chrome_appearance.launch.executable", return_value=nullcontext(Path("chrome.exe"))),
              patch("skyfall.chrome_appearance.DispatchGuard"),
              patch("skyfall.chrome_appearance.compiled_helper", return_value=nullcontext("helper")),
              patch("skyfall.chrome_appearance.helper_process", return_value=nullcontext((child, receive))) as helper):
            result = work.chrome_appearance(text, boundary=(1, 2), stop=stop or ApprovalStop())
            self.assertLessEqual(helper.call_count, 1)
            return result.outcome

    def test_undo_never_repeats_a_toggle_after_losing_final_confirmation(self):
        for last in ("stale", "confirm", "refresh", None):
            work = self.workspace()
            work.chrome_receipt = (Receipt("home", 0, 1, HOME),)
            replies = [f"ready home:{HOME}:1", "verified 0", last]
            self.assertEqual(self.execute(work, UNDO, replies), "partial")
            self.assertEqual(self.pipe.getvalue(), f"undo home 0 1 {HOME}\napply 0\n".encode())
            self.assertIsNone(work.chrome_receipt)
            self.assertEqual(self.execute(work, UNDO, []), "stale")
            self.assertEqual(self.pipe.getvalue(), b"")

    def test_verified_undo_is_bound_to_the_same_control_and_state(self):
        work = self.workspace()
        self.assertEqual(self.execute(work, PAIR, [BOTH, "verified 0", "verified 1", "complete"]), "changed")
        self.assertEqual(self.pipe.getvalue(), b"set bar 0 home 1\napply 0\napply 1\n")
        saved = work.chrome_receipt
        self.assertEqual(saved, (Receipt("home", 0, 1, HOME), Receipt("bar", 1, 0, KEY)))
        self.assertEqual(self.execute(work, PAIR, [f"ready bar:{KEY}:0 home:{HOME}:1", "complete"]), "present")
        self.assertEqual(self.pipe.getvalue(), b"set bar 0 home 1\n")
        self.assertIs(work.chrome_receipt, saved)
        for invalid in ("stale", f"ready home:{HOME}:1 bar:{KEY}:1", f"ready home:{HOME}:1 bar:{HOME}:0",
                        f"ready home:{HOME}:0 bar:{KEY}:0", f"ready home:{HOME}:1"):
            work.chrome_receipt = saved
            self.assertEqual(self.execute(work, UNDO, [invalid]), "stale")
            self.assertNotIn(b"apply", self.pipe.getvalue())
            self.assertIsNone(work.chrome_receipt)
        work.chrome_receipt = saved
        restore = f"ready home:{HOME}:1 bar:{KEY}:0"
        self.assertEqual(self.execute(work, UNDO, [restore, "verified 0", "verified 1", "complete"]), "undone")
        self.assertEqual(self.pipe.getvalue(), f"undo home 0 1 {HOME} bar 1 0 {KEY}\napply 0\napply 1\n".encode())
        self.assertIsNone(work.chrome_receipt)

    def test_partial_completion_only_undoes_verified_writes(self):
        work = self.workspace()
        stop = ApprovalStop()

        def interrupt():
            stop.set()
            return "verified 0"

        self.assertEqual(self.execute(work, PAIR, [BOTH, interrupt], stop), "partial")
        self.assertNotIn(b"apply 1", self.pipe.getvalue())
        self.assertEqual(work.chrome_receipt, (Receipt("bar", 1, 0, KEY),))
        self.assertEqual(self.execute(work, UNDO, [f"ready bar:{KEY}:0", "verified 0", "complete"]), "undone")
        self.assertEqual(self.execute(work, PAIR, [BOTH, "verified 0", "uncertain"]), "uncertain")
        self.assertEqual(work.chrome_receipt, (Receipt("bar", 1, 0, KEY),))

    def test_recheck_before_each_step_and_reject_extra_output(self):
        work = self.workspace()

        def revoke():
            work.handle += 1
            return "verified 0"

        self.assertEqual(self.execute(work, PAIR, [BOTH, revoke]), "partial")
        self.assertNotIn(b"apply 1", self.pipe.getvalue())
        self.assertIsNone(work.chrome_receipt)
        self.assertEqual(self.execute(work, PAIR, [BOTH, "verified 1"]), "uncertain")
        self.assertNotIn(b"apply 1", self.pipe.getvalue())
        self.assertIsNone(work.chrome_receipt)
        self.assertEqual(self.execute(work, PAIR, [BOTH, "verified 0", "verified 1", "complete", "extra"]), "partial")
        self.assertEqual(len(work.chrome_receipt), 2)

    def test_interrupted_undo_keeps_only_the_remaining_approved_restore(self):
        work = self.workspace()
        self.execute(work, PAIR, [BOTH, "verified 0", "verified 1", "complete"])
        stop = ApprovalStop()

        def interrupted():
            stop.set()
            return "verified 0"

        restore = f"ready home:{HOME}:1 bar:{KEY}:0"
        self.assertEqual(self.execute(work, UNDO, [restore, interrupted], stop), "partial")
        self.assertNotIn(b"apply 1", self.pipe.getvalue())
        self.assertEqual(work.chrome_receipt, (Receipt("bar", 1, 0, KEY),))
        self.assertEqual(self.execute(work, UNDO, [f"ready bar:{KEY}:0", "verified 0", "complete"]), "undone")
        self.assertIsNone(work.chrome_receipt)

    def test_snapshot_order_budget_and_unchanged_entries(self):
        work = self.workspace()
        for incomplete in (FIRST, f"ready home:{HOME}:0 bar:{KEY}:1", BOTH + " extra", BOTH.replace("home", "bar")):
            self.assertEqual(self.execute(work, PAIR, [incomplete]), "unavailable")
            self.assertNotIn(b"apply", self.pipe.getvalue())

        def reduced():
            work.session.config["safety"]["max_batch"] = 7
            return BOTH

        self.assertEqual(self.execute(work, PAIR, [reduced]), "unavailable")
        self.assertNotIn(b"apply", self.pipe.getvalue())
        work.session.config["safety"]["max_batch"] = 8
        ready = f"ready bar:{KEY}:0 home:{HOME}:0"
        self.assertEqual(self.execute(work, PAIR, [ready, "verified 1", "complete"]), "changed")
        self.assertNotIn(b"apply 0", self.pipe.getvalue())
        self.assertEqual(work.chrome_receipt, (Receipt("home", 0, 1, HOME),))

    def test_unknown_outputs_cannot_create_undo(self):
        for output in ([], ["verified"], ["complete"], [FIRST], [BOTH, "complete"],
                       [f"ready home:{KEY}:2"], [f"ready home:{KEY}:0", "verified 1"],
                       [f"ready home:{KEY}:0", "uncertain"]):
            work = self.workspace()
            self.assertIn(self.execute(work, "Show home button", output), ("uncertain", "unavailable"))
            self.assertIsNone(work.chrome_receipt)

    def workspace(self, budget=8):
        work = Workspace(Mock(config={"safety": {"max_batch": budget}}))
        work.check = Mock()
        work.check.image_name.return_value = "chrome.exe"
        work.check.image_path.return_value = "chrome.exe"
        work.writable, work.pid, work.handle = True, 12, 34
        return work

    def test_preflight_blocks_before_navigation(self):
        work = self.workspace(6)
        stop = ApprovalStop()

        def send(text="Show bookmarks bar"):
            return work.chrome_appearance(text, boundary=(1, 2), stop=stop)

        with (patch("skyfall.chrome_appearance.os", SimpleNamespace(name="nt")),
              patch("skyfall.chrome_appearance.DispatchGuard") as guard):
            self.assertEqual(send().outcome, "limit")
            work.session.config["safety"]["max_batch"] = 7
            self.assertEqual(send(PAIR).outcome, "limit")
            self.assertEqual(send("Undo Chrome change").outcome, "stale")
            work.chrome_receipt = (Receipt("bar", 1, 0, KEY),)
            work.session.config["safety"]["max_batch"] = 2
            self.assertEqual(send("Undo Chrome change").outcome, "limit")
            self.assertEqual(send("Show passwords").outcome, "abstain")
            work.writable = False
            with self.assertRaisesRegex(ProbeError, "tabs_window"):
                send()
            work.writable, work.handle = True, 0
            with self.assertRaisesRegex(ProbeError, "tabs_window"):
                send()
            stop.set()
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                send()
            guard.assert_not_called()

    def test_reject_wrong_image_and_no_receipt_after_reconnect(self):
        work = self.workspace()
        work.check.image_path.return_value = "elsewhere/chrome.exe"
        with self.assertRaisesRegex(ProbeError, "launch_untrusted"):
            self.execute(work, "Show home button", [])
        self.assertFalse(self.pipe.getvalue())
        work.check.image_path.return_value = "chrome.exe"
        self.assertEqual(self.execute(work, "Show bookmarks bar", [FIRST, "verified 0", "complete"]), "changed")
        self.assertEqual(self.pipe.getvalue(), b"set bar 0\napply 0\n")
        self.assertEqual(work.chrome_receipt[0].identity, KEY)
        work.connect(None)
        self.assertIsNone(work.chrome_receipt)

    def test_audit_omits_controls_and_snapshots(self):
        self.assertEqual(public_row(dict(event="chrome_appearance", status="undone", key=KEY,
                                         control="bar", value="Always show")),
                         dict(event="chrome_appearance", status="verified"))

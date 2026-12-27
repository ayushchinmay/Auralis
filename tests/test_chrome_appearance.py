from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall.ask import Workspace
from skyfall.audit import public_row
from skyfall.chrome_appearance import COMMANDS, Receipt, request, result
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError
from skyfall.panel import Panel
from skyfall.voice import grammar_frame, vocabulary


KEY = "b" * 64
SNAPSHOT = f"ready {KEY} 1\r\nverified\r\n".encode()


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
        for command, task in COMMANDS.items():
            panel.text.get.return_value = words[command]
            self.assertEqual(request(words[command], "chrome.exe"), task)
            self.assertEqual(Panel.navigation_action(panel), "Change Chrome")
            self.assertFalse(Panel.automatic_action(panel))
            Panel.voice_draft(panel, SimpleNamespace(text=words[command]))
            Panel.open_destination(panel, preview=True)
        self.assertEqual(panel.preview_chrome.call_count, len(COMMANDS)*2)
        panel.open_destination.assert_not_called()
        panel.dispatch.assert_not_called()
        panel.pid_text.get.return_value = "16"
        self.assertIsNone(Panel.navigation_action(panel))

    def test_verified_undo_is_bound_to_the_same_control_and_state(self):
        state, receipt = result(("bar", 0), None, 0, SNAPSHOT)
        self.assertEqual((state, receipt), ("changed", Receipt("bar", 1, 0, KEY)))
        self.assertEqual(result(("bar", 0), receipt, 0, b"present\n"), ("present", receipt))
        undo = ("undo", None)
        self.assertEqual(result(undo, receipt, 0, SNAPSHOT.replace(b" 1", b" 0")), ("undone", None))
        self.assertEqual(result(undo, receipt, 1, b"stale\n"), ("stale", None))
        for output in (SNAPSHOT, SNAPSHOT.replace(b" 1", b" 2"), SNAPSHOT.replace(b"b", b"a").replace(b" 1", b" 0"),
                       b"verified\n", b"present\n"):
            self.assertEqual(result(undo, receipt, 0, output), ("uncertain", None))

    def test_unknown_outputs_cannot_create_undo(self):
        for code, output in ((1, SNAPSHOT), (0, SNAPSHOT + b"extra"), (0, SNAPSHOT.replace(b" 1", b" 2")),
                             (0, SNAPSHOT.replace(b" 1", b" 0")), (1, b"ready\nuncertain\n")):
            self.assertEqual(result(("home", 0), None, code, output), ("uncertain", None))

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
            self.assertEqual(send("Undo Chrome change").outcome, "stale")
            work.chrome_receipt = Receipt("bar", 1, 0, KEY)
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
        with (patch("skyfall.chrome_appearance.os", SimpleNamespace(name="nt", CREATE_NO_WINDOW=0)),
              patch("skyfall.chrome_appearance.named_window.Desktop"),
              patch("skyfall.chrome_appearance.launch.executable", return_value=nullcontext(Path("chrome.exe"))),
              patch("skyfall.chrome_appearance.DispatchGuard"),
              patch("skyfall.chrome_appearance.compiled_helper", return_value=nullcontext("helper")),
              patch("skyfall.chrome_appearance.subprocess.run") as send):
            work.check.image_path.return_value = "elsewhere/chrome.exe"
            with self.assertRaisesRegex(ProbeError, "launch_untrusted"):
                work.chrome_appearance("Show home button", boundary=(1, 2), stop=ApprovalStop())
            send.assert_not_called()
            work.check.image_path.return_value = "chrome.exe"
            send.return_value = SimpleNamespace(returncode=0, stdout=SNAPSHOT)
            state = work.chrome_appearance("Show bookmarks bar", boundary=(1, 2), stop=ApprovalStop())
            self.assertEqual(state.outcome, "changed")
            self.assertEqual(send.call_args.kwargs["input"], b"set bar 0\n")
            self.assertEqual(send.call_count, 1)
            self.assertEqual(work.chrome_receipt.identity, KEY)
            work.connect(None)
            self.assertIsNone(work.chrome_receipt)

    def test_audit_omits_controls_and_snapshots(self):
        self.assertEqual(public_row(dict(event="chrome_appearance", status="undone", key=KEY,
                                         control="bar", value="Always show")),
                         dict(event="chrome_appearance", status="verified"))

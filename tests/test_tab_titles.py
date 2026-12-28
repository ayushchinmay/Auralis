"""Only explicit browser title requests may authorize the native selection exchange."""
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import tab_titles, voice
from skyfall.ask import Workspace
from skyfall.audit import public_row
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError
from skyfall.panel import Panel


class TitleRequest(TestCase):
    def test_order_is_explicit_and_confined_to_one_strip(self):
        for position in ("first", "second", "third", "fourth", "fifth", "last", "next", "previous"):
            command = f"Switch to the {position} Project Atlas tab"
            expected = ("chrome", tab_titles.OrderedTitle(position, "project atlas"))
            self.assertEqual(tab_titles.request(command, "chrome.exe"), expected)
            self.assertEqual(tab_titles.request(command+" in Chrome"), expected)
            self.assertIsNone(tab_titles.request(command+" across Chrome windows"))
            self.assertIsNone(tab_titles.request(command+" in Edge", "chrome.exe"))
        self.assertEqual(tab_titles.request("Find the tab titled First Project in Chrome"),
                         ("chrome", "first project"))
        for words in ("second password", "second next project", "next github or gmail", "third login",
                      "sixth project", "previous active", "second 123456 project", "next project then close"):
            self.assertIsNone(tab_titles.request(f"Switch to the {words} tab in Edge"))
        words = voice.vocabulary(False, ask=True, browser="named")
        self.assertEqual(tab_titles.request(words["switch to the next git hub tab in edge"]),
                         ("msedge", tab_titles.OrderedTitle("next", "github")))

    def test_explicit_cross_window_scope(self):
        for name, app in (("Chrome", "chrome"), ("Microsoft Edge", "msedge")):
            phrase = f"Switch to the GitHub tab across {name} windows."
            self.assertEqual(tab_titles.request(phrase), (app, "github"))
            self.assertIsNone(tab_titles.request(phrase, app + ".exe"))
            self.assertIsNone(tab_titles.request(f"Undo tab switch across {name} windows"))
        spoken = "switch to git hub tab across chrome windows"
        self.assertEqual(voice.vocabulary(False, ask=True, browser="named")[spoken],
                         "Switch to GitHub tab across Chrome windows")
        self.assertNotIn(spoken, voice.vocabulary(False, ask=True, browser="chrome.exe"))

    def test_all_windows_must_be_readable_and_one_match_unique(self):
        group = ((11, 90, 111), (22, 91, 222))
        for replies, status in ((("missing", "found"), "found"), (("found", "found"), "ambiguous"),
                                (("found", "unavailable"), "unavailable"), (("found", "ambiguous"), "ambiguous"),
                                (("missing", "missing"), "missing")):
            self.assertEqual(tab_titles.unique_window(group, Mock(side_effect=replies)),
                             (status, (22, 91) if status == "found" else None))
        desktop, stop = Mock(), Mock()
        stop.is_set.return_value = False
        with patch("skyfall.named_window._matching", return_value=group * 3):
            with self.assertRaisesRegex(ProbeError, "named_ambiguous"):
                tab_titles.named_window.browser_group(desktop, "chrome", "chrome.exe", stop)
        desktop.ready.return_value = False
        with patch("skyfall.named_window._matching", return_value=group):
            with self.assertRaisesRegex(ProbeError, "named_ambiguous"):
                tab_titles.named_window.browser_group(desktop, "chrome", "chrome.exe", stop)

    def test_scope_and_grammar(self):
        for words, image, expected in (
            ("Switch to my GitHub tab in Chrome", None, ("chrome", "github")),
            ("Find the tab titled Project Atlas in Microsoft Edge", None, ("msedge", "project atlas")),
            ("Go to the Studio 2026 tab", "chrome.exe", ("chrome", "studio 2026")),
            ("Please switch to the résumé tab in Google Chrome.", "Chrome.exe", ("chrome", "résumé")),
            ("Find the tab called Workshop-Notes", "msedge.exe", ("msedge", "workshop-notes")),
            ("Undo tab switch in Edge", None, ("msedge", None)),
        ):
            self.assertEqual(tab_titles.request(words, image), expected)
        for words in ("Open another tab", "Next tab", "Go to the third tab", "Switch to my current tab",
                      "Show tab 3", "Open new tab", "Find the password tab", "Open bank login tab",
                      "Find the tab titled x", "Find the tab titled GitHub\n", "switch to the tab named file://foo",
                      "Switch to my Gmail tab in Chrome", "Open my GitHub tab then click send",
                      "Find the tab called notes then open downloads", "Open Chrome tab", "Find my first tab",
                      "Find the tab containing projects or docs", "Switch to tab called 123456 projects",
                      "Switch to tab called a.b", "Switch to tab called "+"z"*73, None):
            self.assertIsNone(tab_titles.request(words, "msedge.exe"), words)
        for image in (None, "Code.exe", "firefox.exe", "named"):
            self.assertIsNone(tab_titles.request("Find the tab called Studio", image))
        self.assertIsNone(tab_titles.request("Switch to YouTube tab in Edge", "Code.exe"))

    def test_closed_voice_grammar_never_uses_browsing_data(self):
        for browser in ("chrome.exe", "msedge.exe", "named"):
            words = voice.vocabulary(False, ask=True, browser=browser)
            wire = voice.grammar_frame(words)
            self.assertLessEqual(len(wire), 72*1024+4)
            decoded = ["where is the " + item[1:] if item.startswith("~") else
                       "where are the " + item[1:] if item.startswith("^") else
                       "where is " + item[1:] if item.startswith("?") else
                       "open " + item[1:] if item.startswith("!") else
                       "where are " + item[1:] if item.startswith("@") else
                       "switch to " + item[1:] if item.startswith("+") else
                       item
                       for item in wire[4:].decode("ascii").split("|")]
            self.assertEqual(decoded, list(words))
            if browser != "named":
                self.assertTrue(voice.menu_vocabulary().keys() <= words.keys())
            commands = voice.title_commands(browser)
            self.assertEqual(len(commands), 80 if browser == "named" else 40)
            for phrase, command in commands.items():
                self.assertEqual(words[phrase], command)
                self.assertTrue(tab_titles.request(command, None if browser == "named" else browser))
        self.assertFalse(set(voice.title_commands("named")) & set(voice.vocabulary(False, ask=True, browser="code.exe")))

    def test_automatic_option_never_grants_undo(self):
        panel = Mock()
        panel.work.pid = None
        panel.target_image = None
        panel.ask_mode.get.return_value = True
        panel.pid_text.get.return_value = ""
        panel.auto_open.get.return_value = False
        panel.navigation_action.side_effect = lambda: Panel.navigation_action(panel)
        with patch("skyfall.panel.os", SimpleNamespace(name="nt")):
            panel.text.get.return_value = "Switch to my YouTube tab in Chrome"
            self.assertEqual(panel.navigation_action(), "Switch tab")
            self.assertFalse(Panel.automatic_action(panel))
            panel.auto_open.get.return_value = True
            self.assertTrue(Panel.automatic_action(panel))
            panel.text.get.return_value = "Undo tab switch in Chrome"
            self.assertEqual(panel.navigation_action(), "Restore tab")
            self.assertFalse(Panel.automatic_action(panel))


class NativeExchange(TestCase):
    def setUp(self):
        self.stop = ApprovalStop()
        self.window = ("chrome", 10, 18)
        self.prior = tab_titles.Receipt(*self.window, 2, 3, "f"*64)

    def run_exchange(self, replies, undo=False, cancel=False):
        self.child = SimpleNamespace(stdin=BytesIO())
        self.approve = Mock(side_effect=ProbeError("tabs_cancelled") if cancel else None)
        messages = Mock(side_effect=replies)
        return tab_titles.exchange((self.child, messages), b"query", self.approve, self.stop, self.window, self.prior, undo)

    def test_no_transfer_or_selection_on_refusal(self):
        for state in ("missing", "ambiguous", "stale", "unavailable"):
            self.assertEqual(self.run_exchange([state]), (state, self.prior))
            self.assertEqual(self.child.stdin.getvalue(), b"query\n")
            self.approve.assert_not_called()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.run_exchange(["ready"], cancel=True)
        self.assertEqual(self.child.stdin.getvalue(), b"query\n")
        with self.assertRaisesRegex(ProbeError, "native_incomplete"):
            self.run_exchange(["opened 1 2 "+"b"*64])

    def test_undo_only_after_verified_transition(self):
        expected = tab_titles.Receipt(*self.window, 0, 2, "a"*64)
        self.assertEqual(self.run_exchange(["ready", "opened 0 2 "+"a"*64]), ("opened", expected))
        self.approve.assert_called_once_with()
        self.assertEqual(self.child.stdin.getvalue(), b"query\nselect\n")
        self.assertEqual(self.run_exchange(["ready", "present"]), ("present", self.prior))
        self.assertEqual(self.run_exchange(["ready", "undone"], True), ("undone", None))
        self.assertEqual(self.run_exchange(["stale"], True), ("stale", None))
        for reply in ("opened 0 1 bad", "opened 0 0 "+"a"*64, "opened 0 123 "+"a"*64, "undone"):
            self.assertEqual(self.run_exchange(["ready", reply]), ("uncertain", None))
        self.assertNotIn("a"*64, repr(expected))

    def test_picked_grant_image_identity_and_receipt(self):
        work = Workspace(Mock(config={"safety": {"max_batch": 8}}))
        work.pid, work.handle, work.check = 10, 18, Mock()
        work.check.image_name.return_value = "chrome.exe"
        work.check.image_path.return_value = "wrong/chrome.exe"
        text = "Switch to project atlas tab"
        def act():
            return work.switch_tab(text, boundary=(1, 2), stop=self.stop)
        with (patch("skyfall.tab_titles.os", SimpleNamespace(name="nt")),
              patch("skyfall.named_window.Desktop"),
              patch("skyfall.launch.executable", return_value=nullcontext(Path("Browser/chrome.exe"))),
              patch("skyfall.tab_titles.helper_process") as helper):
            with self.assertRaisesRegex(ProbeError, "tabs_window"):
                act()
            work.writable = True
            with self.assertRaisesRegex(ProbeError, "launch_untrusted"):
                act()
            work.check.image_path.return_value = "Browser/chrome.exe"
            work.title_receipt = self.prior
            text = "Undo tab switch"
            work.handle = 33
            self.assertEqual(act().outcome, "stale")
            helper.assert_not_called()
            work.close()
            self.assertIsNone(work.title_receipt)

    def test_late_duplicate_prevents_focus_and_selection(self):
        work = Workspace(Mock(config={"safety": {"max_batch": 8}}))
        guard, lease = Mock(), Mock()
        guard.signal.key = "4"*32
        lease.image_path.return_value = "Browser/chrome.exe"
        group = ((11, 90, 111), (22, 91, 222))
        child = SimpleNamespace(stdin=BytesIO())
        with (patch("skyfall.tab_titles.os", SimpleNamespace(name="nt")),
              patch("skyfall.named_window.Desktop"),
              patch("skyfall.named_window.browser_group", return_value=group),
              patch("skyfall.named_window.bind", side_effect=lambda *args: nullcontext(lease)),
              patch("skyfall.named_window.focus_window") as focus,
              patch("skyfall.launch.executable", return_value=nullcontext(Path(lease.image_path()))),
              patch("skyfall.tab_titles.DispatchGuard", return_value=nullcontext(guard)),
              patch("skyfall.tab_titles.compiled_helper", return_value=nullcontext("BrowserNav.exe")),
              patch("skyfall.tab_titles.probe", side_effect=["missing", "found", "found"]),
              patch("skyfall.tab_titles.helper_process", return_value=nullcontext((child, Mock(return_value="ready"))))):
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                work.switch_tab("Switch to Project Atlas tab across Chrome windows", boundary=(1, 2), stop=self.stop)
        focus.assert_not_called()
        self.assertNotIn(b"select", child.stdin.getvalue())

    def test_query_never_in_arguments_log_or_model(self):
        run = Mock()
        work = Workspace(Mock(config={"safety": {"max_batch": 8}}, run=run))
        child = SimpleNamespace(stdin=BytesIO())
        verify, focus, guard = Mock(), Mock(), Mock()
        guard.signal.key = "4"*32
        with (patch("skyfall.tab_titles.os", SimpleNamespace(name="nt")),
              patch("skyfall.named_window.Desktop"),
              patch("skyfall.named_window.select", return_value=nullcontext((10, 18, verify, focus))),
              patch("skyfall.launch.executable", return_value=nullcontext(Path("Browser/chrome.exe"))),
              patch("skyfall.tab_titles.DispatchGuard", return_value=nullcontext(guard)),
              patch("skyfall.tab_titles.compiled_helper", return_value=nullcontext("BrowserNav.exe")),
              patch("skyfall.tab_titles.helper_process",
                    return_value=nullcontext((child, Mock(side_effect=["ready", "opened 1 2 "+"b"*64])))) as helper):
            reply = work.switch_tab("Switch to Project Atlas tab in Chrome", boundary=(1, 2), stop=self.stop)
        self.assertEqual(reply.outcome, "opened")
        self.assertEqual(helper.call_args.args, ("BrowserNav.exe", "10", "18", "chrome", "tabtitle", "4"*32))
        focus.assert_called_once_with(guard)
        work.session.model_call.assert_not_called()
        event = run.emit.call_args.args[0]
        self.assertEqual(event, dict(event="browser_navigation", action="tabtitle", status="opened"))
        self.assertEqual(public_row(event), dict(event="browser_navigation", status="verified"))

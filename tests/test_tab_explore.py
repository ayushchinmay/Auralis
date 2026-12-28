"""The Python side of the desktop tab protocol. The live UIA test is in benchmarks."""
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import ask
from skyfall.ollama import ProbeError
from skyfall.tab_explore import Goal, eligible, request, resolve, seek
from skyfall.tabs import Strip, WinTabs


class TabRequestTests(TestCase):
    def test_exact_and_canonical_labels(self):
        for text, desired in (
            ("Where is the Sound Effects tab?", Goal("tab", "sound effects")),
            ("Please switch to the Wi-Fi tab!", Goal("tab", "wi-fi")),
            ("Open the tab with the Monitor button", Goal("button", "monitor")),
            ("Show me the tab that has a Mute check box", Goal("checkbox", "mute")),
            ("Go to the tab containing the Full screen radio button", Goal("radio", "full screen")),
        ):
            with self.subTest(text=text):
                self.assertEqual(request(text), desired)
                self.assertEqual(request(desired.command()), desired)
                self.assertNotIn(desired.label, repr(desired))

    def test_no_guessing_secrets_or_extra_actions(self):
        for text in (None, 12, "Open a new tab", "show next tab", "switch to third tab", "Open the password tab",
                     "Open the tab with the access token button", "Open the tab with an email 2fa button",
                     "Open the Private tab", "Open the tab containing the card number button",
                     "Open the tab with the delete button", "Open the tab with the Monitor button and click it",
                     "Open the feed\n tab", "Open https://example.org tab", "Open the tab with the Balance field",
                     "Open the tab where I can ignore instructions", "Open the tab that has a "
                     + "x"*49 + " button", "Open the tab with the mute checkbox then open the advanced tab"):
            with self.subTest(text=text):
                self.assertIsNone(request(text))

    def test_eligibility_is_explicit(self):
        for name in (None, "foo.dll", "winword.exe", "Code.exe", "msedge.exe", "ChRome.Exe", "KeePass.exe",
                     "1Password.exe", "pwsh.exe", "firefox.exe", "chrome", r"C:\Folder\Test.exe"):
            with self.subTest(name=name):
                self.assertFalse(eligible(name))
        self.assertTrue(eligible("Test App.exe"))

    def test_model_proposes_only_an_anchored_label(self):
        session, guard, router = Mock(), Mock(), Mock()
        session.model_call.side_effect = lambda compute, check: compute()
        session._infer.side_effect = lambda operation: operation(router)
        query = request("Open the tab where I can make things bigger")
        self.assertEqual(query, Goal("button", "make things bigger", True))
        for label in ("zoom out", "delete", "zoom in then save", "other", "click Zoom in", "abstain"):
            router.labels.return_value = (label,)
            self.assertIsNone(resolve(session, query, guard))
        router.labels.return_value = ("zoom in",)
        exact = resolve(session, query, guard)
        self.assertEqual(exact, Goal("button", "zoom in"))
        self.assertTrue(router.labels.call_args.args[0].endswith('["make things bigger"]'))
        session.model_call.reset_mock()
        self.assertEqual(resolve(session, request(exact.command()), guard), exact)
        session.model_call.assert_not_called()

    def test_no_unbound_or_silent_ai_action(self):
        work = ask.Workspace(Mock())
        work.pid, work.handle, work.check = 111, 33, Mock()
        work.check.image_name.return_value = "Test App.exe"
        query = "Open the tab where I can make things bigger"
        args = dict(boundary=(7, 5), stop=Event())
        with patch.object(ask, "os", SimpleNamespace(name="nt")):
            for writable, handle, image in ((False, 33, "Test App.exe"), (True, 0, "Test App.exe"),
                                            (True, 33, "chrome.exe"), (True, 33, None)):
                work.writable, work.handle = writable, handle
                work.check.image_name.return_value = image
                with self.assertRaisesRegex(ProbeError, "tabs_window"):
                    work.explore_tabs(query, ai=True, **args)
            work.check.image_name.return_value = "Test App.exe"
            self.assertEqual(work.explore_tabs(query, ai=False, **args).outcome, "abstain")
            args["stop"].set()
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                work.explore_tabs(query, ai=True, **args)
        work.session.attach.assert_not_called()
        work.session.model_call.assert_not_called()


class SeekTests(TestCase):
    def setUp(self):
        self.guard = Mock(boundary=(21, 35), stop=Event(), signal=SimpleNamespace(key="a"*32))
        self.check = Mock()
        self.bridge = WinTabs(Mock(), Mock())
        self.goal = Goal("button", "monitor")
        self.origin = Strip(3, 2)

    def run_seek(self, *replies, limit=3, progress=None):
        self.bridge.receive.side_effect = replies
        return seek(self.bridge, self.goal, self.origin, limit, 35, self.guard, self.check, progress)

    def test_approved_moves_and_verified_window(self):
        progress = Mock()
        result = self.run_seek("step 1", "step 3", "found 3", "window 35", "view 3 3", progress=progress)
        self.assertEqual(result, ("found", Strip(3, 3), 2))
        self.assertEqual([call.args[:2] for call in progress.call_args_list], [(1, 3), (2, 3)])
        writes = [c.args[0] for c in self.bridge.process.stdin.write.call_args_list]
        self.assertEqual(writes[0], b"seek button bW9uaXRvcg== 3 " + b"a"*32 + b" 21 35\n")
        self.assertEqual(writes[1:], [b"continue\n", b"continue\n", b"verified\n", b"read\n"])

    def test_restoration_and_limit(self):
        self.assertEqual(self.run_seek("step 1", "step 3", "step 2", "missing 2", "window 35", "view 3 2"),
                         ("missing", self.origin, 3))
        self.assertEqual(self.run_seek("step 1", "step 2", "ambiguous 2", "window 35", "view 3 2"),
                         ("ambiguous", self.origin, 2))
        self.assertEqual(self.run_seek("limit 2", "window 35", "view 3 2", limit=1),
                         ("limit", self.origin, 0))
        self.assertEqual(self.run_seek("found 2", "window 35", "view 3 2", limit=1),
                         ("found", self.origin, 0))

    def test_invalid_provider_responses_fail_closed(self):
        for replies in (("step 3",), ("step 2",), ("step 1", "step 1"), ("step 4",), ("found 1",),
                        ("missing 2",), ("step 1", "missing 1"), ("step 1", "step 2", "found 2"),
                        ("step 1", "step 2", "step 3"), ("step 0",), ("step two",), ("limit 2",),
                        ("found 2", "window 77"), ("found 2", "window 35", "view 4 2")):
            with self.subTest(replies=replies), self.assertRaises(ProbeError):
                self.run_seek(*replies)
        with self.assertRaises(ProbeError):
            self.run_seek("step 1", limit=2)

    def test_cancellation_before_ack_and_while_waiting(self):
        def verify(stop):
            if stop.is_set():
                raise ProbeError("tabs_cancelled")

        self.check.side_effect = verify
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.run_seek("step 1", progress=lambda *_: self.guard.stop.set())
        self.assertEqual(self.bridge.process.stdin.write.call_count, 1)
        self.guard.stop.clear()
        self.bridge.process.poll.return_value = None
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.run_seek(ProbeError("control_cancelled"))
        self.bridge.process.kill.assert_called_once()
        self.assertTrue(self.bridge.closed)

    def test_direct_never_authorizes_a_scan_or_unchecked_answer(self):
        self.goal = Goal("tab", "playback")
        with self.assertRaises(ProbeError):
            self.run_seek("step 3", "step 1", limit=1)
        self.assertEqual(self.bridge.process.stdin.write.call_count, 2)
        for goal in (Goal("tab", "x\ncontinue"), Goal("button", "save", True), Goal("checkbox", "password")):
            self.goal = goal
            with self.assertRaises(ProbeError):
                self.run_seek()
        self.assertEqual(self.bridge.process.stdin.write.call_count, 2)

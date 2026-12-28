"""A website request must be distinct from a title switch and from tool navigation."""
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from skyfall import websites, voice
from skyfall.ask import Workspace
from skyfall.audit import public_row
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError
from skyfall.panel import Panel
from skyfall.websites import request, Visit


class SiteCommands(TestCase):
    def test_catalog_and_spoken_requests_have_explicit_scope(self):
        self.assertEqual(len(websites.SITES), 48)
        for browser in ("named", "chrome.exe", "msedge.exe"):
            words = voice.vocabulary(False, ask=True, browser=browser)
            commands = voice.site_commands(browser)
            self.assertEqual(len(commands), 96 if browser == "named" else 48)
            for key, command in commands.items():
                self.assertEqual(words[key], command)
                task = request(command, None if browser == "named" else browser)
                self.assertEqual(task.app, "msedge" if browser == "msedge.exe" or key.endswith(" in edge") else "chrome")
                self.assertEqual(task.url, "https://" + websites.SITES[task.site] + "/")
                parsed = urlsplit(task.url)
                self.assertRegex(parsed.netloc, r"^[a-z0-9.-]+\.[a-z]+$")
                self.assertFalse(parsed.query or parsed.fragment or task.query)
        self.assertEqual(request("Please go to Git Hub in Google Chrome."), Visit("chrome", "GitHub"))
        self.assertEqual(request("Visit Google Docs in a new tab", "msedge.exe").url, "https://docs.google.com/document/")
        self.assertIsNone(request("Open GitHub"))
        self.assertIsNone(request("Open GitHub in Edge", "chrome.exe"))
        self.assertIsNone(request("Open GitHub in Chrome", "Code.exe"))

    def test_exact_reviewed_query(self):
        for provider, suffix in (("the web", "www.google.com/search?q="), ("Google", "www.google.com/search?q="),
                                 ("Bing", "www.bing.com/search?q="), ("GitHub", "github.com/search?q="),
                                 ("YouTube", "www.youtube.com/results?search_query="),
                                 ("Wikipedia", "www.wikipedia.org/w/index.php?search=")):
            task = request(f"Search {provider} for KiCad C++ C# in Microsoft Edge")
            self.assertEqual(task.app, "msedge")
            self.assertEqual(task.url, "https://" + suffix + "KiCad+C%2B%2B+C%23")
            self.assertNotIn("KiCad", repr(task))
        self.assertEqual(request("search for drum loops", "Chrome.exe"), Visit("chrome", "Google", "drum loops"))

    def test_no_external_origin_secret_or_tool_as_website(self):
        for words in ("Open my GitHub tab", "Switch to Reddit tab", "Open Chrome Task Manager", "Open settings",
                      "Where is the task manager in Chrome?", "Open GitHub or Reddit", "Open Google then run a terminal",
                      "Open github.com", "Open https://github.com", "Go to file:///test", "Go to mailto:test",
                      "Visit GitHub\n", "Open Gmail --new-window", "Open Google.docs", "Open extension", None):
            self.assertIsNone(request(words, "chrome.exe"), words)
        for topic in ("password", "API key", "token 321", "PIN 123", "user@example.com", "my address",
                      "bearer secret", "private", "123-456-789", "test%26q=x", "music then send", "a"*101,
                      "this in Firefox", "this in Brave", "test in Edge in Chrome", "--flags", "music\n", "https://x"):
            self.assertIsNone(request("Search Google for " + topic, "chrome.exe"), topic)
        for args in (("firefox", "Google"), ("chrome", "evil.test"), ("chrome", "Reddit", "KiCad"),
                     ("chrome", "Google", "api key"), ("msedge", "YouTube", "ok&url=bad")):
            with self.assertRaises(ValueError):
                Visit(*args)

    def test_independent_automatic_consent(self):
        panel = Mock()
        panel.auto_open.get.return_value = panel.allow_start.get.return_value = True
        panel.navigation_action.return_value = "Open site"
        panel.auto_sites.get.return_value = False
        self.assertFalse(Panel.automatic_action(panel))
        panel.auto_sites.get.return_value = True
        panel.auto_open.get.return_value = False
        self.assertTrue(Panel.automatic_action(panel))
        panel.auto_open.get.return_value = True
        panel.navigation_action.return_value = "Search web"
        self.assertFalse(Panel.automatic_action(panel))

    def test_only_one_encoded_argument_no_shell(self):
        browser = Path("Browser Files/chrome.exe")
        with patch.object(websites, "subprocess") as api, patch.object(websites.launch, "application_environment", return_value={}):
            websites._submit(browser, Visit("chrome", "Google", "C++ tips"))
            api.Popen.assert_called_once()
            args, kwargs = api.Popen.call_args
            self.assertEqual(args, ([str(browser), "https://www.google.com/search?q=C%2B%2B+tips"],))
            self.assertFalse(kwargs["shell"])
            self.assertEqual(kwargs["executable"], str(browser))
            self.assertEqual(kwargs["cwd"], str(browser.parent))


class WebHandoff(TestCase):
    def setUp(self):
        self.stop = ApprovalStop()
        self.work = Workspace(Mock(config={"safety": {"max_batch": 4}}))
        self.window = (10, 18, Mock(), Mock())
        self.guard = Mock()
        self.guard.signal.key = "c"*32
        self.child = SimpleNamespace(stdin=BytesIO())
        self.receive = Mock(side_effect=["ready", "stable", "opened"])
        self.enterContext(patch.object(websites, "os", SimpleNamespace(name="nt")))
        self.enterContext(patch.object(websites.named_window, "Desktop"))
        self.select = self.enterContext(patch.object(websites.named_window, "select", return_value=nullcontext(self.window)))
        self.start = self.enterContext(patch.object(websites.launch, "start"))
        self.enterContext(patch.object(websites.target, "caller", return_value=nullcontext(Mock())))
        self.path = Path("Browser/chrome.exe")
        self.image = self.enterContext(patch.object(websites.launch, "executable", return_value=nullcontext(self.path)))
        self.enterContext(patch.object(websites, "DispatchGuard", return_value=nullcontext(self.guard)))
        self.enterContext(patch.object(websites, "compiled_helper", return_value=nullcontext("BrowserNav.exe")))
        self.helper = self.enterContext(patch.object(websites, "helper_process",
                                                    return_value=nullcontext((self.child, self.receive))))
        self.enterContext(patch.object(websites, "bundled_helpers", return_value=False))
        self.submit = self.enterContext(patch.object(websites, "_submit"))

    def act(self, text="Open GitHub in Chrome", **options):
        return self.work.visit(text, boundary=(1, 2), stop=self.stop, **options).outcome

    def test_preview_is_required_and_stop_is_final(self):
        for approval in (False, None, 1, "yes"):
            with self.assertRaisesRegex(ProbeError, "tabs_window"):
                self.act("Search Bing for audio in Chrome", approved_search=approval, allow_start=True)
        self.stop.set()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.act()
        self.image.assert_not_called()
        self.submit.assert_not_called()

    def test_cold_start_and_limits(self):
        self.select.side_effect = [ProbeError("named_ambiguous"), ProbeError("named_missing"),
                                   ProbeError("named_missing"), ProbeError("named_missing"), nullcontext(self.window)]
        self.assertEqual(self.act(allow_start=True), "multiple")
        self.assertEqual(self.act(), "closed")
        self.work.session.config["safety"]["max_batch"] = 1
        self.assertEqual(self.act(allow_start=True), "limit")
        self.start.assert_not_called()
        self.work.session.config["safety"]["max_batch"] = 2
        self.start.return_value = (11, 19, None)
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            self.act(allow_start=True)
        self.start.assert_called_once()
        self.submit.assert_not_called()

    def test_picked_window_cannot_be_substituted(self):
        self.work.pid, self.work.handle, self.work.check = 10, 19, Mock()
        self.work.check.image_name.return_value = "chrome.exe"
        self.work.writable = True
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            self.act()
        self.select.side_effect = ProbeError("named_missing")
        self.assertEqual(self.act(allow_start=True), "closed")
        self.start.assert_not_called()
        self.submit.assert_not_called()

    def test_refuse_changed_window_and_never_retry_handoff(self):
        self.receive.side_effect = ["unavailable", "ready", "changed", "ready", "stable", ProbeError("native_timeout")]
        self.assertEqual(self.act(), "unavailable")
        self.assertEqual(self.act(), "unavailable")
        self.submit.assert_not_called()
        self.assertEqual(self.act(), "unverified")
        self.submit.assert_called_once_with(self.path, Visit("chrome", "GitHub"))

    def test_send_exactly_once_redact_and_never_consult_a_model(self):
        self.assertEqual(self.act("Search YouTube for KiCad tutorials in Chrome", approved_search=True), "opened")
        self.submit.assert_called_once_with(self.path, Visit("chrome", "YouTube", "KiCad tutorials"))
        self.assertEqual(self.child.stdin.getvalue(), b"https://www.youtube.com/results?search_query=KiCad+tutorials\ncheck\nobserve\n")
        self.assertEqual(self.helper.call_args.args, ("BrowserNav.exe", "10", "18", "chrome", "website", "c"*32))
        self.work.session.model_call.assert_not_called()
        self.window[3].assert_called_once_with(self.guard)
        event = self.work.session.run.emit.call_args.args[0]
        self.assertEqual(event, dict(event="browser_navigation", action="website", status="opened"))
        self.assertEqual(public_row(event), dict(event="browser_navigation", status="verified"))

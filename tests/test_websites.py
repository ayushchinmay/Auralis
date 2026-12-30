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
from skyfall.websites import request, Visit, Result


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

    def test_search_then_open_requires_complete_explicit_rank_and_type(self):
        for rank, ordinal in enumerate(("first", "second", "third"), 1):
            self.assertEqual(request(f"Search YouTube for KiCad and open the {ordinal} video in Edge"),
                             Visit("msedge", "YouTube", "KiCad", rank))
            self.assertEqual(request(f"Open {ordinal} Stack Overflow question for C++ in Chrome."),
                             Visit("chrome", "Stack Overflow", "C++", rank))
            self.assertEqual(request(f"Search stack overflow for C++ then open the {ordinal} result", "chrome.exe"),
                             Visit("chrome", "Stack Overflow", "C++", rank))
        for text in ("Search YouTube for KiCad and open the fourth video", "Open the first video",
                     "Search YouTube for KiCad and open the second question", "Open the first YouTube question for music",
                     "Open the first YouTube video for password", "Search Google for music and open the first result",
                     "Search YouTube for KiCad and open the first video then open Google",
                     "Search GitHub for tools and open the first result", "Search the web for tools then open first result",
                     "Open first Stack Overflow question for token"):
            self.assertIsNone(request(text, "chrome.exe"), text)

    def test_result_id_cannot_change_origin_path_or_query(self):
        video = Visit("chrome", "YouTube", "KiCad", 1)
        questions = Visit("msedge", "Stack Overflow", "C++", 2)
        self.assertEqual(questions.url, "https://stackoverflow.com/search?q=C%2B%2B")
        self.assertEqual(Result(video, "AbC01z-f7_G").url, "https://www.youtube.com/watch?v=AbC01z-f7_G")
        self.assertEqual(Result(questions, "12345").url, "https://stackoverflow.com/questions/12345/")
        for site, query, rank in (("YouTube", "", 1), ("Google", "tools", 1), ("YouTube", "tools", True),
                                  ("YouTube", "tools", 4), ("YouTube", "tools", -1)):
            with self.assertRaises(ValueError):
                Visit("msedge", site, query, rank)
        for search, key in ((video, "https://foo"), (video, "foo&v=12345"), (video, "AbC01z-f7_G\n"),
                            (video, "123456789012"), (questions, "12/34"), (questions, "08"), (questions, "²"),
                            (questions, "12345678901"), (Visit("chrome", "YouTube", "KiCad"), "AbC01z-f7_G")):
            with self.assertRaises(ValueError):
                Result(search, key)

    def test_title_filter_is_local_and_cannot_become_part_of_the_query(self):
        task = Visit("msedge", "YouTube", "KiCad", title="board routing")
        for term in ("containing", "about", "titled"):
            text = f"Search YouTube for KiCad and open the video {term} board routing in Edge"
            self.assertEqual(request(text), task)
        self.assertEqual(task.url, "https://www.youtube.com/results?search_query=KiCad")
        self.assertEqual(task.instruction(), "video ~Ym9hcmQgcm91dGluZw== " + task.url)
        self.assertEqual(Result(task, "labVideo002").url, "https://www.youtube.com/watch?v=labVideo002")
        for title in ("", "a", "bank", "API key", "x"*65, "12/3", "board then open Gmail", "board in Firefox"):
            self.assertIsNone(request(f"Search YouTube for KiCad then open the video about {title}", "chrome.exe"))
        with self.assertRaises(ValueError):
            Visit("chrome", "YouTube", "KiCad", rank=1, title="board")
        with self.assertRaises(ValueError):
            Visit("chrome", "Bing", "KiCad", title="board")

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
        panel.navigation_action.return_value = "Switch or open"
        for sites, tabs in ((True, False), (False, True), (False, False), (True, True)):
            panel.auto_sites.get.return_value = sites
            panel.auto_open.get.return_value = tabs
            self.assertEqual(Panel.automatic_action(panel), sites and tabs)

    def test_fallback_is_explicit_and_only_for_known_titles(self):
        self.assertEqual(request("Switch to my Google Drive tab or open it in Edge"),
                         Visit("msedge", "Google Drive", reuse=True))
        for site in ("github.com", "X", "Github then send", "bank", "not github", "google search"):
            self.assertIsNone(request(f"Switch to {site} tab or open it in Chrome"))
        with self.assertRaises(ValueError):
            Visit("chrome", "Google", "notes", reuse=True)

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
    def test_switch_or_open_needs_both_permissions_and_positive_absence(self):
        command = "Switch to GitHub tab or open it in Chrome"
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.act(command)
        self.helper.assert_not_called()
        for frames, state in ((["ready"], "unavailable"), (["ambiguous"], "ambiguous"),
                              (["absent", "changed"], "unavailable"), (["reuse", "stale"], "tab_uncertain"),
                              (["reuse", "wrong present"], "wrong_site"),
                              (["reuse", "verified present"], "reused"),
                              (["reuse", "verified opened 0 1 " + "a"*64], "reused")):
            self.receive.side_effect = frames
            self.assertEqual(self.act(command, allow_tools=True), state)
            self.submit.assert_not_called()
        self.assertEqual(self.work.title_receipt.handle, 18)
        self.receive.side_effect = ["absent", "stable", "opened"]
        self.assertEqual(self.act(command, allow_tools=True), "opened")
        self.submit.assert_called_once_with(self.path, Visit("chrome", "GitHub", reuse=True))
        self.work.session.model_call.assert_not_called()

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

    def test_scoped_guide_needs_explicit_click_and_matching_open_browser(self):
        command = "On docs.example.org/manual, follow Tools then follow Painting in Chrome"
        for approval in (False, None, 1, "true"):
            with self.assertRaisesRegex(ProbeError, "tabs_window"):
                self.act(command, approved_links=approval, allow_start=True, approved_search=True)
        self.helper.assert_not_called()
        self.select.side_effect = ProbeError("named_missing")
        self.assertEqual(self.act(command, approved_links=True, allow_start=True), "closed")
        self.start.assert_not_called()
        self.select.side_effect = None
        self.receive.side_effect = ["ready", "stable", "candidate tools/", "stable", "page",
                                    "candidate tools/painting.html", "stable", "page"]
        self.assertEqual(self.act(command, approved_links=True), "guide_opened")
        self.assertEqual([call.args[1].url for call in self.submit.call_args_list],
                         ["https://docs.example.org/manual/tools/", "https://docs.example.org/manual/tools/painting.html"])
        self.assertNotIn("example.org", str(self.work.session.run.emit.call_args_list))
        self.work.session.model_call.assert_not_called()

    def test_inferred_headings_require_approval_and_verified_replay(self):
        text = "On docs.example.org/manual/, how do I remap keys in Chrome?"
        with patch.object(websites.guide_topics, "resolve_discovery", return_value=None) as resolve:
            with self.assertRaisesRegex(ProbeError, "tabs_window"):
                self.act(text, ai=True)
            for grant in (False, 1, "yes"):
                self.assertEqual(self.act(text, approved_links=True, ai=grant), "abstain")
            resolve.assert_not_called()
            self.assertEqual(self.act(text, approved_links=True, ai=True), "abstain")
            self.helper.assert_not_called()
            self.assertFalse(self.work.guide_meanings)
            resolve.return_value = "hotkeys"
            self.receive.side_effect = ["ready", "stable", "candidate keys.html", "stable", "found"]
            self.assertEqual(self.act(text, approved_links=True, ai=True), "topic_reached")
            self.assertEqual(self.submit.call_args.args[1].url, "https://docs.example.org/manual/keys.html")
            self.assertEqual(self.work.guide_meanings, {request(text).key(): "hotkeys"})
            resolve.reset_mock()
            self.receive.side_effect = ["ready", "stable", "present"]
            self.assertEqual(self.act(text, approved_links=True, ai=True), "topic_reached")
            self.receive.side_effect = ["wrong-guide"]
            self.assertEqual(self.act(text, approved_links=True, ai=True), "wrong_guide")
            self.assertFalse(self.work.guide_meanings)
            resolve.assert_not_called()
            self.submit.assert_called_once()

    def test_discovery_reuses_one_goal_and_requires_final_confirmation(self):
        text = "In the Python docs, find Keyboard shortcuts in Chrome"
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.act(text, allow_start=True, approved_search=True)
        self.helper.assert_not_called()
        self.receive.side_effect = ["ready", "stable", "branch interface/", "stable", "page",
                                    "candidate interface/keys.html", "stable", "found"]
        self.assertEqual(self.act(text, approved_links=True), "topic_reached")
        calls = [line for line in self.child.stdin.getvalue().splitlines() if line.startswith(b"find ")]
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], calls[1])
        self.assertEqual([step.args[1].url for step in self.submit.call_args_list],
                         ["https://docs.python.org/3/interface/", "https://docs.python.org/3/interface/keys.html"])
        self.work.session.model_call.assert_not_called()
        self.submit.reset_mock()
        for reply, expected in ((["present"], "topic_reached"), (["ambiguous"], "guide_ambiguous"),
                                (["branch private/"], "guide_missing"), (["branch ../other"], "guide_missing")):
            self.receive.side_effect = ["ready", "stable", *reply]
            self.assertEqual(self.act(text, approved_links=True), expected)
        self.submit.assert_not_called()
        self.receive.side_effect = ["ready", "stable", "candidate keys/", "stable", "page"]
        self.assertEqual(self.act(text, approved_links=True), "guide_unverified")
        self.submit.assert_called_once()

    def test_wrong_article_return_uses_spare_action_and_pinned_link(self):
        text = "In the Python docs, find Keyboard shortcuts in Chrome"
        miss = ["ready", "stable", "candidate old.html", "stable", "recover new.html"]
        self.work.session.config["safety"]["max_batch"] = 3
        self.receive.side_effect = miss
        self.assertEqual(self.act(text, approved_links=True), "guide_unverified")
        self.assertNotIn(b"return\n", self.child.stdin.getvalue())
        self.work.session.config["safety"]["max_batch"] = 4
        self.receive.side_effect = miss + ["page", "candidate different.html"]
        self.assertEqual(self.act(text, approved_links=True), "guide_missing")
        self.assertEqual(self.submit.call_count, 2)
        self.receive.side_effect = miss + ["page", "candidate new.html", "stable", "found"]
        self.assertEqual(self.act(text, approved_links=True), "topic_reached")
        self.assertTrue(self.submit.call_args.args[1].url.endswith("/new.html"))
        self.assertEqual(self.child.stdin.getvalue().count(b"return\n"), 2)

    def test_wrong_article_never_retries_an_explicit_path_or_a_second_miss(self):
        for alternate in ("old.html", "login/", "../manual/", "https://outside.invalid/"):
            self.receive.side_effect = ["ready", "stable", "candidate old.html", "stable", "recover " + alternate]
            self.assertEqual(self.act("In the Python docs, find Keyboard shortcuts in Chrome",
                                      approved_links=True), "guide_unverified")
        self.receive.side_effect = ["ready", "stable", "candidate tutorial/", "stable", "recover other/"]
        self.assertEqual(self.act("In the Python docs, follow Tutorial in Chrome",
                                  approved_links=True), "guide_unverified")
        self.assertNotIn(b"return\n", self.child.stdin.getvalue())
        self.work.session.config["safety"]["max_batch"] = 8
        self.receive.side_effect = ["ready", "stable", "candidate old.html", "stable", "recover new.html",
                                    "page", "candidate new.html", "stable", "recover third.html"]
        self.assertEqual(self.act("In the Python docs, find Keyboard shortcuts in Chrome",
                                  approved_links=True), "guide_unverified")
        self.assertEqual(self.child.stdin.getvalue().count(b"return\n"), 1)

    def test_required_sections_are_verified_before_discovery(self):
        text = "On docs.example.org/manual/, follow Hardware then follow Routing then find Calibration in Chrome"
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.act(text)
        self.helper.assert_not_called()
        for reply in ("present", "branch hardware/", "candidate private/", "ambiguous"):
            self.receive.side_effect = ["ready", "stable", reply]
            expected = "guide_ambiguous" if reply == "ambiguous" else "guide_missing"
            self.assertEqual(self.act(text, approved_links=True), expected)
        self.submit.assert_not_called()
        first = ["ready", "stable", "candidate hardware/", "stable", "page"]
        self.receive.side_effect = first + ["candidate routing/", "stable", "unverified"]
        self.assertEqual(self.act(text, approved_links=True), "guide_unverified")
        self.assertEqual(self.submit.call_count, 2)
        self.submit.reset_mock()
        both = first + ["candidate routing/", "stable", "page"]
        for reply, expected in ((["present"], "topic_reached"), (["branch more/"], "guide_missing"),
                                (["candidate hardware/"], "guide_missing")):
            self.receive.side_effect = both + reply
            self.assertEqual(self.act(text, approved_links=True), expected)
            self.assertEqual(self.submit.call_count, 2)
            self.submit.reset_mock()
        self.receive.side_effect = both + ["candidate final/", "stable", "found"]
        self.assertEqual(self.act(text, approved_links=True), "topic_reached")
        self.assertEqual([call.args[1].tail for call in self.submit.call_args_list],
                         ["hardware/", "routing/", "final/"])
        self.work.session.model_call.assert_not_called()

    def test_no_extra_discovery_when_budget_is_exhausted(self):
        text = "In the Python docs, find Keyboard shortcuts in Chrome"
        self.work.session.config["safety"]["max_batch"] = 2
        self.assertEqual(self.act(text, approved_links=True), "limit")
        self.helper.assert_not_called()
        self.work.session.config["safety"]["max_batch"] = 3
        self.receive.side_effect = ["ready", "stable", "branch interface/", "stable", "page",
                                    "branch keyboard/", "stable", "page", "branch tools/"]
        self.assertEqual(self.act(text, approved_links=True), "guide_missing")
        self.assertEqual(self.submit.call_count, 2)

    def test_guide_progress_matches_each_verified_tab(self):
        self.receive.side_effect = ["ready", "stable", "page", "candidate tutorial/", "stable", "page",
                                    "candidate tutorial/controlflow.html", "stable", "page"]
        updates = []
        status = self.act("Open Python docs then follow Tutorial then follow Control Flow Tools in Chrome",
                          progress=updates.append)
        self.assertEqual(status, "guide_opened")
        self.assertEqual([row[:2] for row in updates], [(1, 3), (2, 3)])
        self.assertEqual([step.args[1].url for step in self.submit.call_args_list],
                         ["https://docs.python.org/3/", "https://docs.python.org/3/tutorial/",
                          "https://docs.python.org/3/tutorial/controlflow.html"])
        self.assertNotIn("tutorial", str(self.work.session.run.emit.call_args_list).lower())
        self.work.session.model_call.assert_not_called()

    def test_guide_scroll_confirms_each_path_before_opening(self):
        self.receive.side_effect = ["ready", "stable", "reveal tutorial/", "candidate tutorial/", "stable", "page",
                                    "reveal tutorial/tools.html", "candidate tutorial/tools.html", "stable", "page"]
        updates = []
        text = "In the Python docs follow Tutorial then follow Tools in Chrome"
        self.assertEqual(self.act(text, progress=updates.append), "guide_opened")
        self.assertEqual([s.args[1].tail for s in self.submit.call_args_list], ["tutorial/", "tutorial/tools.html"])
        self.assertEqual(self.child.stdin.getvalue().splitlines().count(b"scroll"), 2)
        self.assertEqual([i for i, _, label in updates if label.startswith("Scrolling")], [0, 1])
        self.assertNotIn("tutorial", str(self.work.session.run.emit.call_args_list).lower())

    def test_guide_reveal_does_not_spend_reserved_steps(self):
        self.work.session.config["safety"]["max_batch"] = 3
        self.select.side_effect = [ProbeError("named_missing"), nullcontext(self.window)]
        self.start.return_value = (*self.window[:2], None)
        self.receive.side_effect = ["ready", "stable", "page", "reveal tutorial/"]
        self.assertEqual(self.act("Open Python docs then follow Tutorial in Chrome", allow_start=True), "limit")
        self.assertEqual(self.submit.call_count, 1)
        self.assertNotIn(b"scroll", self.child.stdin.getvalue())
        self.select.side_effect = None
        self.receive.side_effect = ["ready", "stable", "reveal tutorial/", "candidate tutorial/", "stable", "page",
                                    "reveal tutorial/tools.html"]
        self.assertEqual(self.act("In Python docs follow Tutorial then follow Tools in Chrome"), "limit")
        self.assertEqual(self.child.stdin.getvalue().splitlines().count(b"scroll"), 1)
        self.assertEqual(self.submit.call_count, 2)

    def test_guide_reveal_is_single_use_and_bound_to_validated_path(self):
        for replies in (["reveal ../other"], ["reveal private/account"], ["reveal https://elsewhere.invalid"],
                        ["reveal tools/", "reveal tools/"], ["reveal tools/", "candidate other/"],
                        ["reveal tools/", "present"], ["reveal tools/", "changed"],
                        ["reveal tools/", "candidate tools/", "changed"]):
            with self.subTest(replies=replies):
                self.child.stdin = BytesIO()
                self.receive.side_effect = ["ready", "stable", *replies]
                self.assertEqual(self.act("In the Python docs find Tools in Chrome", approved_links=True),
                                 "guide_missing")
                self.assertEqual(self.child.stdin.getvalue().splitlines().count(b"scroll"), int(len(replies) > 1))
        self.submit.assert_not_called()

    def test_guide_stop_before_reveal_prevents_scroll_and_navigation(self):
        def interrupt(step):
            if step[2].startswith("Scrolling"):
                self.guard.check.side_effect = ProbeError("tabs_cancelled")
        self.receive.side_effect = ["ready", "stable", "reveal tutorial/"]
        self.assertEqual(self.act("In the Python docs follow Tutorial in Chrome", progress=interrupt), "guide_missing")
        self.assertNotIn(b"scroll", self.child.stdin.getvalue())
        self.submit.assert_not_called()

    def test_guide_batch_counts_startup_and_current_never_starts(self):
        text = "Open Python docs then follow Tutorial then follow Tools in Chrome"
        self.work.session.config["safety"]["max_batch"] = 2
        self.assertEqual(self.act(text, allow_start=True), "limit")
        self.select.assert_not_called()
        self.select.side_effect = ProbeError("named_missing")
        self.work.session.config["safety"]["max_batch"] = 3
        self.assertEqual(self.act(text, allow_start=True), "limit")
        self.assertEqual(self.act("In Python docs follow Tutorial in Chrome", allow_start=True), "closed")
        self.start.assert_not_called()
        self.submit.assert_not_called()

    def test_current_guide_rejects_changed_or_untrusted_link_before_handoff(self):
        text = "In Python docs follow Tutorial in Chrome"
        self.receive.side_effect = ["wrong-guide"]
        self.assertEqual(self.act(text), "wrong_guide")
        self.window[3].assert_not_called()
        for replies, expected in ((["ambiguous"], "guide_ambiguous"), (["missing"], "guide_missing"),
                                  (["candidate ../foo"], "guide_missing"), (["candidate //foo"], "guide_missing"),
                                  (["candidate test?query=1"], "guide_missing"),
                                  (["candidate tutorial/", "changed"], "guide_missing"),
                                  (["candidate tutorial/", ProbeError("control_cancelled")], "guide_missing")):
            self.receive.side_effect = ["ready", "stable", *replies]
            self.assertEqual(self.act(text), expected)
        self.submit.assert_not_called()

    def test_guide_does_not_retry_or_continue_after_redirect_or_cycle(self):
        text = "In Python docs follow Tutorial then follow Tools in Chrome"
        self.receive.side_effect = ["ready", "stable", "candidate tutorial/", "stable", "unverified"]
        self.assertEqual(self.act(text), "guide_unverified")
        self.assertEqual(self.submit.call_count, 1)
        self.receive.side_effect = ["ready", "stable", "candidate tutorial/", "stable", "page", "candidate tutorial/"]
        self.assertEqual(self.act(text), "guide_missing")
        self.assertEqual(self.submit.call_count, 2)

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

    def test_two_step_request_checks_whole_budget_before_start(self):
        text = "Open first YouTube video for KiCad in Chrome"
        self.work.session.config["safety"]["max_batch"] = 1
        self.assertEqual(self.act(text, approved_search=True), "limit")
        self.image.assert_not_called()
        self.work.session.config["safety"]["max_batch"] = 2
        self.select.side_effect = ProbeError("named_missing")
        self.assertEqual(self.act(text, approved_search=True, allow_start=True), "limit")
        self.start.assert_not_called()
        self.submit.assert_not_called()

    def test_stop_missing_changed_and_malformed_results_send_no_second_url(self):
        for responses, expected in ((["unverified"], "unverified"), (["opened"], "unverified"),
                                    (["results", "missing"], "no_result"),
                                    (["results", "candidate https://bad"], "no_result"),
                                    (["results", "candidate AbC01z-f7_G", "changed"], "no_result"),
                                    (["results", ProbeError("control_cancelled")], "no_result")):
            self.submit.reset_mock()
            self.receive.side_effect = ["ready", "stable", *responses]
            status = self.act("Open first YouTube video for KiCad in Chrome", approved_search=True)
            self.assertEqual(status, expected)
            self.submit.assert_called_once_with(self.path, Visit("chrome", "YouTube", "KiCad", 1))

    def test_verified_second_tab_and_distinct_uncertain_result(self):
        for reply, expected in (("opened", "followed"), ("unverified", "result_unverified"),
                                (ProbeError("native_timeout"), "result_unverified")):
            self.submit.reset_mock()
            alive = Mock()
            self.receive.side_effect = ["ready", "stable", "results", "candidate 12345", "stable", reply]
            status = self.act("Open second Stack Overflow question for C++ in Chrome",
                              approved_search=True, progress=alive)
            self.assertEqual(status, expected)
            alive.assert_called_once_with("question")
            urls = [step.args[1].url for step in self.submit.call_args_list]
            self.assertEqual(urls, ["https://stackoverflow.com/search?q=C%2B%2B",
                                    "https://stackoverflow.com/questions/12345/"])
            self.assertNotIn("12345", str(self.work.session.run.emit.call_args_list))
            self.work.session.model_call.assert_not_called()

    def test_repository_selection_and_revalidated_path(self):
        text = "Search GitHub for drawing tools then open the repository containing canvas in Chrome"
        search = request(text)
        self.assertEqual(search, Visit("chrome", "GitHub", "drawing tools", title="canvas"))
        for key in ("owner/../repo", "org/repo/issues", "user/.git", "a/b.git", "org/repo?x",
                    "org/repo#x", "org%2fproject", "github.com/evil", "org/repo\n"):
            with self.assertRaises(ValueError):
                Result(search, key)
        self.receive.side_effect = ["ready", "stable", "results", "candidate lab/canvas-kit", "stable", "opened"]
        self.assertEqual(self.act(text, approved_search=True), "followed")
        self.assertEqual([step.args[1].url for step in self.submit.call_args_list],
                         ["https://github.com/search?q=drawing+tools", "https://github.com/lab/canvas-kit"])
        self.assertNotIn("canvas-kit", str(self.work.session.run.emit.call_args_list))

    def test_ambiguous_title_cannot_authorize_a_handoff(self):
        self.receive.side_effect = ["ready", "stable", "results", "ambiguous"]
        text = "Search Stack Overflow for python lists then open the question about sorting in Chrome"
        self.assertEqual(self.act(text, approved_search=True), "several_results")
        self.assertEqual(self.submit.call_count, 1)
        self.assertEqual(self.submit.call_args.args[1].url, "https://stackoverflow.com/search?q=python+lists")

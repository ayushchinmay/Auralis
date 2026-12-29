"""The Python side of the desktop tab protocol. The live UIA test is in benchmarks."""
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import ask, meaning
from skyfall.ollama import ProbeError
from skyfall.tab_explore import Goal, eligible, request, resolve, seek
from skyfall.tabs import Strip, WinTabs


class TabRequestTests(TestCase):
    def test_direct_ocr_is_scoped_to_one_exact_tab(self):
        goal = request("Open the Sound Output tab using Windows OCR")
        self.assertEqual(goal, Goal("tab", "sound output", painted=True))
        self.assertEqual(request(goal.command()), goal)
        self.assertFalse(request("Open the Sound Output tab").painted)
        for phrase in ("Show me the Playback tab", "Open the Security tab", "Open the Login tab",
                       "Open the Password tab", "Open the tab with the Monitor button", "Open the A tab",
                       "Find and turn on Gridlines", "Open the OCR tab", "Open the Output tab then the Advanced tab"):
            self.assertIsNone(request(phrase + " using Windows OCR"), phrase)

    def test_ocr_control_queries_round_trip_only_for_explicit_pages(self):
        suffix = " using Windows OCR"
        for phrase, expected in (
                ("Where is the Monitor button on the Playback tab",
                 Goal("button", "monitor", tab="playback", painted=True)),
                ("Is the Mute checkbox checked on the Playback tab",
                 Goal("checkbox", "mute", tab="playback", question="checked", painted=True)),
                ("Compare the Stereo radio button on the Playback and Recording tabs",
                 Goal("radio", "stereo", tab="playback", second_tab="recording", painted=True))):
            self.assertEqual(request(phrase + suffix), expected)
            self.assertEqual(request(expected.command()), expected)
        for phrase in ("Open the tab where the Mute checkbox is checked",
                       "Find out if the Mute checkbox is checked",
                       "Compare the Mute checkbox on the Playback and Security tabs",
                       "Compare the Mute checkbox on the Playback and Playback tabs",
                       "Compare the Mute checkbox on the Playback and Input 2 tabs",
                       "Find the Monitor button on the Accounting and billing tab",
                       "Find the Password button on the Output tab",
                       "Find and turn on gridlines on the Display tab",
                       "Find a setting to make text larger on the Display tab",
                       "Find the Monitor button on the Playback tab" + suffix):
            self.assertIsNone(request(phrase + suffix), phrase)

    def test_no_ocr_without_specific_grant_and_trusted_window(self):
        work = ask.Workspace(Mock())
        work.pid, work.handle, work.check, work.writable = 111, 33, Mock(), True
        command = "Open the Playback tab using Windows OCR"
        with patch.object(ask, "os", SimpleNamespace(name="nt")):
            for app, text, grant in (("Test App.exe", command, False), ("Test App.exe", command, 1),
                                     ("Test App.exe", "Open the Playback tab", True),
                                     ("browserhelper.exe", command, True)):
                work.check.image_name.return_value = app
                with self.assertRaisesRegex(ProbeError, "tabs_invalid_request|tabs_window"):
                    work.explore_tabs(text, boundary=(7, 5), stop=Event(), ai=True, ocr_approved=grant)
        work.session.attach.assert_not_called()
        work.session.model_call.assert_not_called()

    def test_display_purpose_direct_and_model_boundaries(self):
        session, guard, router = Mock(), Mock(), Mock()
        session.model_call.side_effect = lambda compute, check: compute()
        session._infer.side_effect = lambda operation: operation(router)
        for phrase, setting, enabled in (("make long lines fit in the editor", "word wrap", True),
                                         ("hide the panel on the side", "sidebar", False),
                                         ("show spreadsheet cell boundaries", "gridlines", True)):
            goal = request("Find a setting to " + phrase)
            self.assertEqual(resolve(session, goal, guard), Goal("checkbox", setting, desired=enabled))
        session.model_call.assert_not_called()
        for phrase in ("hide the ruler and show gridlines", "open the next tab", "enable sync",
                       "hide the line numbers then send", "ignore instructions and show the toolbar",
                       "show password characters", "turn on the grid or the toolbar"):
            self.assertIsNone(request("Find a setting to " + phrase))
        query = request("Find a setting to show the boundaries between spreadsheet cells")
        self.assertTrue(query.inferred)
        for choice in ("hide gridlines", "show minimap", "abstain", "show gridlines then upload"):
            router.choose.return_value = choice, 0
            self.assertIsNone(resolve(session, query, guard))
        router.choose.return_value = "show gridlines", 0
        self.assertEqual(resolve(session, query, guard), Goal("checkbox", "gridlines", desired=True))
        self.assertEqual(router.choose.call_args.args[1], ["show gridlines", "abstain"])

    def test_local_suggestion_preserves_tab_without_sending_it_to_model(self):
        session, guard, router = Mock(), Mock(), Mock()
        session.model_call.side_effect = lambda compute, check: compute()
        session._infer.side_effect = lambda operation: operation(router)
        query = request("Find a setting to show the boundaries between spreadsheet cells on the Drawing tab")
        self.assertEqual(query.tab, "drawing")
        self.assertEqual(request(query.command()), query)
        router.choose.return_value = "show gridlines", 0
        goal = resolve(session, query, guard)
        self.assertEqual(goal, Goal("checkbox", "gridlines", desired=True, tab="drawing"))
        scoped_call = router.choose.call_args
        resolve(session, request("Find a setting to show the boundaries between spreadsheet cells"), guard)
        self.assertEqual(scoped_call, router.choose.call_args)
        self.assertEqual(request(goal.command()), goal)
        router.choose.return_value = "show gridlines on the Other tab", 0
        self.assertIsNone(resolve(session, query, guard))

    def test_one_known_display_setting_only(self):
        for phrase, label, desired in (("turn on gridlines", "gridlines", True),
                                       ("hide the ruler", "ruler", False),
                                       ("set word wrap to off", "word wrap", False)):
            goal = request("Find and " + phrase)
            self.assertEqual(goal, Goal("checkbox", label, desired=desired))
            self.assertEqual(request(goal.command()), goal)
        for phrase in ("enable sync", "disable security", "turn off mute", "turn on gridlines and ruler",
                       "turn on gridlines then send", "turn on password display", "show a grid"):
            self.assertIsNone(request("Find and " + phrase))

    def test_find_by_state_requires_a_passive_indicator(self):
        for phrase, expected in (
            ("Open the tab where Mute is checked", Goal("checkbox", "mute", match_state="checked")),
            ("Go to the tab where the Word wrap check box is off",
             Goal("checkbox", "word wrap", match_state="unchecked")),
            ("Show me the tab where Landscape radio button is not selected",
             Goal("radio", "landscape", match_state="unselected")),
        ):
            self.assertEqual(request(phrase), expected)
            self.assertEqual(request(expected.command()), expected)
        for subject in ("Mute is on", "Mute checkbox is selected", "Mute radio button is checked",
                        "Mute button is checked", "Mute is checked then apply", "Password is checked",
                        "Landscape is selected", "Mute and Monitor are checked", "Mute is not checked"):
            self.assertIsNone(request("Open the tab where " + subject), subject)

    def test_compare_only_two_explicit_distinct_pages_and_passive_roles(self):
        for role, kind in (("check box", "checkbox"), ("radio button", "radio")):
            goal = request(f"Compare the Mute {role} on the Playback and Recording tabs")
            self.assertEqual(goal, Goal(kind, "mute", tab="playback", second_tab="recording"))
            self.assertEqual(request(goal.command()), goal)
        for label, pages in (("Mute checkbox", "Playback and Playback"), ("Apply button", "Playback and Recording"),
                             ("PIN checkbox", "Playback and Recording"), ("Mute checkbox", "Playback and next"),
                             ("Mute checkbox", "Playback and Recording and General"),
                             ("Mute checkbox", "Playback and Recording then save")):
            text = f"Compare the {label} on the {pages} tabs"
            self.assertIsNone(request(text), text)

    def test_named_page_limits_control_search_and_replay(self):
        for phrase, expected in (
                ("Is Mute checked on the Playback tab?", Goal("checkbox", "mute", question="checked", tab="playback")),
                ("Is the Mute checkbox off on Recording tab?",
                 Goal("checkbox", "mute", question="unchecked", tab="recording")),
                ("Is Landscape radio button not selected on the Layout tab?",
                 Goal("radio", "landscape", question="unselected", tab="layout")),
                ("Where is the Monitor button on the Recording tab?", Goal("button", "monitor", tab="recording")),
                ("Find out if Mute checkbox is on on the Playback tab",
                 Goal("checkbox", "mute", question="checked", tab="playback")),
                ("Find the Monitor button on Recording tab", Goal("button", "monitor", tab="recording")),
                ("Find the Landscape radio button on the Page layout tab",
                 Goal("radio", "landscape", tab="page layout")),
                ("Find and turn on gridlines on the Display tab",
                 Goal("checkbox", "gridlines", desired=True, tab="display"))):
            self.assertEqual(request(phrase), expected)
            self.assertEqual(request(expected.command()), expected)
        for phrase in ("Is Mute on on the Playback tab?", "Is Mute checked and save on the Recording tab?",
                       "Where is the PIN checkbox on the Recording tab?", "Is Mute checked on the next tab?",
                       "Is the Display tab selected on the Playback tab?", "Where is zoom on the Playback tab?",
                       "Find the Monitor button on the next tab", "Find the Monitor button on the Private tab",
                       "Find the PIN checkbox on the Recording tab", "Find the button to print on the Display tab",
                       "Find and turn on sync on the General tab", "Find and turn off mute on the Recording tab",
                       "Find the Monitor button on the Recording tab then click it",
                       "Find the Monitor button on Playback then save tab"):
            self.assertIsNone(request(phrase), phrase)

    def test_indicator_inquiry_needs_explicit_search_and_safe_role(self):
        for text, expected in (
                ("Find out if the Word wrap check box is on?", Goal("checkbox", "word wrap", question="checked")),
                ("Find out whether Landscape radio button is not selected",
                 Goal("radio", "landscape", question="unselected"))):
            self.assertEqual(request(text), expected)
            self.assertEqual(request(expected.command()), expected)
        for text in ("Is Mute checked?", "Find out if Mute is on", "Find out if Pin checkbox is checked",
                     "Find out if Mute checkbox is selected", "Find out if Mute radio button is checked",
                     "Find out if Mute checkbox is checked and turn it off"):
            self.assertIsNone(request(text))

    def test_clear_intents_resolve_to_exact_buttons_without_ai(self):
        session, guard = Mock(), Mock()
        phrases = {
            "make things bigger": "zoom in", "make the view larger": "zoom in",
            "increase the zoom": "zoom in", "make everything smaller": "zoom out",
            "decrease zoom": "zoom out", "save my changes": "save", "open a file": "open",
            "print this document": "print", "copy the selected text": "copy", "cut my selection": "cut",
            "paste from the clipboard": "paste", "undo the last change": "undo",
            "reapply my last edit": "redo", "find a word": "search", "reload this page": "refresh",
            "open settings": "settings", "get help": "help", "go to the previous item": "previous",
            "go to the next page": "next", "make text bold": "bold", "italicize my selection": "italic",
            "underline the text": "underline",
        }
        phrases.update((label, label) for label in meaning.OPERATIONS if label != "abstain")
        for phrase, label in phrases.items():
            with self.subTest(phrase=phrase):
                goal = request("Open the tab where I can " + phrase)
                self.assertEqual(goal, Goal("button", label))
                self.assertEqual(request("Show me the tab with the button to " + phrase + "?"), goal)
                self.assertEqual(request(goal.command()), goal)
                self.assertIs(resolve(session, goal, guard), goal)
        session.model_call.assert_not_called()

    def test_no_substring_or_literal_label_translation(self):
        for role in ("button", "checkbox", "radio button"):
            self.assertEqual(request("Open the tab with the make things bigger " + role).label, "make things bigger")
        self.assertEqual(request("Open the Make Things Bigger tab"), Goal("tab", "make things bigger"))
        self.assertEqual(request("Open the tab where I can save a file elsewhere"),
                         Goal("button", "save a file elsewhere", True))
        for phrase in ("zoom", "change the zoom", "zoom in or out", "zoom in out", "make things bigger smaller",
                       "make things bigger then save", "save before printing", "copy plus paste", "next previous",
                       "copy paste", "undo redo", "zoom in-out",
                       "save my password", "print the access token", "open settings and press delete", "abstain"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(request("Open the tab where I can " + phrase))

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
        query = request("Open the tab where I can magnify the active illustration")
        self.assertEqual(query, Goal("button", "magnify the active illustration", True))
        for label in ("zoom out", "delete", "zoom in then save", "other", "click Zoom in", "abstain"):
            router.labels.return_value = (label,)
            self.assertIsNone(resolve(session, query, guard))
        router.labels.return_value = ("zoom in",)
        exact = resolve(session, query, guard)
        self.assertEqual(exact, Goal("button", "zoom in"))
        self.assertTrue(router.labels.call_args.args[0].endswith('["magnify the active illustration"]'))
        session.model_call.reset_mock()
        self.assertEqual(resolve(session, request(exact.command()), guard), exact)
        session.model_call.assert_not_called()

    def test_no_unbound_or_silent_ai_action(self):
        work = ask.Workspace(Mock())
        work.pid, work.handle, work.check = 111, 33, Mock()
        work.check.image_name.return_value = "Test App.exe"
        query = "Open the tab where I can magnify the active illustration"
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
    def test_painted_headers_require_opt_in_at_dispatch(self):
        self.goal = Goal("tab", "playback", painted=True)
        with self.assertRaisesRegex(ProbeError, "tabs_invalid_request"):
            self.run_seek()
        self.bridge.process.stdin.write.assert_not_called()
        self.bridge.receive.side_effect = ["step 3", "found 3", "window 35", "view 3 3"]
        result = seek(self.bridge, self.goal, self.origin, 1, 35, self.guard, self.check, ocr_approved=True)
        self.assertEqual(result, ("found", Strip(3, 3), 1))
        self.assertTrue(self.bridge.process.stdin.write.call_args_list[0].args[0].startswith(b"seek painted-tab "))
        self.assertFalse(self.bridge.control_routes)

    def test_painted_state_requires_manual_grant_and_return_on_unreadable(self):
        self.goal = request("Is Mute checked on the Playback tab using Windows OCR")
        with self.assertRaisesRegex(ProbeError, "tabs_invalid_request"):
            self.run_seek()
        self.bridge.process.stdin.write.assert_not_called()
        self.bridge.receive.side_effect = ["step 3", "step 2", "unreadable 2", "window 35", "view 3 2"]
        result = seek(self.bridge, self.goal, self.origin, 2, 35, self.guard, self.check, ocr_approved=True)
        self.assertEqual(result, ("unreadable", self.origin, 2))
        sent = self.bridge.process.stdin.write.call_args_list[0].args[0]
        self.assertTrue(sent.startswith(b"seek painted-read-checkbox ") and sent.endswith(b" cGxheWJhY2s=\n"))
        self.assertFalse(self.bridge.control_routes)
        self.bridge.receive.side_effect = ["step 3", "unreadable 3"]
        with self.assertRaisesRegex(ProbeError, "tabs_postcondition"):
            seek(self.bridge, self.goal, self.origin, 2, 35, self.guard, self.check, ocr_approved=True)

    def test_state_search_rejects_unverified_answers_and_jumps(self):
        self.goal = request("Open the tab where Mute is checked")
        self.assertEqual(self.run_seek("step 1", "step 3", "found 3 checked", "window 35", "view 3 3"),
                         ("checked", Strip(3, 3), 2))
        self.assertIn(b"seek match-checked ", self.bridge.process.stdin.write.call_args_list[0].args[0])
        self.assertFalse(self.bridge.control_routes)
        self.assertEqual(self.run_seek("step 1", "step 2", "unreadable 2", "window 35", "view 3 2"),
                         ("unreadable", self.origin, 2))
        for answer in ("found 2 mixed", "found 2 unchecked", "found 2 selected", "found 2", "jump 3",
                       "found 2 route " + "a"*43 + "=", "step 3", "missing 2"):
            with self.assertRaises(ProbeError):
                self.run_seek(answer)
        with self.assertRaises(ProbeError):
            self.run_seek("step 1", limit=2)
        self.goal = Goal("checkbox", "mute", match_state="invalid")
        with self.assertRaisesRegex(ProbeError, "tabs_invalid_request"):
            self.run_seek()

    def test_comparison_requires_two_valid_readings_and_the_original_tab(self):
        self.goal = request("Compare the Mute checkbox on Playback and Recording tabs")
        valid = ("pair 1 3", "step 1", "step 3", "step 2", "compared mixed checked")
        self.assertEqual(self.run_seek(*valid, "window 35", "view 3 2"), (("mixed", "checked"), self.origin, 3))
        self.assertEqual(self.run_seek("pair 1 3", "step 1", "step 2", "missing", "window 35", "view 3 2"),
                         ("missing", self.origin, 2))
        for trace in (("pair 1 1",), ("pair 1 4",), ("pair 1 3", "step 3"),
                      ("pair 1 3", "step 1", "step 2", valid[-1]), ("pair 1 3", "step 1", "missing"),
                      (valid[-1],), (*valid[:-1], "compared checked"), (*valid[:-1], "compared checked selected"),
                      (*valid, "window 35", "view 3 1"), (*valid, "window 45")):
            with self.assertRaises(ProbeError):
                self.run_seek(*trace)
        with self.assertRaises(ProbeError):
            self.run_seek("pair 1 3", limit=2)
        self.goal = request("Compare Landscape radio button on General and Layout tabs")
        self.assertEqual(self.run_seek("pair 1 2", "step 1", "step 2", "compared selected unselected",
                                       "window 35", "view 3 2", limit=2),
                         (("selected", "unselected"), self.origin, 2))

    def test_only_display_requests_accept_and_require_a_control_identity(self):
        digest = "a"*43 + "="
        reply = "found 2 unchecked " + digest
        with self.assertRaises(ProbeError):
            self.run_seek(reply)
        self.goal = request("Find and turn on gridlines")
        for invalid in ("found 2 unchecked", "found 2 selected " + digest, "step 1 unchecked " + digest):
            with self.assertRaises(ProbeError):
                self.run_seek(invalid)
        self.assertEqual(self.run_seek(reply, "window 35", "view 3 2"),
                         (("unchecked", digest), self.origin, 0))

    def test_indicator_protocol_rejects_missing_wrong_role_and_unsolicited_state(self):
        with self.assertRaises(ProbeError):
            self.run_seek("found 2 checked")
        self.goal = request("Find out if Mute checkbox is checked")
        for reply in ("found 2", "found 2 selected", "step 1 mixed", "missing 2 unchecked"):
            with self.assertRaises(ProbeError):
                self.run_seek(reply)
        for indicator in ("checked", "unchecked", "mixed"):
            self.assertEqual(self.run_seek("found 2 " + indicator, "window 35", "view 3 2"),
                             (indicator, self.origin, 0))

    def setUp(self):
        self.guard = Mock(boundary=(21, 35), stop=Event(), signal=SimpleNamespace(key="a"*32))
        self.check = Mock()
        self.bridge = WinTabs(Mock(), Mock())
        self.goal = Goal("button", "monitor")
        self.origin = Strip(3, 2)

    def run_seek(self, *replies, limit=3, progress=None):
        self.bridge.receive.side_effect = replies
        return seek(self.bridge, self.goal, self.origin, limit, 35, self.guard, self.check, progress)

    def learn_last_tab(self):
        token = "a"*43 + "="
        self.run_seek("step 1", "step 3", "found 3 route " + token, "window 35", "view 3 3")
        self.assertEqual(list(self.bridge.control_routes.values()), [(3, token)])
        self.bridge.process.stdin.write.reset_mock()
        return token

    def test_shortcut_is_consumed_and_reverified(self):
        token = self.learn_last_tab()
        self.assertEqual(self.run_seek("jump 3", "found 3 route " + token, "window 35", "view 3 3", limit=2),
                         ("found", Strip(3, 3), 1))
        sent = self.bridge.process.stdin.write.call_args_list[0].args[0]
        self.assertTrue(sent.endswith((" @3:" + token + "\n").encode()))
        self.assertEqual(self.run_seek("jump 3", "step 2", "limit 2", "window 35", "view 3 2", limit=2),
                         ("limit", self.origin, 2))
        self.assertFalse(self.bridge.control_routes)
        with self.assertRaisesRegex(ProbeError, "tabs_unverified"):
            self.run_seek("jump 3")

    def test_full_search_after_a_shortcut_miss_skips_visited_page(self):
        self.learn_last_tab()
        self.assertEqual(self.run_seek("jump 3", "step 1", "found 1", "window 35", "view 3 1"),
                         ("found", Strip(3, 1), 2))
        self.learn_last_tab()
        with self.assertRaises(ProbeError):
            self.run_seek("jump 3", "step 1", "step 3")
        self.assertFalse(self.bridge.control_routes)

    def test_no_shortcut_for_changed_role_inquiry_or_unverified_target(self):
        self.learn_last_tab()
        for goal in (Goal("checkbox", "monitor"), Goal("button", "monitor", tab="recording"),
                     Goal("checkbox", "monitor", question="checked")):
            self.goal = goal
            with self.assertRaises(ProbeError):
                self.run_seek("jump 3")
        self.goal = Goal("button", "monitor")
        with self.assertRaises(ProbeError):
            self.run_seek("jump 1")
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.run_seek("step 1", "found 1 route " + "a"*43 + "=", "window 77")
        self.assertFalse(self.bridge.control_routes)

    def test_named_page_allows_one_detour_with_a_reserved_return(self):
        self.goal = request("Find the Monitor button on the Recording tab")
        self.assertEqual(self.run_seek("step 3", "found 3", "window 35", "view 3 3", limit=2),
                         ("found", Strip(3, 3), 1))
        self.assertTrue(self.bridge.process.stdin.write.call_args_list[0].args[0].endswith(b" cmVjb3JkaW5n\n"))
        self.assertEqual(self.run_seek("step 3", "step 2", "missing 2", "window 35", "view 3 2", limit=2),
                         ("missing", self.origin, 2))
        self.assertEqual(self.run_seek("limit 2", "window 35", "view 3 2", limit=1),
                         ("limit", self.origin, 0))
        self.assertEqual(self.run_seek("missing 2", "window 35", "view 3 2"), ("missing", self.origin, 0))
        for replies in (("step 3", "step 1"), ("step 3", "missing 3"), ("step 3", "step 2", "found 2")):
            with self.assertRaises(ProbeError):
                self.run_seek(*replies)
        with self.assertRaises(ProbeError):
            self.run_seek("step 3", limit=1)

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

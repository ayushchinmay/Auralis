from contextlib import nullcontext
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall.ask import Workspace
from skyfall.audit import public_row
from skyfall.interruption import ApprovalStop, DispatchGuard
from skyfall.navigation import (_TabReport, _TaskGuard, cost, intent, navigate, navigate_many, plan,
                                select_section, settings_question, tab_usage)
from skyfall.ollama import ProbeError
from skyfall.preferences import installed_tags, prefer_tag
from skyfall.voice import grammar_frame, guide_vocabulary, vocabulary


class BrowserNavigation(unittest.TestCase):
    def test_unverified_open_menu_requires_a_new_request(self):
        work = Workspace(Mock())
        for browser in ("chrome", "msedge"):
            for stage in ("menu", "submenu"):
                with patch("skyfall.navigation.navigate_many", return_value=[stage]) as navigate_batch:
                    result = work._navigate((((browser, "tasks"),), False), 7, 9, Mock(),
                                            (100, 9), ApprovalStop())
                    self.assertEqual(result.outcome, stage)
                    self.assertIn("ask again", result.detail)
                    self.assertIn("Task Manager", result.detail)
                    navigate_batch.assert_called_once()
                    work.session.ink.confirm.assert_not_called()

    def report_guard(self, *, dispatched=True, focus=9):
        notice = Mock()
        notice.is_set.return_value = dispatched
        guard = _TaskGuard((100, 5), ApprovalStop(), 5, 13, notice)
        guard.signal = Mock(key="guard")
        guard._candidate = Mock(return_value=True)
        guard.sample = Mock(return_value=(100, focus))
        return guard

    def test_only_a_matching_task_window_can_authorize_a_new_read(self):
        for receipt, focus, sent in (("opened 9", 5, False), ("opened 5", 5, True),
                                     ("present", 9, True), ("opened 8", 9, True), ("opened", 5, True),
                                     ("manager 9", 5, False)):
            guard = self.report_guard(dispatched=sent, focus=focus)
            with self.subTest(receipt=receipt), self.assertRaisesRegex(ProbeError, "named_changed"):
                guard.authorize_read(receipt, Mock())
            self.assertIsNone(guard.read_state)
        guard = self.report_guard(focus=5)
        guard._candidate.return_value = False
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            guard.authorize_read("opened 9", Mock())

    def test_verified_task_grant_requires_stable_focus_and_lease_through_both_samples(self):
        for change in ("input", "focus", "window", "lease", "malformed", "truncated", "no grant"):
            guard, verify, report = self.report_guard(), Mock(), _TabReport("memory")
            if change != "no grant":
                guard.authorize_read("opened 9", verify)
            if change == "window":
                guard._candidate.return_value = False
            if change == "lease":
                verify.side_effect = ProbeError("named_changed")
            if change in ("input", "focus"):
                guard.sample.return_value = (101, 9) if change == "input" else (100, 5)
            data = b"1,2048,40\r\n" if change != "malformed" else b"1,2048,40\r\nprivate\r\n"
            if change == "truncated":
                data = data[:-2]
            if change in ("input", "focus", "lease"):
                with self.assertRaises(ProbeError):
                    guard.finish_read(data, report, verify)
            else:
                self.assertEqual(guard.finish_read(data, report, verify), "verify")
            self.assertIsNone(report.answer)

    def test_task_sampling_notice_follows_identification_and_cannot_override_stop(self):
        guard = self.report_guard()
        on_read = Mock()
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            guard.authorize_read("opened 15", Mock(), on_read)
        on_read.assert_not_called()
        guard = self.report_guard()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            guard.authorize_read("opened 9", Mock(), guard.stop.set)
        self.assertTrue(guard.stop.is_set())

    def test_already_open_manager_keeps_the_original_window_and_cannot_grant_twice(self):
        guard = self.report_guard(dispatched=False, focus=5)
        verify, report = Mock(), _TabReport("topmemory")
        guard.authorize_read("present", verify)
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            guard.authorize_read("present", verify)
        self.assertEqual(guard.finish_read(b"1,1024,4 3,4096,45\r\n", report, verify), "present")
        self.assertEqual((report.answer.manager, report.answer.row), (5, 3))
        self.assertTrue(all(call.args == (guard.stop,) for call in verify.call_args_list))

    def test_combined_report_only_sends_the_grant_on_the_last_task_step(self):
        guard, verify, run = self.report_guard(focus=5), Mock(), Mock()
        notice = Mock(key="notice")
        guard.dispatched = notice
        notice.is_set.return_value = False
        def helper(args, **kwargs):
            if args[4] == "performance":
                self.assertNotIn("on_task", kwargs)
                self.assertNotIn("OCU_TASK_DISPATCH", kwargs["env"])
                return SimpleNamespace(returncode=0, stdout=b"opened\r\n")
            self.assertEqual(args[4:], ["opentabboth", "guard", "performance"])
            self.assertEqual(kwargs["env"]["OCU_TASK_DISPATCH"], "notice")
            notice.is_set.return_value = True
            guard.sample.return_value = (100, 9)
            kwargs["on_task"]("opened 9")
            return SimpleNamespace(returncode=0, stdout=b"1,60,8192,42 2,20,32768,43\r\n")
        with (patch("skyfall.navigation.DispatchNotice", return_value=notice),
              patch("skyfall.navigation._TaskGuard", return_value=nullcontext(guard)),
              patch("skyfall.navigation.compiled_helper", return_value=nullcontext("program")),
              patch("skyfall.navigation.nav_process.run", side_effect=helper) as native):
            result = tab_usage(run, 13, 5, "chrome", (100, 5), guard.stop, verify, metric="both",
                               focus=Mock(), open_routes=(("chrome", "performance"), ("chrome", "tasks")))
        self.assertEqual((result.manager, result.cpu.value, result.memory.value), (9, 60, 32768))
        self.assertEqual(native.call_count, 2)
        self.assertNotIn("32768", str(run.emit.call_args_list))
        self.assertEqual([c.args[0]["action"] for c in run.emit.call_args_list], ["performance", "tasks"])

    def test_report_is_never_attached_to_unrelated_routes(self):
        for routes in ((("chrome", "settings"),), (("code", "tasks"),),
                       (("msedge", "downloads"), ("chrome", "tasks"))):
            with self.assertRaisesRegex(ProbeError, "tabs_invalid_request"):
                navigate_many(Mock(), 13, 5, routes, (100, 5), ApprovalStop(), Mock(),
                              focus=Mock(), tab_report=_TabReport("memory"))
        with self.assertRaisesRegex(ProbeError, "tabs_invalid_request"):
            navigate_many(Mock(), 13, 5, (("chrome", "tasks"),), (100, 5), ApprovalStop(), Mock(),
                          focus=Mock(), tab_report=_TabReport("names"))

    def test_discovery_must_bind_the_report_and_focus_to_a_leased_manager(self):
        for receipt, expected in (("manager 6", 6), ("manager 7", 7), ("opened 7", None),
                                  ("present", None), ("manager 8", None), (None, None)):
            stop, verify, sampling = ApprovalStop(), Mock(), Mock()
            guard = SimpleNamespace(boundary=(12, 2), signal=Mock(key="key"), check=Mock(), lock=nullcontext())
            def activate(desktop, hwnd, signal, active):
                self.assertEqual(active.target_focus, hwnd)
                active.boundary = (12, hwnd)
            def helper(args, **kwargs):
                self.assertEqual(args[4:], ["locatecpu", "key", "7"])
                self.assertEqual(guard.boundary, (12, 2))
                if receipt:
                    kwargs["on_task"](receipt)
                return SimpleNamespace(returncode=0, stdout=b"1,60,42\r\n")
            with (self.subTest(receipt=receipt),
                  patch("skyfall.navigation.DispatchGuard", return_value=nullcontext(guard)),
                  patch("skyfall.navigation.compiled_helper", return_value=nullcontext("program")),
                  patch("skyfall.named_window.Desktop"),
                  patch("skyfall.named_window.focus_window", side_effect=activate) as focus,
                  patch("skyfall.navigation.nav_process.run", side_effect=helper) as native):
                def read():
                    return tab_usage(None, 42, 6, "chrome", (12, 2), stop, verify, metric="cpu",
                                     other=7, discover=True, on_read=sampling)
                if expected:
                    self.assertEqual(read().manager, expected)
                    self.assertEqual(focus.call_args.args[1], expected)
                    sampling.assert_called_once_with()
                else:
                    if receipt:
                        with self.assertRaisesRegex(ProbeError, "named_changed"):
                            read()
                    else:
                        self.assertIsNone(read())
                    focus.assert_not_called()
                    sampling.assert_not_called()
                self.assertEqual(native.call_count, 1)

    def test_reused_task_window_must_retain_focus_and_identity_through_read(self):
        stop, verify = ApprovalStop(), Mock()
        guard = SimpleNamespace(boundary=(12, 2), check=Mock(), signal=SimpleNamespace(key="key"))

        def read(focus):
            return tab_usage(None, 42, 6, "chrome", (12, 2), stop, verify, metric="both", focus=focus)

        def activate(active):
            active.boundary = (12, 6)

        with (patch("skyfall.navigation.DispatchGuard", return_value=nullcontext(guard)) as monitor,
              patch("skyfall.navigation.compiled_helper", return_value=nullcontext("program")),
              patch("skyfall.navigation.nav_process.run", return_value=SimpleNamespace(
                  returncode=0, stdout=b"1,60,8192,42")) as helper):
            self.assertIsNone(read(lambda active: None))
            helper.assert_not_called()
            result = read(activate)
            self.assertEqual(result.cpu.value, 60)
            self.assertEqual(result.manager, 6)
            monitor.assert_called_with((12, 2), stop, target_focus=6)
            self.assertEqual(helper.call_args.args[0], ["program", "42", "6", "chrome", "existingboth", "key", "6"])
            verify.side_effect = [None, None, ProbeError("named_changed")]
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                read(activate)
            self.assertTrue(all(args[0] is stop for args, _ in verify.call_args_list))
            stop.set()
            self.assertIsNone(read(activate))
            self.assertEqual(helper.call_count, 2)

    def test_bookmark_manager_has_a_chrome_only_reviewable_route(self):
        from skyfall.navigation import named_app, preview_path
        from skyfall.routines import from_command
        from skyfall.voice import named_commands
        route = (("chrome", "bookmarks"),)
        for phrase in ("Where are my bookmarks in Chrome?", "Open Chrome bookmark manager",
                       named_commands()["open bookmark manager in chrome"]):
            self.assertEqual(named_app(phrase), "chrome")
            self.assertEqual(plan(phrase, "chrome.exe"), route)
            self.assertFalse(plan(phrase, "msedge.exe"))
            self.assertEqual(from_command("Saved sites", phrase).command(), "Open Bookmark Manager in Chrome")
        self.assertEqual(cost(route), 3)
        self.assertEqual(preview_path(*route[0]), "Bookmarks and lists → Open bookmarks manager")
        self.assertEqual(plan("Open bookmarks then downloads", "chrome.exe"), route + (("chrome", "downloads"),))
        for phrase in ("Open bookmarks bar", "Open bookmark", "Open bookmarks and delete",
                       "Open bookmarks then import", "Open bookmarks from work", "Open favorites"):
            self.assertFalse(plan(phrase, "chrome.exe"))
        self.assertIsNone(intent("Open bookmarks", "msedge.exe"))

    def test_chrome_history_opens_only_the_native_page(self):
        from skyfall.navigation import named_app, preview_path
        from skyfall.voice import named_commands
        route = (("chrome", "history"),)
        spoken = vocabulary(False, ask=True, browser="named")["where is my browsing history in chrome"]
        self.assertEqual(plan(vocabulary(False, ask=True, browser="chrome.exe")["where is my browsing history"],
                              "chrome.exe"), route)
        for phrase in (spoken, "Where's my browsing history in Chrome?", "Open Chrome history",
                       named_commands()["open history in chrome"], named_commands()["open browsing history in chrome"]):
            self.assertEqual(named_app(phrase), "chrome")
            self.assertEqual(plan(phrase, "chrome.exe"), route)
            self.assertFalse(plan(phrase, "msedge.exe"))
            self.assertIsNone(settings_question(phrase, "chrome.exe"))
        self.assertEqual(cost(route), 3)
        self.assertEqual(preview_path(*route[0]), "History \u2192 Open history page")
        for phrase in ("Open download history in Chrome", "Open recent tabs",
                       "Open history then clear it", "Clear browsing history", "Delete history in Chrome",
                       "Open the first history item", "Search Chrome history for a password"):
            self.assertFalse(plan(phrase, "chrome.exe"))
            self.assertIsNone(named_app(phrase, ai=True))
        event = public_row(dict(event="browser_navigation", browser="chrome", action="history", status="opened"))
        self.assertNotIn("history", str(event))

    def test_edge_history_opens_only_the_native_page(self):
        from skyfall.navigation import named_app, preview_path
        from skyfall.voice import named_commands
        route = (("msedge", "history"),)
        spoken = vocabulary(False, ask=True, browser="named")["where is my browsing history in edge"]
        self.assertEqual(plan(vocabulary(False, ask=True, browser="msedge.exe")["where is my browsing history"],
                              "msedge.exe"), route)
        for phrase in (spoken, "Open Microsoft Edge history", named_commands()["open history in edge"],
                       named_commands()["open browsing history in edge"]):
            self.assertEqual(named_app(phrase), "msedge")
            self.assertEqual(plan(phrase, "msedge.exe"), route)
            self.assertFalse(plan(phrase, "chrome.exe"))
        self.assertEqual(cost(route), 3)
        self.assertEqual(preview_path(*route[0]), "History \u2192 Open history page")
        for phrase in ("Clear history in Edge", "Open history then clear it", "Search Edge history for a password",
                       "Open the first history item", "Open download history in Edge"):
            self.assertFalse(plan(phrase, "msedge.exe"))
            self.assertIsNone(named_app(phrase, ai=True))
        event = public_row(dict(event="browser_navigation", browser="msedge", action="history", status="opened"))
        self.assertNotIn("history", str(event))

    def test_edge_downloads_only_opens_the_page(self):
        from skyfall.navigation import named_app, preview_path
        from skyfall.voice import named_commands
        route = (("msedge", "downloads"),)
        for phrase in (named_commands()["open downloads in edge"], "Where are my downloads in Microsoft Edge?"):
            self.assertEqual(named_app(phrase), "msedge")
            self.assertEqual(plan(phrase, "msedge.exe"), route)
        self.assertEqual(cost(route), 3)
        self.assertEqual(preview_path(*route[0]), "Downloads → Open Downloads page")
        for command in ("Clear all download history", "Open downloads then clear", "Open downloads then run",
                        "Open downloads then delete the files", "Open downloads and show in toolbar"):
            self.assertFalse(plan(command, "msedge.exe"))

    def test_edge_favorites_page_is_scoped_and_round_trips(self):
        from skyfall.navigation import named_app, preview_path
        from skyfall.voice import named_commands
        from skyfall.routines import from_command
        route = (("msedge", "favorites"),)
        for command in ("Where are my favorites in Edge?", "Open Microsoft Edge favourites",
                        named_commands()["open favorites in edge"]):
            self.assertEqual(named_app(command), "msedge")
            self.assertEqual(plan(command, "msedge.exe"), route)
            self.assertFalse(plan(command, "chrome.exe"))
            self.assertEqual(from_command("My sites", command).command(), "Open Favorites in Edge")
        self.assertEqual(preview_path(*route[0]), "Favorites → Open Favorites page")
        self.assertEqual(cost(plan("Open favorites then downloads", "msedge.exe")), 6)
        for command in ("Open favorite", "Open favorites bar", "Open favorites then delete",
                        "Open the first favorite", "Open favorites then add a folder"):
            self.assertFalse(plan(command, "msedge.exe"))

    def test_edge_hub_focus_requires_unchanged_tick_and_the_exact_native_window(self):
        from skyfall.navigation import _HubGuard
        for sample, sent in (((100, 9), False), ((101, 9), True), ((100, 7), True)):
            guard = _HubGuard((100, 5), ApprovalStop(), 5, 13)
            guard.signal = Mock()
            guard.sample = Mock(return_value=sample)
            guard.hub_notice = Mock()
            guard.hub_notice.is_set.return_value = sent
            guard._hub_owner = Mock(return_value=None)
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                guard.check()
            if not sent or sample[0] != 100:
                guard._hub_owner.assert_not_called()
            guard.signal.set.assert_called_once()
        for reply, status in (("opened 9", "opened"), ("opened 10", "verify"),
                              ("opened 9 11", "verify"), ("present", "verify")):
            guard = _HubGuard((100, 5), ApprovalStop(), 5, 13)
            guard.signal = Mock()
            guard.hub_notice = Mock()
            guard._hub_owner = Mock(return_value=9)
            guard.sample = Mock(side_effect=[(100, h) for h in (9, 10, 9, 5, 9)])
            for _ in range(3):
                guard.check()
            self.assertEqual(guard.hub_result(reply), status)
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                guard.check()

    def test_camera_and_microphone_are_a_complete_read_only_request(self):
        from skyfall.navigation import named_app, device_pair
        route = (("chrome", "cameraprefs"), ("chrome", "micprefs"))
        for scope, suffix in (("named", " in chrome"), ("chrome.exe", "")):
            phrase = vocabulary(False, ask=True, browser=scope)["check camera and microphone permissions"+suffix]
            self.assertEqual(plan(phrase, "chrome.exe"), route)
            self.assertEqual(named_app(phrase), "chrome" if suffix else None)
        for text in ("Show me my camera and mic permissions in Chrome", "Check Chrome camera and microphone settings",
                     "Open camera permissions in Chrome then microphone settings"):
            self.assertEqual(plan(text, "chrome.exe"), route)
            self.assertEqual(named_app(text), "chrome")
            self.assertFalse(plan(text, "msedge.exe"))
        reverse = plan("Review microphone and webcam permissions in Chrome", "chrome.exe")
        self.assertEqual(reverse, route[::-1])
        self.assertTrue(device_pair(reverse))
        self.assertEqual(cost(reverse), 8)
        self.assertEqual(cost(route), 8)
        self.assertEqual(cost(route + (("chrome", "downloads"),)), 14)
        for text in ("Check camera and webcam permissions", "Allow camera and microphone in Chrome",
                     "Check camera and microphone permissions in Edge", "Review camera and mic settings then enable",
                     "Block camera and microphone permissions in Chrome", "Check camera and mic permissions for example.com",
                     "Check Chrome camera and mic permissions in Chrome"):
            self.assertFalse(plan(text, "chrome.exe"))
            self.assertIsNone(named_app(text, ai=True))

    def test_pair_readings_are_exact_and_replay_only_the_requested_defaults(self):
        from itertools import permutations
        from skyfall.navigation import PERMISSION_NAMES, device_preview, device_report
        from skyfall.routines import from_command
        grammar = vocabulary(False, ask=True, browser="named")
        for first, second in permutations(PERMISSION_NAMES, 2):
            names = PERMISSION_NAMES[first] + " and " + PERMISSION_NAMES[second]
            command = "Check " + names.lower() + " permissions in Chrome"
            route = (("chrome", first), ("chrome", second))
            with self.subTest(command=command):
                self.assertEqual(grammar[command.lower()], command)
                self.assertEqual(plan(command, "chrome.exe"), route)
                self.assertFalse(plan(command, "msedge.exe"))
                self.assertEqual(cost(route), 8)
                self.assertIn(names, device_preview(command, route))
                self.assertFalse(device_report(command, route[::-1]))
                self.assertFalse(device_report(command.replace("Check", "Open"), route))
                self.assertFalse(device_report(command + " then allow both", route))
                routine = from_command("Privacy check", command)
                self.assertEqual(routine.command(), command)
                self.assertIn("Read " + names + " defaults", routine.describe())
        self.assertFalse(plan("Check location and location permissions in Chrome", "chrome.exe"))

    def test_only_explicit_single_device_checks_request_a_reading(self):
        from skyfall.navigation import device_report, named_app
        for name, key in (("camera", "cameraprefs"), ("microphone", "micprefs"),
                          ("location", "locationprefs"), ("notification", "notificationprefs")):
            route = (("chrome", key),)
            for scope, suffix in (("named", " in chrome"), ("chrome.exe", "")):
                phrase = vocabulary(False, ask=True, browser=scope)["check " + name + " permissions" + suffix]
                self.assertEqual(plan(phrase, "chrome.exe"), route)
                self.assertEqual(named_app(phrase), "chrome" if suffix else None)
                self.assertTrue(device_report(phrase, route))
                self.assertFalse(plan(phrase, "msedge.exe"))
                self.assertEqual(cost(route), 6)
            self.assertFalse(device_report("Open " + name + " settings", route))
            self.assertFalse(device_report("Read " + name + " permissions", (("chrome", "siteprefs"),)))
        for text in ("Check camera permissions and allow access", "Check Chrome mic permissions in Chrome",
                     "Review mic permissions for example.com", "Check camera permissions in Edge"):
            self.assertFalse(device_report(text, (("chrome", "micprefs"),)))
            self.assertFalse(device_report(text, (("chrome", "cameraprefs"),)))

    def test_chrome_content_defaults_use_exact_questions_and_replay_fresh_checks(self):
        from skyfall.navigation import (CONTENT_NAMES, ToolContext, device_report, named_app, next_tool,
                                        valid_default)
        from skyfall.routines import from_command
        from skyfall.voice import CONTENT_STATUS

        for question, key in zip(CONTENT_STATUS, CONTENT_NAMES, strict=True):
            route = (("chrome", key),)
            command = question + " in Chrome"
            self.assertEqual(named_app(command), "chrome")
            self.assertEqual(plan(command + "?", "chrome.exe"), route)
            self.assertEqual(cost(route), 7)
            self.assertFalse(plan(command, "msedge.exe"))
            self.assertTrue(device_report(command, route))
            self.assertTrue(device_report(from_command("Review", command).command(), route))
            self.assertTrue(valid_default(key, "allow"))
            self.assertTrue(valid_default(key, "block"))
            self.assertFalse(valid_default(key, "ask"))
            for scope, prompt in (("named", command), ("chrome.exe", question)):
                self.assertEqual(vocabulary(False, ask=True, browser=scope)[prompt.lower()], prompt)
            for extra in (" for example.com", " and allow it", " then disable it", " in Chrome"):
                self.assertFalse(device_report(command + extra, route))
        self.assertTrue(device_report("Are pop-ups blocked by default in Chrome?", (("chrome", "popupprefs"),)))
        self.assertFalse(device_report("Which sites can show images?", (("chrome", "imageprefs"),)))
        prior = ToolContext("chrome", 12, 34, views=("jsprefs",), permission_read=True)
        self.assertEqual(next_tool(prior, "What about images?"), (("chrome", "imageprefs"),))
        self.assertFalse(next_tool(ToolContext("chrome", 12, 34, views=("jsprefs",)), "What about images?"))

    def test_content_overlay_rejects_mixed_or_impossible_states(self):
        from skyfall.annotations import Annotations
        ink = Mock()
        Annotations.device_defaults(ink, 2, 3, 4, {"popupprefs": "allow"})
        ink._send.assert_called_once_with("confirm 2 3 4 devices Pop-ups allow")
        for values in ({"imageprefs": "ask"}, {"jsprefs": "allow", "micprefs": "block"},
                       {"imageprefs": "block", "popupprefs": "allow"}):
            with self.assertRaises(ProbeError):
                Annotations.device_defaults(ink, 2, 3, 4, values)
        self.assertEqual(ink._send.call_count, 1)

    def test_single_device_overlay_omits_unrequested_results(self):
        from skyfall.annotations import Annotations
        ink = Mock()
        Annotations.device_defaults(ink, 2, 3, 4, {"micprefs": "block"})
        ink._send.assert_called_once_with("confirm 2 3 4 devices Microphone block")
        Annotations.device_defaults(ink, 2, 3, 4, {"locationprefs": "ask"})
        ink._send.assert_called_with("confirm 2 3 4 devices Location ask")
        Annotations.device_defaults(ink, 2, 3, 4, {"notificationprefs": "block", "locationprefs": "ask"})
        ink._send.assert_called_with("confirm 2 3 4 devices Location ask Notification block")
        for values in ({}, {"micprefs": "allow"}, {"siteprefs": "ask"}, {"locationprefs": "skip"},
                       {"notificationprefs": "ask", "cameraprefs": "block", "locationprefs": "ask"}):
            with self.assertRaises(ProbeError):
                Annotations.device_defaults(ink, 2, 3, 4, values)
        self.assertEqual(ink._send.call_count, 3)

    def test_permission_summary_rejects_missing_or_untrusted_samples(self):
        route = plan("Review camera and microphone permissions", "chrome.exe")
        guard = Mock()
        guard.signal.key = "a"*32
        with (patch("skyfall.navigation.DispatchGuard", return_value=nullcontext(guard)),
              patch("skyfall.navigation.compiled_helper", return_value=nullcontext("helper.exe")),
              patch("skyfall.navigation.nav_process") as process):
            for data in (b"opened", b"opened allow", b"opened ask extra", b"present unknown"):
                process.run.return_value = SimpleNamespace(returncode=0, stdout=data)
                values = {}
                result = navigate_many(Mock(motion="instant"), 7, 9, route, (1, 2), ApprovalStop(), Mock(), defaults=values)
                self.assertEqual(len(result), 1)
                self.assertNotIn(result[0], ("opened", "present"))
                self.assertFalse(values)
            run = Mock(motion="instant")
            process.run.side_effect = [SimpleNamespace(returncode=0, stdout=b"present block"),
                                       SimpleNamespace(returncode=0, stdout=b"opened ask")]
            values = {}
            states = navigate_many(run, 7, 9, route, (1, 2), ApprovalStop(), Mock(), defaults=values)
            self.assertEqual(states, ["present", "opened"])
            self.assertEqual(values, {"cameraprefs": "block", "micprefs": "ask"})
            self.assertEqual(process.run.call_args.args[0][-1], "cameraprefs")
            self.assertNotIn("block", str(run.emit.call_args_list))
            self.assertNotIn("ask", str(run.emit.call_args_list))

    def test_chrome_permission_pages_are_navigation_only(self):
        from skyfall.navigation import named_app, preview_path
        from skyfall.voice import named_commands
        for label, key in (("site", "siteprefs"), ("camera", "cameraprefs"), ("microphone", "micprefs"),
                           ("location", "locationprefs"), ("notification", "notificationprefs")):
            route = (("chrome", key),)
            for text in (named_commands()["open " + label + " settings in chrome"],
                         "Where can I manage " + label + " permissions in Chrome?",
                         "Open " + label + " permissions in Chrome"):
                self.assertEqual(named_app(text), "chrome")
                self.assertEqual(plan(text, "chrome.exe"), route)
                self.assertFalse(plan(text, "msedge.exe"))
            self.assertEqual(cost(route), 5 if label == "site" else 6)
            self.assertIn("Site settings", preview_path("chrome", key))
            self.assertFalse(plan("Open " + label + " settings in Edge", "msedge.exe"))
        for text in ("Allow camera in Chrome", "Open camera settings then block access",
                     "Open camera settings and enable camera", "Open camera", "Open site",
                     "Open microphone permissions for example.com", "Change location permissions"):
            self.assertFalse(plan(text, "chrome.exe"))
        self.assertEqual(cost(plan("Open camera settings then downloads", "chrome.exe")), 8)
        self.assertEqual(cost(plan("Open microphone settings then extensions", "chrome.exe")), 9)

    def test_content_links_reserve_a_scroll_and_never_change_permissions(self):
        from skyfall.navigation import named_app, preview_path
        from skyfall.voice import named_commands
        for topic, key, label in (("javascript", "jsprefs", "JavaScript"), ("image", "imageprefs", "Images"),
                                  ("pop up", "popupprefs", "Pop-ups and redirects")):
            text = named_commands()["open " + topic + " settings in chrome"]
            route = (("chrome", key),)
            self.assertEqual(named_app(text), "chrome")
            self.assertEqual(plan(text, "chrome.exe"), route)
            self.assertEqual(cost(route), 7)
            self.assertTrue(preview_path("chrome", key).endswith(label))
            self.assertFalse(plan(text.replace("Chrome", "Edge"), "msedge.exe"))
            self.assertFalse(plan(text + " then enable it", "chrome.exe"))
        self.assertEqual(plan("Open pop-ups and redirects in Chrome", "chrome.exe"), (("chrome", "popupprefs"),))
        for text in ("Allow pop-ups", "Block images in Chrome", "Disable JavaScript"):
            self.assertFalse(plan(text, "chrome.exe"))

    def test_site_questions_are_exact_and_do_not_authorize_changes(self):
        from skyfall.voice import CONTENT_QUESTIONS, SITE_QUESTIONS
        from skyfall.navigation import named_app
        picked = vocabulary(False, ask=True, browser="chrome.exe")
        named = vocabulary(False, ask=True, browser="named")
        keys = ("cameraprefs", "micprefs", "locationprefs", "notificationprefs",
                "jsprefs", "imageprefs", "popupprefs")
        for text, key in zip(SITE_QUESTIONS + CONTENT_QUESTIONS, keys, strict=True):
            spoken = text.lower().replace("javascript", "java script")
            self.assertEqual(plan(picked[spoken], "chrome.exe"), (("chrome", key),))
            command = named[spoken+" in chrome"]
            self.assertEqual(named_app(command), "chrome")
            self.assertEqual(plan(command, "chrome.exe"), (("chrome", key),))
            self.assertFalse(plan(text, "msedge.exe"))
            self.assertFalse(plan(text + " then revoke all", "chrome.exe"))
        self.assertEqual(plan("Which websites can access my webcam in Chrome?", "chrome.exe"),
                         (("chrome", "cameraprefs"),))
        for request, key in (("display images", "imageprefs"), ("run java script", "jsprefs"),
                             ("show pop-ups and use redirects", "popupprefs")):
            text = "Where can I review which websites can " + request + " in Chrome?"
            self.assertEqual(plan(text, "chrome.exe"), (("chrome", key),))
        for text in ("Which sites can run JavaScript and disable it", "Which sites can show pop ups on example.com",
                     "Which sites can display my images", "Which sites can run scripts", "Which sites can redirect me",
                     "Send me notifications", "Which sites can send my location",
                     "Show me which sites can see my location and block them", "Which sites can record me"):
            self.assertFalse(plan(text, "chrome.exe"))

    def test_only_exact_browser_intents(self):
        for browser, image in (("chrome", "chrome"), ("edge", "msedge")):
            text = guide_vocabulary()["where is the task manager in " + browser]
            for phrase in [text, "Open task manager", "Where’s the browser task manager?",
                           "Where is the task manager in " + browser + "?"]:
                self.assertEqual(intent(phrase, image.upper() + ".exe"), (image, "tasks"))
            self.assertEqual(intent("Open browser settings", image + ".exe"), (image, "settings"))
            self.assertEqual(intent("Go to extensions", image + ".exe"), (image, "extensions"))
        self.assertEqual(intent("Where are my downloads?", "chrome.exe"), ("chrome", "downloads"))
        self.assertEqual(intent("Open downloads", "msedge.exe"), ("msedge", "downloads"))
        for text in ("Show me how to open settings", "Open settings in Edge", "Do not open settings",
                     "Open chrome settings in Edge", "Open browser settings and reset",
                     "Open settings\n", "Where is the task manager in Windows?", "End process",
                     "Point to task manager", "Open passwords", "Open downloads then run", "", None):
            self.assertIsNone(intent(text, "chrome.exe"))
        self.assertIsNone(intent("Open settings", "unknown.exe"))

    def test_requires_selected_writable_window_and_batch_budget(self):
        work = Workspace(Mock(config={"safety": {"max_batch": 2}}))
        work.check = Mock()
        work.check.image_name.return_value = "chrome.exe"
        work.pid, work.handle = 50, 100
        stop = ApprovalStop()

        def run():
            return work.navigate("Open task manager", boundary=(1, 2), stop=stop)

        with (patch("skyfall.ask.os", SimpleNamespace(name="nt")), patch("skyfall.navigation.navigate_many") as native):
            with self.assertRaisesRegex(ProbeError, "tabs_window"):
                run()
            work.writable, work.handle = True, 0
            with self.assertRaisesRegex(ProbeError, "tabs_window"):
                run()
            work.handle = 100
            self.assertEqual(run().outcome, "abstain")
            stop.set()
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                run()
            native.assert_not_called()

    def test_settings_are_distinct_from_history_and_voice_is_scoped(self):
        for image, browser in (("chrome.exe", "chrome"), ("msedge.exe", "msedge")):
            words = vocabulary(False, ask=True, browser=image)
            self.assertLessEqual(len(grammar_frame(words)), 72*1024+4)
            self.assertEqual(intent(words["open download settings"], image), (browser, "downloadprefs"))
            self.assertEqual(intent("Where are the privacy settings?", image), (browser, "privacy"))
            self.assertEqual(intent("Open font size settings", image), (browser, "appearance"))
            self.assertNotIn("open download settings", vocabulary(True, ask=True, browser=image))
        self.assertNotIn("open download settings", vocabulary(False, ask=True))
        self.assertIsNone(intent("open search engine settings in Chrome", "msedge.exe"))

    def test_find_preview_requires_a_specific_writable_window(self):
        session = Mock(config={"safety": {"max_batch": 6}})
        from contextlib import closing
        with closing(Workspace(session)) as work:
            work.pid, work.handle, work.writable = 42, 123, True
            work.check = Mock()
            work.check.image_name.return_value = "chrome.exe"
            with patch("skyfall.ask.os", SimpleNamespace(name="nt")):
                result = work.preview("Where is Find on page?")
            self.assertEqual((result.kind, result.outcome), ("navigation", "preview"))
            self.assertIn("Find and edit", result.detail)
            self.assertIn("previous search", result.detail)
            session.model_call.assert_not_called()

    def test_find_on_page_opens_only_the_native_bar(self):
        from skyfall.navigation import named_app, preview_path
        from skyfall.voice import named_commands
        from skyfall.guide_tools import catalog
        for app, title, steps in (("chrome", "Chrome", 3), ("msedge", "Edge", 2)):
            image = app + ".exe"
            route = ((app, "findpage"),)
            named = named_commands()["open find on page in " + title.lower()]
            picked = vocabulary(False, ask=True, browser=image)["open find bar"]
            question = vocabulary(False, ask=True, browser="named")["where is find on page in " + title.lower()]
            self.assertEqual(named_app(question), app)
            self.assertEqual(plan(question, image), route)
            for text in (named, picked, "Where is Find on page?", "Open Find in page", "Open the find bar"):
                self.assertEqual(plan(text, image), route)
            self.assertEqual(named_app(named), app)
            self.assertEqual(cost(route), steps)
            self.assertIn("Find", preview_path(*route[0]))
            self.assertTrue(any(tool.key == "findpage" and tool.command.lower() == named.lower()
                                for _, tools in catalog() for tool in tools))
            for text in ("Open find bar then downloads", "Open settings then find bar", "Open find bar and type",
                         "Find my password", "Find on page secret", "Open Find in page for example"):
                self.assertFalse(plan(text, image))
        with self.assertRaisesRegex(ProbeError, "tabs_invalid_request"):
            navigate_many(None, 1, 2, (("chrome", "findpage"), ("chrome", "settings")),
                          (0, 2), ApprovalStop(), Mock())

    def test_chrome_subpages_are_navigation_only_and_scoped(self):
        from skyfall.navigation import preview_path
        from skyfall.voice import CHROME_SUBPAGES, purpose_commands
        named = purpose_commands()
        picked = vocabulary(False, ask=True, browser="chrome.exe")
        for text, key in zip(CHROME_SUBPAGES, ("engines", "fonts", "engines"), strict=True):
            route = (("chrome", key),)
            self.assertEqual(plan(picked[text.lower()], "chrome.exe"), route)
            self.assertEqual(plan(named[text.lower() + " in chrome"], "chrome.exe"), route)
            self.assertFalse(plan(text + " in Edge", "msedge.exe"))
            self.assertFalse(plan(text + " in Chrome then delete history", "chrome.exe"))
            self.assertEqual(preview_path("chrome", key).count("→"), 2)
        for text in ("Change my fonts", "Make Bing my default search engine", "Delete site search",
                     "Open site search then add a shortcut", "Open fonts in Edge"):
            self.assertFalse(plan(text, "chrome.exe"))
        self.assertEqual(cost(plan("Open site search then fonts", "chrome.exe")), 11)

    def test_no_partial_parse_and_one_budget(self):
        route = plan("Open Chrome settings then privacy and security then languages", "chrome.exe")
        self.assertEqual(route, (("chrome", "privacy"), ("chrome", "languages")))
        self.assertEqual(cost(route), 8)
        for phrase in ("open Chrome settings then reset everything", "open privacy then delete history",
                       "open task manager then settings", "open appearance then open languages in edge",
                       "open settings then settings", "open languages\nthen extensions", "open password settings",
                       "open downloads then open settings then open extensions then task manager then languages"):
            self.assertFalse(plan(phrase, "chrome.exe"))

    def test_second_step_requires_prior_document_and_stops_on_change(self):
        guard = Mock()
        guard.signal.key = "a"*32
        route = plan("Open settings then extensions then downloads", "chrome.exe")
        with (patch("skyfall.navigation.DispatchGuard", return_value=nullcontext(guard)) as monitor,
              patch("skyfall.navigation.compiled_helper", return_value=nullcontext("helper.exe")),
              patch("skyfall.navigation.nav_process") as process):
            process.run.side_effect = [SimpleNamespace(returncode=0, stdout=b"opened\n"),
                                       SimpleNamespace(returncode=1, stdout=b"changed\n")]
            self.assertEqual(navigate_many(Mock(motion="instant"), 7, 9, route, (1, 2), ApprovalStop(), Mock()),
                             ["opened", "changed"])
            self.assertEqual(process.run.call_count, 2)
            self.assertEqual(process.run.call_args.args[0][-1], "settings")
            self.assertEqual(process.run.call_args.kwargs["env"]["OCU_GUIDE_MOTION"], "instant")
            monitor.assert_called_once()

    def test_local_router_can_only_select_settings(self):
        for text in ("where can I find passwords in chrome?", "where do I delete all history in Chrome?",
                     "where can I add an email in chrome", "where can i sign in in Chrome",
                     "where can i change fonts in Edge", "where can i hide tabs then reset chrome in chrome",
                     "where do i enter 1234 in Chrome?", "show me how to change my background"):
            self.assertIsNone(settings_question(text, "chrome.exe"))
        question = settings_question("Where can I make text larger in Chrome?", "chrome.exe")
        router = Mock()
        router.choose.return_value = ("appearance", 10)
        self.assertEqual(select_section(router, question), ("chrome", "appearance"))
        self.assertNotIn("tasks", router.choose.call_args.args[1])
        for key in ("tasks", "downloads", "reset", "abstain", "arbitrary"):
            router.choose.return_value = (key, 10)
            self.assertIsNone(select_section(router, question))

    def test_ai_needs_opt_in_and_fresh_input_before_dispatch(self):
        session = Mock(config={"safety": {"max_batch": 8}})
        session.model_call.return_value = ("chrome", "appearance")
        work = Workspace(session)
        work.check = Mock()
        work.check.image_name.return_value = "chrome.exe"
        work.pid, work.handle, work.writable = 1, 2, True
        query = "Where can I increase the size of lettering in Chrome?"
        stop = ApprovalStop()
        guard = Mock()
        guard.check.side_effect = ProbeError("tabs_cancelled")
        with (patch("skyfall.ask.os", SimpleNamespace(name="nt")),
              patch("skyfall.interruption.DispatchGuard", return_value=nullcontext(guard)),
              patch("skyfall.navigation.navigate_many") as native):
            self.assertEqual(work.navigate(query, boundary=(1, 2), stop=stop).outcome, "abstain")
            self.assertEqual(work.preview(query, ai=True).outcome, "preview")
            session.model_call.assert_not_called()
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                work.navigate(query, boundary=(1, 2), stop=stop, ai=True)
            session.model_call.assert_called_once()
            native.assert_not_called()

    def test_packet_omits_section_and_browser(self):
        row = dict(event="browser_navigation", browser="chrome", action="privacy", status="opened")
        self.assertEqual(public_row(row), dict(event="browser_navigation", status="verified"))
        self.assertEqual(public_row(dict(row, status="some private text")),
                         dict(event="browser_navigation", status="incomplete"))

    def test_no_retry_or_invented_success(self):
        for code, output, expected in [(0, b"opened 10\n", "opened"), (0, b"present", "present"),
                                       (0, b"opened", "verify"), (0, b"opened 9", "verify"),
                                       (1, b"opened", "unavailable"), (1, b"submenu", "submenu"),
                                       (0, b"verify", "verify"), (0, b"arbitrary text", "unavailable")]:
            notice = Mock(key="b"*32)
            notice.is_set.return_value = output.startswith(b"opened")
            with (patch("skyfall.navigation.DispatchNotice", return_value=notice),
                  patch("skyfall.interruption.input_reader", return_value=lambda: (1, 9)),
                  patch("skyfall.interruption.StopSignal", return_value=Mock(key="a"*32)),
                  patch("skyfall.navigation.compiled_helper", return_value=nullcontext("helper.exe")),
                  patch("skyfall.navigation.nav_process") as process):
                process.run.return_value = SimpleNamespace(returncode=code, stdout=output)
                self.assertEqual(navigate(Mock(), 7, 9, ("chrome", "tasks"), (1, 2), ApprovalStop(), Mock()), expected)
                process.run.assert_called_once()
                self.assertEqual(process.run.call_args.kwargs["env"]["OCU_TASK_DISPATCH"], "b"*32)
                notice.close.assert_called_once()
                self.assertEqual(process.run.call_args.args[0], ["helper.exe", "7", "9", "chrome", "tasks", "a"*32])

    def test_task_focus_requires_final_dispatch_matching_identity_and_unchanged_input(self):
        for sent, candidate, sample in ((False, True, (100, 9)), (True, False, (100, 9)),
                                        (True, True, (101, 9)), (True, True, (101, 5))):
            marker = Mock()
            marker.is_set.return_value = sent
            guard = _TaskGuard((100, 5), ApprovalStop(), 5, 13, marker)
            guard.signal = Mock()
            guard.sample = Mock(return_value=sample)
            guard._candidate = Mock(return_value=candidate)
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                guard.check()
            self.assertTrue(guard.stop.is_set())
            guard.signal.set.assert_called_once()
            if not sent or sample[0] != 100:
                guard._candidate.assert_not_called()

    def test_task_focus_is_provisional_until_the_native_window_matches(self):
        for reply, status in (("opened 9", "opened"), ("opened 10", "verify"),
                              ("opened", "verify"), ("present", "verify")):
            marker = Mock()
            marker.is_set.return_value = True
            guard = _TaskGuard((100, 2), ApprovalStop(), 5, 13, marker)
            guard.signal = Mock()
            guard.sample = Mock(side_effect=[(100, 5), (100, 9), (100, 9), (100, 5)])
            guard._candidate = Mock(return_value=True)
            guard.check()
            guard.check()
            self.assertEqual(guard.result(reply), status)
            guard._candidate.assert_called_once_with(9)
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                guard.check()

    def test_shortcut_requires_all_prior_windows_and_one_new_manager(self):
        notice = Mock()
        notice.is_set.return_value = False
        guard = _TaskGuard((100, 5), ApprovalStop(), 5, 13, notice)
        with patch("skyfall.named_window.Desktop") as desktop:
            api = desktop.return_value
            api.ready.return_value = True
            before = [(13, 5, 7), (13, 11, 7)]
            api.roots.return_value = before
            guard.pin_browser_windows()
            notice.is_set.return_value = True
            self.assertFalse(guard._candidate(11))
            api.roots.return_value = [(13, 9, 7), *before]
            self.assertTrue(guard._candidate(9))
            for roots in ([(13, 5, 7), (13, 9, 7)], [*before, (13, 9, 8)],
                          [*before, (13, 9, 7), (13, 12, 7)], [*before, (14, 9, 7)]):
                api.roots.return_value = roots
                self.assertFalse(guard._candidate(9))

    def test_task_focus_rejects_extra_roots_and_unrelated_threads(self):
        guard = _TaskGuard((100, 5), ApprovalStop(), 5, 13, Mock())
        with patch("skyfall.named_window.Desktop") as desktop:
            desktop.return_value.ready.return_value = True
            for other in ([(13, 9, 7), (13, 11, 7)], [(13, 9, 8)], [(14, 9, 7)], [(13, 8, 7)]):
                desktop.return_value.roots.return_value = [(13, 5, 7), *other]
                self.assertFalse(guard._candidate(9))
            desktop.return_value.roots.return_value = [(13, 5, 7), (13, 9, 7)]
            self.assertTrue(guard._candidate(9))
            desktop.return_value.ready.return_value = False
            self.assertFalse(guard._candidate(9))

    def test_focus_change_only_to_target_and_no_new_input(self):
        for change in [(100, 7), (101, 5), (101, 7)]:
            guard = DispatchGuard((100, 7), target_focus=5)
            guard.sample = Mock(side_effect=[(100, 5), change, (100, 5)])
            guard.signal = Mock()
            guard.check()
            for _ in range(2):
                with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                    guard.check()
            self.assertTrue(guard.stop.is_set())


class ModelChoices(unittest.TestCase):
    def test_size_hints_follow_role_and_reserve_without_loading(self):
        from skyfall.preferences import model_estimates
        from skyfall.system_status import Capacity
        hardware = dict(vram_mib=6144, vram_reserve_mib=512, ram_mib=32768, ram_reserve_mib=8192)
        gib = 2**30
        with patch("skyfall.ollama.Ollama") as ctor, patch("skyfall.system_status.read") as read:
            client = ctor.return_value
            client.models.return_value = {"test:7b": {"size": 5*gib}, "test:2b": {"size": True},
                                          "test:9b": {"remote_model": "remote", "size": 4*gib}}
            read.side_effect = [Capacity("vram", 6*gib, 5*gib), Capacity("ram", 32*gib, 16*gib)]
            tags, rows = model_estimates({"url": "http://127.0.0.1:11434"}, hardware)
            self.assertEqual(tags, ["test:2b", "test:7b"])
            self.assertIn("Size unknown", rows["ram"][0])
            self.assertIn("Over VRAM budget", rows["vram"][1])
            self.assertIn("Needs probe", rows["ram"][1])
            client.models.assert_called_once_with("tags")
            client.call.assert_not_called()
            read.side_effect = [None, None]
            _, unknown = model_estimates({"url": "http://127.0.0.1:11434"}, hardware)
            self.assertIn("Free memory unknown", unknown["ram"][1])

    def test_inventory_only_local_tags_and_keep_fallbacks(self):
        with patch("skyfall.ollama.Ollama") as ctor:
            client = ctor.return_value
            client.models.return_value = {"example:2b": {}, "weird": {}, "hosted:cloud": {},
                                          "other:3b": {"remote_host": "example.org"}, "bad,tag:4b": {}}
            self.assertEqual(installed_tags({"url": "http://127.0.0.1:11434"}), ["example:2b"])
            client.models.assert_called_once_with("tags")
            client.call.assert_not_called()
        self.assertEqual(prefer_tag("old:1b, example:2b, final:4b", "example:2b"), "example:2b, old:1b, final:4b")
        with self.assertRaises(ValueError):
            prefer_tag("old:1b", "untrusted:cloud")

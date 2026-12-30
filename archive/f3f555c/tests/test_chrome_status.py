"""Chrome switch questions, private read grants and lossless routine replay."""
from contextlib import nullcontext
from dataclasses import replace
import os
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import app_sequence, chrome_status as status, navigation as nav, routines, voice
from skyfall.annotations import Annotations
from skyfall.ask import Workspace
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError


class ChromeQuestions(TestCase):
    def test_all_names_and_aliases_require_exact_scope(self):
        for key, (page, name, aliases) in status.CHECKS.items():
            for topic in (name, *aliases):
                question = f"Check {topic} in Chrome"
                self.assertEqual(status.request(question), (key,))
                self.assertEqual(nav.named_app(question), "chrome")
                self.assertEqual(nav.plan(question, "chrome.exe"), (("chrome", page),))
                self.assertFalse(nav.plan(question, "msedge.exe"))
                self.assertFalse(nav.named_app("Check " + topic))
        self.assertEqual(status.request("Does Chrome keep running in the background?"), ("readbackground",))
        self.assertEqual(status.request("Is Google Chrome's Memory Saver turned on?"), ("readmemory",))
        self.assertEqual(status.request("Is the Home button enabled in Chrome?"), ("readhome",))
        self.assertIn("folder", status.preview(("readprompt",)))
        for invalid in (None, 42, "Check Chrome Memory Saver in Chrome", "Check Memory Saver\n",
                        "Turn on Memory Saver in Chrome", "Check Memory Saver and turn it off in Chrome",
                        "Open Memory Saver", "Check Energy Saver and battery saver in Chrome",
                        "Check Memory Saver and Home button and background apps in Chrome",
                        "Check private passwords in Chrome", "Check Chrome in Edge", "Is energy saver disabled in Edge?",
                        "Check memory saver in Chrome then hide home button", "Check graphics acceleration in Chrome; run"):
            self.assertFalse(status.request(invalid), invalid)

    def test_same_page_coalesces_and_cross_page_preserves_order(self):
        same = "Check Memory Saver and Energy Saver in Chrome"
        pair = "Check hardware acceleration and Memory Saver in Chrome"
        self.assertEqual(nav.plan(same, "chrome.exe"), (("chrome", "performance"),))
        routes = (("chrome", "system"), ("chrome", "performance"))
        self.assertEqual(nav.plan(pair, "chrome.exe"), routes)
        self.assertEqual(nav.cost(routes), 8)
        self.assertFalse(status.report(pair, routes[::-1]))
        self.assertFalse(nav.device_report(pair, routes))
        self.assertFalse(status.report("Open System then Performance in Chrome", routes))

    def test_voice_and_same_window_followups(self):
        for browser in ("named", "chrome.exe"):
            phrases = voice.vocabulary(False, ask=True, browser=browser)
            for words in status.SPOKEN:
                spoken = words + (" in Chrome" if browser == "named" else "")
                self.assertTrue(status.request(phrases[spoken.lower()]))
        context = nav.ToolContext("chrome", 25, 44, views=("performance",), switch_read=True)
        for words in status.FOLLOWUPS:
            self.assertEqual(voice.vocabulary(False, ask=True, browser="named")[words.lower()], words)
            self.assertTrue(nav.next_tool(context, words + "?"))
        phrase = "What about Energy Saver?"
        for stale in (None, replace(context, app="msedge"), replace(context, created=context.created-121),
                      replace(context, switch_read=False), replace(context, views=()),
                      context.after_success(27, 46, (), (("chrome", "performance"),), switch_read=True)):
            self.assertFalse(nav.next_tool(stale, phrase))
        self.assertFalse(nav.next_tool(context, "What about the microphone?"))
        self.assertFalse(nav.next_tool(context, "What about Energy Saver and Home button?"))

    def test_routines_store_controls_only_and_cannot_substitute_page_visits(self):
        for text in ("Check Memory Saver and Energy Saver in Chrome",
                     "Open Chrome then check download prompts",
                     "Check hardware acceleration in Chrome then Open Search in VS Code"):
            saved = routines.from_command("Review", text)
            self.assertEqual(app_sequence.fixed_steps(saved.command()), saved.steps)
            self.assertIn("No settings will change", saved.describe())
            self.assertNotIn(" off", saved.command().lower())
            self.assertNotIn(" on", saved.command().lower())
        for app, keys in (("chrome", ("readhome", "readhome")), ("msedge", ("readhome",)),
                          ("chrome", ("readenergy", "system")), ("chrome", ("readenergy", "checkcamera"))):
            with self.assertRaises(ValueError):
                app_sequence.fixed_command(((app, False, keys),))


class ChromeReading(TestCase):
    def setUp(self):
        self.work = Workspace(Mock())
        self.stop = ApprovalStop()
        guard = Mock()
        guard.signal.key = "a"*32
        self.enterContext(patch.object(nav, "DispatchGuard", return_value=nullcontext(guard)))
        self.enterContext(patch.object(nav, "compiled_helper", return_value=nullcontext("browser.exe")))
        self.engine = self.enterContext(patch.object(nav.nav_process, "run"))
        self.enterContext(patch("skyfall.ask.bundled_helpers", return_value=True))
        self.text = "Check Memory Saver and graphics acceleration in Chrome"
        self.routes = nav.plan(self.text, "chrome.exe")

    def ask(self, text, *answers):
        self.engine.side_effect = [SimpleNamespace(returncode=0, stdout=answer) for answer in answers]
        return self.work._navigate((nav.plan(text, "chrome.exe"), False), 12, 13, Mock(), (7, 13),
                                   self.stop, request=text)

    def test_samples_are_bound_to_original_page_and_never_cached(self):
        run = self.work.session.run
        reply = self.ask(self.text, b"opened readmemory on", b"opened readgraphics off")
        self.assertIn("Memory Saver On", reply.detail)
        self.assertIn("Graphics acceleration Off", reply.detail)
        self.assertFalse(reply.permission_default)
        self.assertEqual(reply.switch_reading, ())
        self.assertEqual([call.kwargs["env"]["OCU_CHROME_READ"] for call in self.engine.call_args_list],
                         ["readmemory", "readgraphics"])
        self.assertEqual(self.engine.call_args.args[0][-1], "performance")
        self.work.session.ink.chrome_switches.assert_called_once_with(
            12, 13, 7, {"readmemory": "on", "readgraphics": "off"})
        self.assertNotIn("readmemory", repr(run.emit.call_args_list))
        second = self.ask(self.text, b"present readmemory off", b"opened readgraphics on")
        self.assertIn("Memory Saver Off", second.detail)

        with patch.dict(os.environ, OCU_CHROME_READ="readmemory"):
            self.ask("Open Performance in Chrome", b"present")
        self.assertNotIn("OCU_CHROME_READ", self.engine.call_args.kwargs["env"])
        self.assertEqual(self.work.session.ink.chrome_switches.call_count, 2)

    def test_single_read_returns_a_keyed_value_for_the_next_step(self):
        reply = self.ask("Check Memory Saver in Chrome", b"present readmemory off")
        self.assertEqual(reply.switch_reading, ("readmemory", "off"))
        self.assertNotIn("readmemory", repr(reply))

    def test_missing_or_changed_observations_never_authorize_another_page(self):
        for data in (b"opened", b"opened readgraphics on", b"present readmemory unknown",
                     b"opened readmemory on readmemory off", b"opened readmemory off\nextra", b"opened off"):
            self.engine.reset_mock()
            result = self.ask(self.text, data)
            self.assertEqual(result.outcome, "verify")
            self.engine.assert_called_once()
        result = self.ask(self.text, b"opened readmemory on", b"present")
        self.assertNotIn("Memory Saver On", result.detail)
        self.work.session.ink.chrome_switches.assert_not_called()
        self.assertIsNone(status.parse("opened readenergy on readmemory off", ("readmemory", "readenergy")))

    def test_no_forged_or_mismatched_grants(self):
        for invalid in ({"readgraphics": None}, {"readmemory": None, "readgraphics": "on"},
                        {"bogus": None}, {}, ("readmemory",)):
            with self.assertRaises(ProbeError):
                nav.navigate_many(Mock(), 12, 13, self.routes, (7, 13), self.stop, Mock(), switches=invalid)
        with self.assertRaises(ProbeError):
            self.work._navigate((self.routes, True), 12, 13, Mock(), (7, 13), self.stop, request=self.text)
        self.engine.assert_not_called()

    def test_only_switch_ids_and_valid_values_can_be_displayed(self):
        ink = Mock()
        Annotations.chrome_switches(ink, 12, 13, 7, {"readhome": "on", "readgroups": "off"})
        ink._send.assert_called_once_with("confirm 12 13 7 switches readhome on readgroups off")
        for bad in ({}, {"readhome": "unknown"}, {"other": "on"}, {"readhome": True},
                    {"readenergy": "on", "readmemory": "on", "readgraphics": "off"}):
            with self.assertRaises(ProbeError):
                Annotations.chrome_switches(ink, 12, 13, 7, bad)

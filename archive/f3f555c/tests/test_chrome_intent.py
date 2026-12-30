"""Interpret only explicit status questions. No model or UI access in unit tests."""
from contextlib import nullcontext
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import chrome_intent as intent, chrome_status, navigation, voice
from skyfall.ask import Workspace
from skyfall.ollama import ProbeError


PAIR = "Does Chrome pause unused tabs to free up RAM and use my GPU?"
LABELS = ("Memory Saver", "Graphics acceleration")


class ChromeIntentTests(TestCase):
    def setUp(self):
        self.session = Mock()
        self.session.config = {"safety": {"max_batch": 8}}
        self.router = Mock()
        self.session.model_call.side_effect = lambda task, check: task()
        self.session._infer.side_effect = lambda select: select(self.router)
        self.choose = self.router.choose_views
        self.choose.return_value = LABELS
        self.work = Workspace(self.session)
        self.stop = Event()
        self.guard = Mock()
        self.enterContext(patch.object(intent, "DispatchGuard", return_value=nullcontext(self.guard)))
        self.enterContext(patch("skyfall.ask.os", SimpleNamespace(name="nt")))
        self.enterContext(patch("skyfall.ask.bundled_helpers", return_value=False))
        self.acquire = self.enterContext(patch("skyfall.launch.acquire",
            return_value=nullcontext(((21, 47, Mock(), Mock()), False))))
        self.engine = self.enterContext(patch.object(navigation, "navigate_many"))
        self.engine.side_effect = self.read

    def read(self, run, pid, handle, routes, boundary, stop, verify, *, switches, **kwargs):
        self.assertEqual(chrome_status.routes(tuple(switches)), routes)
        self.assertTrue(all(value is None for value in switches.values()))
        switches.update(dict.fromkeys(switches, "on"))
        return ["opened"] * len(routes)

    def ask(self, text=PAIR):
        return self.work.navigate_named(text, ai=True, boundary=(7, 12), stop=self.stop)

    def test_scope_and_vocabulary(self):
        self.assertEqual(navigation.named_app(PAIR, ai=True), "chrome")
        self.assertIsNone(navigation.named_app(PAIR, ai=False))
        self.assertFalse(navigation.plan(PAIR, "chrome.exe"))
        self.assertFalse(intent.question(PAIR, "msedge.exe"))
        for text in (None, "Does it put tabs to sleep?", "Is Memory Saver on in Chrome?",
                     "Does Chrome ask where to save downloads?", "Check Memory Saver in Chrome",
                     "Open the settings for my GPU in Chrome", "Where can I save RAM in Chrome?",
                     "Does Chrome use my GPU then turn it off?", "Does Chrome use my GPU and delete data?",
                     "Does Chrome use my GPU and use my GPU?", "Does Chrome use my GPU and RAM and energy?",
                     "Does Chrome keep my password?", "Does Chrome download a file from mysite.com?",
                     "Does Chrome use my location?", "Does Edge use my GPU?", PAIR + "\n", "a"*181):
            with self.subTest(text=text):
                self.assertFalse(intent.question(text, "chrome.exe"))
        for browser in ("named", "chrome.exe"):
            phrases = voice.vocabulary(False, ask=True, browser=browser)
            for words in intent.SPOKEN:
                self.assertTrue(intent.question(phrases[words.lower()], "chrome.exe"))
        self.assertIn("folder", intent.preview(intent.question(intent.SPOKEN[3], "chrome.exe")))
        smart = "Does Chrome put tabs I haven’t used to sleep?"
        self.assertEqual(intent.question(smart, "chrome.exe"), intent.question(smart.replace("’", "'"), "chrome.exe"))
        self.assertTrue(intent.question(smart, "chrome.exe"))

    def test_live_reread_and_a_followup_use_no_inference(self):
        result = self.ask()
        self.assertIn("Memory Saver On", result.detail)
        self.assertIn("Graphics acceleration On", result.detail)
        self.assertTrue(result.inferred)
        self.assertEqual(self.work.app_replay, "Check Memory Saver and Graphics acceleration in Chrome")
        self.assertTrue(self.work.tool_context.switch_read)
        self.assertTrue(all(type(k) is bytes and len(k) == 32 for k in self.work.switch_meanings))
        self.assertEqual(set(self.work.switch_meanings.values()), {"readmemory", "readgraphics"})
        self.assertEqual(self.choose.call_args.args[1], [["Memory Saver"], ["Graphics acceleration"]])
        self.assertNotIn("chrome://", self.choose.call_args.args[0])

        def reread(*args, switches, **kw):
            switches.update(dict.fromkeys(switches, "off"))
            return ["present"] * len(args[3])

        self.engine.side_effect = reread
        replay = self.ask()
        self.assertFalse(replay.inferred)
        self.assertIn("Graphics acceleration Off", replay.detail)
        self.assertIn("Energy Saver Off", self.ask("What about Energy Saver?").detail)
        self.choose.assert_called_once()
        self.assertEqual(self.acquire.call_count, 3)
        self.assertEqual(self.engine.call_count, 3)

    def test_reject_partial_forged_and_cross_domain_answers_before_focusing(self):
        for invalid in (None, (), LABELS[:1], LABELS[::-1], LABELS+("off",),
                        ("Memory Saver", "abstain"), ("Memory Saver", "Home button"),
                        ("Memory Saver", ["Graphics acceleration"]), ("Memory Saver", "readgraphics")):
            self.choose.return_value = invalid
            self.assertEqual(self.ask().outcome, "abstain")
            self.assertFalse(self.work.switch_meanings)
        self.acquire.assert_not_called()
        self.engine.assert_not_called()

    def test_failed_read_consumes_replay_and_duplicate_control_cannot_run(self):
        self.ask()
        self.engine.side_effect = None
        self.engine.return_value = ["opened", "verify"]
        self.assertEqual(self.ask().outcome, "verify")
        self.assertIsNone(self.work.app_replay)
        self.assertFalse(self.work.switch_meanings)
        self.assertIsNone(self.work.tool_context)
        self.choose.return_value = ("Memory Saver", "Memory Saver")
        self.assertEqual(self.ask("Does Chrome save RAM and put unused tabs to sleep?").outcome, "abstain")
        self.assertEqual(self.engine.call_count, 2)

    def test_input_and_budget_changes_block_every_action(self):
        self.session.config["safety"]["max_batch"] = 4
        self.assertEqual(self.ask().outcome, "abstain")
        self.choose.assert_not_called()
        self.session.config["safety"]["max_batch"] = 8
        self.guard.check.side_effect = ProbeError("tabs_cancelled")
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.ask()
        self.acquire.assert_not_called()
        self.engine.assert_not_called()

    def test_only_resolve_new_clauses_and_keep_the_order_on_one_page(self):
        self.session.config["safety"]["max_batch"] = 4
        self.choose.return_value = ("Memory Saver",)
        self.ask("Does Chrome save RAM?")
        self.choose.return_value = ("Energy Saver",)
        result = self.ask("Does Chrome save power on battery and save RAM?")
        self.assertIn("Energy Saver On", result.detail)
        self.assertLess(result.detail.index("Energy Saver"), result.detail.index("Memory Saver"))
        self.assertEqual(self.engine.call_args.args[3], (("chrome", "performance"),))
        self.assertEqual(self.choose.call_args.args[1], [["Energy Saver"]])
        self.assertNotIn("save ram", self.choose.call_args.args[0])

    def test_two_plausible_meanings_require_the_model_to_choose_or_abstain(self):
        question = "Is Chrome set to visually mark inactive tabs?"
        self.choose.return_value = ("abstain",)
        self.assertEqual(self.ask(question).outcome, "abstain")
        self.assertEqual(self.choose.call_args.args[1], [["Memory Saver", "Inactive tabs appearance"]])
        self.engine.assert_not_called()
        self.choose.return_value = ("Inactive tabs appearance",)
        self.assertIn("Inactive tabs appearance On", self.ask(question).detail)
        self.assertEqual(tuple(self.engine.call_args.kwargs["switches"]), ("readinactive",))

    def test_picked_preview_no_model_or_read_and_changed_window_rejected(self):
        self.work.check = Mock()
        self.work.check.image_name.return_value = "chrome.exe"
        self.work.pid, self.work.handle, self.work.writable = 21, 47, True
        self.assertIn("Memory Saver", self.work.preview(PAIR, ai=True).detail)
        self.assertEqual(self.work.navigate(PAIR, ai=False, boundary=(7, 12), stop=self.stop).outcome, "abstain")
        self.choose.assert_not_called()
        self.guard.check.side_effect = lambda: setattr(self.work, "handle", 48)
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.work.navigate(PAIR, ai=True, boundary=(7, 12), stop=self.stop)
        self.engine.assert_not_called()
        self.assertFalse(self.work.switch_meanings)

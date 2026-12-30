"""Direct descriptions go through the same permission and route checks as literal view names."""
from contextlib import nullcontext
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import app_sequence, editors, goal_views, launch, navigation, tool_choices, voice
from skyfall.ask import Workspace
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError


class PlainNavigation(TestCase):
    def setUp(self):
        self.session = Mock(config={"safety": {"max_batch": 8}})
        self.session.model_call.side_effect = AssertionError("unexpected model call")
        self.work = Workspace(self.session)
        self.stop = ApprovalStop()
        self.enterContext(patch("skyfall.ask.os", SimpleNamespace(name="nt")))

    def test_exact_routes_do_not_need_a_model_or_ai_grant(self):
        cases = (
            ("In VS Code, show me files with unstaged changes then show me compiler warnings", "code", "scm problems"),
            ("In VS Code, help me find project files then show me the build errors", "code", "explorer problems"),
            ("In VS Code, show me Git changes then open Output", "code", "scm output"),
            ("Where can I change the editor font size in VS Code?", "code", "codefontsize"),
            ("Where can I make the code easier to read in VS Code?", "code", "codefontsize"),
            ("Where can I change format on save in VS Code?", "code", "codefmtsave"),
            ("Where can I change auto save settings in VS Code?", "code", "codeautosave"),
            ("Where can I change Auto Save Delay in VS Code?", "code", "codedelay"),
            ("Where can I change the font family in VS Code?", "code", "codefamily"),
            ("Where can I change format on save mode in VS Code?", "code", "codefmtmode"),
            ("Where can I change format on paste in VS Code?", "code", "codefmtpaste"),
            ("Where can I change format on type in VS Code?", "code", "codefmttype"),
            ("Show me how to search across all files in VS Code", "code", "find"),
            ("Show me which tabs are using the most memory in Chrome", "chrome", "tasks"),
            ("Where can I see which tabs use the most memory in Edge?", "msedge", "tasks"),
            ("In Google Chrome, show me CPU usage per tab", "chrome", "tasks"),
            ("Where do my downloads go in Microsoft Edge?", "msedge", "downloadprefs"),
            ("Show me where to save memory in Chrome", "chrome", "performance"),
            ("Show me where to save memory in Edge", "msedge", "system"),
            ("Show me how to restore my tabs in Edge", "msedge", "startup"),
            ("Where can I make text larger in Chrome?", "chrome", "appearance"),
            ("Show me where to change the font size in Edge", "msedge", "appearance"),
            ("Show me where to keep rows visible in Excel", "excel", "menufreezepanes"),
            ("Show me where to change paper dimensions in Word", "winword", "menusize"),
            ("Show me how to adjust the slide aspect ratio in PowerPoint", "powerpnt", "menuslidesize"),
            ("Show me the three dimensional preview in KiCad PCB Editor", "pcbnew", "viewer"),
            ("Show me the 3D board viewer in KiCad PCB Editor", "pcbnew", "viewer"),
            ("Show me the circuit simulation in KiCad Schematic Editor", "eeschema", "simulator"),
        )
        for text, app, keys in cases:
            expected = tuple((app, key) for key in keys.split())
            with self.subTest(text=text):
                self.assertEqual(navigation.named_app(text), app)
                for ai in (False, True):
                    option = self.work._plan_navigation(text, app+".exe", (1, 2), self.stop, ai)
                    self.assertEqual(option, (expected, False))
                self.assertFalse(goal_views.groups(text))
        self.session.model_call.assert_not_called()

    def test_editor_questions_reach_the_same_tool_in_ask_and_quick_bar(self):
        for app, key, question in (
            ("excel", "menufreezepanes", "How do I keep the first row visible when scrolling?"),
            ("excel", "menufreezepanes", "How can I keep the headers fixed as I scroll down?"),
            ("excel", "menudatabars", "Where can I add data bars to cells?"),
            ("excel", "menucolorscales", "How do I apply color scales?"),
            ("excel", "menuiconsets", "Where can I find icon sets?"),
            ("winword", "menubottomofpage", "Where can I insert page numbers at the bottom of the page?"),
            ("winword", "menutopofpage", "How do I put page numbers at the top of every page?"),
            ("winword", "menupagemargins", "How can I place page numbers in the margins?"),
            ("winword", "menucurrentposition", "Where can I add a page number at the current position?"),
            ("powerpnt", "menualign", "How do I align two shapes on a slide?"),
            ("powerpnt", "menuslidesize", "How can I change the size of my slides?"),
            ("pcbnew", "viewer", "How do I preview my board in 3D?"),
            ("pcbnew", "stats", "Where can I see how many vias are on my board?"),
            ("pcbnew", "drc", "How do I check my board for design rule violations?"),
            ("pcbnew", "footbrowser", "Where can I browse footprint libraries?"),
            ("eeschema", "erc", "How do I check my schematic for electrical errors?"),
            ("eeschema", "symbolbrowser", "Where can I browse my symbol libraries?"),
        ):
            with self.subTest(question=question):
                named = question[:-1] + " in " + editors.NAMES[app] + "?"
                self.assertEqual(navigation.named_app(named), app)
                steps = ((app, key),)
                for text in (question, named):
                    self.assertEqual(self.work._plan_navigation(text, app + ".exe", (1, 2), self.stop, True),
                                     (steps, False))
                    command = tool_choices.resolve(app, text)
                    self.assertEqual(tool_choices.routes(app, command), steps)
        self.session.model_call.assert_not_called()

    def test_editor_questions_never_match_edit_commands_or_partial_goals(self):
        for app, text in (
            ("excel", "Keep the first row visible when scrolling"),
            ("excel", "How do I keep the first row visible then delete a column?"),
            ("excel", "How do I apply color scales in Word?"),
            ("winword", "Insert page numbers at the bottom of the page"),
            ("winword", "Where can I add a page number and save?"),
            ("powerpnt", "Do not show me how to align two shapes"),
            ("pcbnew", "How do I run DRC and fix all violations?"),
            ("eeschema", "How do I preview my board in 3D?"),
        ):
            self.assertFalse(navigation.plan(text, app + ".exe"), text)
            self.assertFalse(tool_choices.choices(app, text), text)

    def test_incomplete_and_unsafe_requests_never_start_an_app(self):
        for text in ("Where can I find the default search engine in Edge?",
                     "In Chrome, show me which tabs are using the most memory then open downloads",
                     "Show me compiler warnings in VS Code then open File Explorer",
                     "Show me compiler warnings in VS Code then delete files in Chrome",
                     "Open VS Code then open file explorer", "Show me local changes without git in VS Code",
                     "In VS Code, show me build errors then show me compiler warnings",
                     "Show me local changes in VS Code and publish", "Show me the password in Chrome",
                     "Show me how to restore my tabs in Firefox", "Show me my download location at https://site",
                     "Show me project files in VS Code\n", "Do not show me compiler warnings in VS Code",
                     "Show me CPU usage per tab in Chrome and kill the task",
                     "Show me how to alter document text in Word", "Open Chrome then show me login data",
                     "In Chrome, show me local changes in VS Code", "In Chrome, show me my bank account",
                     "Show me where to keep the first row visible in Excel then open Word"):
            with self.subTest(text=text):
                self.assertFalse(navigation.named_app(text))
                self.assertFalse(launch.request(text))
                self.assertFalse(app_sequence.parse(text))

    def test_only_unfamiliar_parts_go_to_ai_and_inference_is_opt_in(self):
        text = "Show me where downloads go in Chrome then show me unresolved compiler warnings in VS Code"
        self.assertFalse(app_sequence.parse(text))
        plans = app_sequence.parse(text, ai=True)
        self.assertEqual([s.app for s in plans], ["chrome", "code"])
        self.assertEqual(plans[0].routes(), (("chrome", "downloadprefs"),))
        self.assertFalse(plans[1].routes())
        self.session.model_call.side_effect = lambda compute, check: compute()
        router = Mock()
        self.session._infer.side_effect = lambda route: route(router)
        router.choose.return_value = ("problems", 7)
        with patch.object(goal_views, "DispatchGuard", return_value=nullcontext(Mock())):
            options = goal_views.resolve(self.session, tuple(s.purposes for s in plans), (1, 2), self.stop)
        self.assertEqual(options, (((("chrome", "downloadprefs"),), False), ((("code", "problems"),), True)))
        self.session.model_call.assert_called_once()
        prompt, menu = router.choose.call_args.args
        self.assertIn("problems", menu)
        self.assertIn("unresolved compiler warnings", prompt)
        self.assertNotIn("download", prompt.lower())
        self.assertNotIn("chrome", prompt.lower())

    def test_replay_only_after_verified_completion(self):
        text = "In VS Code, show me files with unstaged changes then show me compiler warnings"
        target = ((34, 56, Mock(), Mock()), False)
        with (patch("skyfall.launch.acquire", return_value=nullcontext(target)) as acquire,
              patch("skyfall.ask.bundled_helpers", return_value=False),
              patch.object(navigation, "navigate_many", return_value=["opened", "present"]) as native):
            self.assertEqual(self.work.navigate_named(text, boundary=(2, 6), stop=self.stop).outcome, "present")
            self.assertEqual(self.work.app_replay, "Open Source Control then Open Problems in VS Code")
            acquire.assert_called_once_with("code", (2, 6), self.stop, allow_start=False)
            native.return_value = ["present", "changed"]
            self.assertEqual(self.work.navigate_named(text, boundary=(2, 6), stop=self.stop).outcome, "changed")
            self.assertIsNone(self.work.app_replay)
            self.stop.set()
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                self.work.navigate_named(text, boundary=(2, 6), stop=self.stop)
            self.assertEqual(native.call_count, 2)
            self.assertEqual(acquire.call_count, 2)

    def test_all_voice_descriptions_have_fixed_targets_and_the_same_budget(self):
        for spoken, text in voice.purpose_commands().items():
            with self.subTest(text=spoken):
                if app := navigation.named_app(text):
                    option = self.work._plan_navigation(text, app+".exe", (2, 6), self.stop, True)
                    self.assertTrue(option[0])
                    self.assertFalse(option[1])
                else:
                    sequence = app_sequence.parse(text, ai=True)
                    self.assertEqual(len(sequence), 2)
                    self.assertTrue(all(s.routes() and not s.purposes and not s.explicit for s in sequence))
        self.session.config["safety"]["max_batch"] = 5
        with patch.object(app_sequence, "destinations") as dest:
            with self.assertRaisesRegex(ProbeError, "sequence_limit"):
                self.work.navigate_sequence(
                    "Show me where downloads go in Chrome then show me compiler warnings in VS Code",
                    boundary=(1, 2), stop=self.stop, ai=True, allow_start=True)
            dest.assert_not_called()

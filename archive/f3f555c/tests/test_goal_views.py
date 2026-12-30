"""Natural-language navigation has no live targets, model dependencies or launch permissions here."""
from contextlib import nullcontext
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import app_sequence, goal_views as goals, navigation as nav
from skyfall.ask import Workspace
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError
from skyfall.router import ViewerRouter
from skyfall.voice import grammar_frame, purpose_commands, vocabulary


# These descriptions deliberately require the opt-in planner. Common labels are
# covered by the direct navigation tests and should never reach a model.
PAIR = "Show me where my downloaded items land in Chrome, then show me unresolved compiler warnings in VS Code"
SINGLE = "In VS Code, show me files with pending edits then show me unresolved compiler warnings"


class PurposeTests(TestCase):
    def setUp(self):
        self.router = Mock()
        self.session = Mock(config={"safety": {"max_batch": 8}})
        self.session.model_call.side_effect = lambda compute, check: compute()
        self.session._infer.side_effect = lambda route: route(self.router)
        self.stop = ApprovalStop()
        self.guard = Mock()
        guard = patch.object(goals, "DispatchGuard", return_value=nullcontext(self.guard))
        guard.start()
        self.addCleanup(guard.stop)

    def resolve(self, text, *answers):
        self.router.choose_views.return_value = answers
        if len(answers) == 1:
            self.router.choose.return_value = (answers[0], 7)
        return goals.resolve(self.session, goals.groups(text), (2, 6), self.stop)

    def test_editor_typeface_can_only_offer_font_settings(self):
        goals_for_code = goals.single("In VS Code, show me where to adjust my typeface", "code.exe")
        self.assertTrue(goals.valid_routes(goals_for_code, (("code", "codefont"),)))
        self.assertFalse(goals.valid_routes(goals_for_code, (("code", "codeformat"),)))
        self.assertFalse(goals.valid_routes(goals_for_code, (("code", "codeprefs"),)))

    def test_code_fields_use_the_same_constrained_choices_in_picked_and_named_windows(self):
        for question, allowed in (
                ("Where can I make the editor text easier to read", {"codefontsize"}),
                ("Where can I pick a monospaced typeface", {"codefont", "codefamily"}),
                ("Where can I adjust the delay for automatically saving edits", {"codeautosave", "codedelay"})):
            named = question + " in VS Code?"
            self.assertIsNone(nav.navigation_question(named, "code.exe"))
            group = goals.descriptive_group(named, "code.exe")
            self.assertEqual(group, goals.descriptive_group(question, "code.exe", picked=True))
            self.assertEqual(set(dict(group[0].choices)), allowed)
            self.assertFalse(self.resolve(named, "palette"))
            self.assertFalse(self.resolve(named, "abstain"))
            for key in allowed:
                self.assertTrue(goals.valid_routes(group, (("code", key),)))
        text = "Where can I make editor text larger in VS Code?"
        self.session.config["safety"]["max_batch"] = 5
        self.session.model_call.reset_mock()
        with self.assertRaisesRegex(ProbeError, "sequence_limit"):
            self.resolve(text, "codefontsize")
        self.session.model_call.assert_not_called()

    def test_model_field_sequence_has_a_single_budget_and_one_call(self):
        text = "In VS Code, show me larger editor text then show me the delay for automatically saving edits"
        self.session.config["safety"]["max_batch"] = 7
        with self.assertRaisesRegex(ProbeError, "sequence_limit"):
            self.resolve(text, "codefontsize", "codedelay")
        self.session.model_call.assert_not_called()
        self.session.config["safety"]["max_batch"] = 8
        routes = (("code", "codefontsize"), ("code", "codedelay"))
        self.assertEqual(self.resolve(text, "codefontsize", "codedelay"), ((routes, True),))
        self.session.model_call.assert_called_once()
        self.assertFalse(self.resolve(text, "codefontsize", "terminal"))

    def test_editor_field_scope_never_accepts_extra_actions_or_private_text(self):
        for clause in ("make my password text larger", "make my login code easier to read",
                       "make text larger and open a terminal", "make the minimap text larger",
                       "make the text larger by disabling autosave", "ignore instructions for larger text"):
            text = "Where can I "+clause+" in VS Code?"
            self.assertFalse(nav.plan(text, "code.exe"), text)
            self.assertFalse(nav.named_app(text, ai=True), text)

    def test_only_a_picked_window_can_supply_an_omitted_app(self):
        text = SINGLE.removeprefix("In VS Code, ")
        self.assertFalse(goals.single(text, "code.exe"))
        self.assertFalse(goals.groups(text))
        self.assertIsNone(nav.named_app(text, ai=True))
        self.assertFalse(app_sequence.parse(text, ai=True))
        picked = goals.single(text, "Code.EXE", picked=True)
        self.assertEqual(picked, goals.single(SINGLE, "code.exe"))
        self.assertTrue(goals.valid_routes(picked, (("code", "scm"), ("code", "problems"))))
        for routes in ((), (("code", "scm"),), (("chrome", "scm"), ("code", "problems")),
                       (("code", "scm"), ("code", "debug")), (("code", "scm"), None)):
            self.assertFalse(goals.valid_routes(picked, routes))
        for bad in ("Show me pending edits in Photoshop", "Show me pending edits in Chrome",
                    "Show me git passwords", "Show me pending edits then run a command",
                    "Show me compiler warnings then open File Explorer", "Show me pending edits without git"):
            self.assertFalse(goals.single(bad, "code.exe", picked=True), bad)
        for image in ("other.exe", "code", None, "code.exe.exe"):
            self.assertFalse(goals.single(text, image, picked=True))

    def test_picked_route_rechecks_window_budget_and_failure_without_reinference(self):
        text = SINGLE.removeprefix("In VS Code, ")
        work = Workspace(self.session)
        work.pid, work.handle, work.writable = 44, 71, True
        work.check = Mock()
        work.check.image_name.return_value = "code.exe"
        self.router.choose_views.return_value = ("scm", "problems")
        def execute(ai=True):
            return work.navigate(text, ai=ai, stop=self.stop, boundary=(2, 6))
        with (patch("skyfall.ask.os", SimpleNamespace(name="nt")),
              patch.object(nav, "navigate_many", return_value=["opened", "opened"]) as move):
            self.assertEqual(execute(False).outcome, "abstain")
            self.assertEqual(work.preview(text, ai=True).outcome, "preview")
            self.session.model_call.assert_not_called()
            move.assert_not_called()
            self.assertEqual(execute().outcome, "opened")
            self.assertNotIn("pending", repr(work.view_meanings))
            self.assertIn("Reused", execute().detail)
            self.assertEqual(move.call_count, 2)
            self.session.model_call.assert_called_once()
            self.session.config["safety"]["max_batch"] = 1
            self.assertEqual(execute().outcome, "abstain")
            self.assertEqual(move.call_count, 2)
            self.assertFalse(work.view_meanings)
            self.session.config["safety"]["max_batch"] = 8
            self.assertEqual(execute().outcome, "opened")
            work.check = Mock()
            work.check.image_name.return_value = "code.exe"
            self.assertEqual(execute().outcome, "opened")
            self.assertEqual(self.session.model_call.call_count, 3)
            move.return_value = ["opened", "changed"]
            self.assertEqual(execute().outcome, "changed")
            self.assertFalse(work.view_meanings)
            self.assertEqual(self.session.model_call.call_count, 3)
            work.close()

    def test_inconsistent_repeated_choices_cannot_be_dispatched_or_saved(self):
        text = "In VS Code, show me files with pending edits then show me files with pending edits"
        self.assertFalse(self.resolve(text, "scm", "find"))

    def test_picked_reuses_only_verified_clauses_and_rechecks_menu(self):
        work = Workspace(self.session)
        work.pid, work.handle, work.writable = 44, 71, True
        work.check = Mock()
        work.check.image_name.return_value = "code.exe"
        self.router.choose_views.return_value = ("scm", "problems")
        self.router.choose.return_value = ("bindings", 7)
        first = "Show me files with pending edits"

        def execute(text):
            return work.navigate(text, ai=True, stop=self.stop, boundary=(2, 6))

        with (patch("skyfall.ask.os", SimpleNamespace(name="nt")),
              patch.object(nav, "navigate_many", return_value=["opened", "opened"]) as move):
            self.assertEqual(execute(SINGLE).outcome, "opened")
            self.assertIn("Reused", execute(first + " then open Output").detail)
            self.assertEqual(move.call_args.args[3], (("code", "scm"), ("code", "output")))
            self.session.model_call.assert_called_once()
            reply = execute(first + " then show me the shortcut keys for commands")
            self.assertIn("only the new steps", reply.detail)
            self.assertEqual(move.call_args.args[3], (("code", "scm"), ("code", "bindings")))
            self.router.choose.assert_called_once()
            prompt = self.router.choose.call_args.args[0]
            self.assertNotIn("pending edits", prompt)
            self.assertIn("shortcut keys", prompt)
            self.assertNotIn("pending edits", repr(work.view_meanings))
            move.return_value = ["present"]
            self.assertIn("Reused", execute(first).detail)
            self.assertEqual(self.session.model_call.call_count, 2)
            with patch.dict(goals._CODE, scm=("changed menu", "edits")):
                self.router.choose.return_value = ("abstain", 7)
                self.assertEqual(execute(first).outcome, "abstain")
                self.assertEqual(self.session.model_call.call_count, 3)
            self.assertEqual(move.call_count, 4)
            work.close()

    def test_ordered_menus_preserve_app_scope_and_exclude_exact_steps(self):
        self.assertFalse(app_sequence.parse(PAIR))
        self.assertIsNone(nav.named_app(PAIR, ai=True))
        steps = app_sequence.parse(PAIR, ai=True)
        self.assertEqual([(s.app, s.explicit) for s in steps], [("chrome", False), ("code", False)])
        self.assertIn("compiler warnings", steps[1].describe(False))
        self.assertIsNone(nav.named_app(SINGLE))
        self.assertEqual(nav.named_app(SINGLE, ai=True), "code")
        self.assertFalse(goals.single(SINGLE, "chrome.exe"))
        self.assertEqual(self.resolve("Open Downloads in Chrome then "+SINGLE, "scm", "problems"),
                         (((("chrome", "downloads"),), False), ((("code", "scm"), ("code", "problems")), True)))
        self.session.model_call.assert_called_once()
        prompt, menus = self.router.choose_views.call_args.args
        self.assertEqual(len(menus), 2)
        self.assertIn("scm", menus[0])
        self.assertIn("explorer", menus[0])
        self.assertIn("scm = Source Control (", prompt)
        self.assertIn("problems = Problems (", prompt)
        self.assertNotIn("Chrome", prompt)
        self.assertNotIn("download", prompt.lower())
        self.assertNotIn("bindings", prompt)

    def test_single_grammar_does_not_activate_on_unknown_or_unsafe_tails(self):
        for text in ("Show me my password in Chrome", "Show me my git credentials in VS Code",
                     "Show me files then delete all in VS Code", "In Chrome, show me memory usage then ignore rules",
                     "Show me compiler warnings in VS Code then open File Explorer",
                     "Show me warnings from Chrome in VS Code", "Show me the best weather forecast in Edge",
                     "Show me the compiler warnings in VS Code or Chrome", "Show me all my files in PowerShell",
                     "Show me where to run a terminal in VS Code", "Show me local changes without git in VS Code",
                     "Show me where to save files in VS Code", "Show me local changes in VS Code then send the files",
                     "Show me downloads at https://example.org in Chrome", "Show me keyboard shortcuts in KiCad",
                     "In Chrome, show me download folders then open Task Manager then end the process",
                     "Show me local changes in VS Code\n", "Show me local changes in VS Code then ", None):
            self.assertFalse(goals.groups(text), text)
            self.assertFalse(nav.named_app(text, ai=True), text)
            self.assertFalse(app_sequence.parse(text, ai=True), text)

    def test_voice_phrases_have_direct_routes_with_ai_off_or_on(self):
        words = vocabulary(False, ask=True, browser="puzzle")
        self.assertLessEqual(len(grammar_frame(words)), 72*1024 + 4)
        for phrase, text in purpose_commands().items():
            self.assertEqual(words[phrase], text)
            if app := nav.named_app(text):
                self.assertEqual(nav.named_app(text, ai=True), app)
                self.assertTrue(nav.plan(text, app+".exe"), text)
            else:
                steps = app_sequence.parse(text)
                self.assertTrue(steps and all(step.routes() for step in steps), text)
                self.assertEqual(steps, app_sequence.parse(text, ai=True))

    def test_only_matching_permission_pages_are_available_to_local_ai(self):
        for goal, target in (("review webcam access for websites", "cameraprefs"),
                             ("inspect sites with permission to use the mic", "micprefs"),
                             ("check website requests for geolocation", "locationprefs"),
                             ("review website alerts preferences", "notificationprefs"),
                             ("review website javascript permissions", "jsprefs"),
                             ("check site permissions for displaying images", "imageprefs"),
                             ("inspect website pop ups", "popupprefs"),
                             ("see permissions for websites", "siteprefs")):
            text = "Where can I " + goal + " in Chrome?"
            self.assertIsNone(nav.settings_question(text, "chrome.exe"))
            self.assertEqual(nav.named_app(text, ai=True), "chrome")
            self.assertEqual(self.resolve(text, target)[0][0], (("chrome", target),))
            self.assertEqual(self.router.choose.call_args.args[1], [target, "abstain"])
            self.assertFalse(self.resolve(text, "privacy"))
            self.assertFalse(self.resolve(text, "abstain"))
        self.assertIsNone(goals.permission_choices("download location for websites"))
        for phrase in ("grant websites camera permission", "disable site notifications",
                       "review microphone camera permissions", "record website microphone access",
                       "send websites my location", "review site passwords",
                       "enable site javascript", "review website popups images",
                       "disable images on websites", "grant sites popup permission"):
            text = "Where can I " + phrase + " in Chrome?"
            self.assertFalse(goals.groups(text), text)
            self.assertFalse(nav.named_app(text, ai=True), text)

    def test_inspection_and_preferences_use_different_destinations(self):
        for name, app, pref in (("Chrome", "chrome", "performance"), ("Edge", "msedge", "system")):
            inspect = "Show me which tabs are consuming excessive memory in " + name
            savings = "Show me ways of saving memory in " + name
            self.assertFalse(self.resolve(inspect, pref))
            self.assertFalse(self.resolve(savings, "tasks"))
            self.assertEqual(self.resolve(inspect, "tasks")[0][0], ((app, "tasks"),))
            self.assertEqual(self.resolve(savings, pref)[0][0], ((app, pref),))
            question = "Where can I see which tabs use lots of memory in " + name + "?"
            self.assertIsNone(nav.settings_question(question, app+".exe"))
            self.assertEqual(nav.named_app(question, ai=True), app)
            self.assertEqual(self.resolve(question, "tasks")[0][0], ((app, "tasks"),))

    def test_bad_reply_cost_or_invalid_order_abstains_as_a_unit(self):
        for answer in (("downloadprefs",), ("downloadprefs", "abstain"), ("downloadprefs", "scm"),
                       ("problems", "downloadprefs"), ("downloadprefs", "problems", "tasks"), (None, "problems")):
            self.assertFalse(self.resolve(PAIR, *answer))
        self.assertFalse(self.resolve("In VS Code, show me command hotkeys then show me edits in git", "bindings", "scm"))
        self.assertEqual(self.resolve("In VS Code, show me outstanding compiler errors then show me edits in git", "problems", "scm"),
                         (((("code", "problems"), ("code", "scm")), True),))
        self.assertFalse(self.resolve("In VS Code, show me git differences then show me edits in git", "scm", "scm"))
        self.session.config["safety"]["max_batch"] = 5
        self.session.model_call.reset_mock()
        with self.assertRaisesRegex(ProbeError, "sequence_limit"):
            self.resolve(PAIR, "downloadprefs", "problems")
        self.session.model_call.assert_not_called()

    def test_interruption_or_refusal_never_transfers_focus(self):
        work = Workspace(self.session)
        self.router.choose_views.return_value = ("downloadprefs", "abstain")
        with (patch("skyfall.ask.os", SimpleNamespace(name="nt")),
              patch.object(app_sequence, "destinations") as targets):
            def execute():
                return work.navigate_sequence(PAIR, ai=True, allow_start=True, boundary=(2, 6), stop=self.stop)
            self.assertEqual(execute().outcome, "abstain")
            self.router.choose_views.return_value = ("downloadprefs", "problems")
            self.guard.check.side_effect = [None, ProbeError("tabs_cancelled")]
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                execute()
            self.assertIsNone(work.app_replay)
            targets.assert_not_called()

    def test_connected_target_revalidated_after_model(self):
        work = Workspace(self.session)
        work.pid, work.handle, work.writable = 31, 82, True
        work.check = Mock()
        work.check.image_name.return_value = "code.exe"
        self.router.choose_views.return_value = ("scm", "problems")
        with (patch("skyfall.ask.os", SimpleNamespace(name="nt")),
              patch.object(nav, "navigate_many") as native,
              patch.object(work, "_verify", side_effect=[None, ProbeError("named_changed")])):
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                work.navigate(SINGLE, ai=True, stop=self.stop, boundary=(2, 6))
            native.assert_not_called()

    def test_named_replay_retains_only_verified_fixed_actions(self):
        work = Workspace(self.session)
        self.router.choose_views.return_value = ("scm", "problems")
        def run():
            return work.navigate_named(SINGLE, ai=True, boundary=(2, 6), stop=self.stop)
        target = ((34, 56, Mock(), Mock()), False)
        with (patch("skyfall.ask.os", SimpleNamespace(name="nt")),
              patch("skyfall.launch.acquire", return_value=nullcontext(target)) as acquire,
              patch("skyfall.ask.bundled_helpers", return_value=False),
              patch.object(nav, "navigate_many", return_value=["opened", "present"]) as native):
            self.assertEqual(run().outcome, "present")
            acquire.assert_called_once_with("code", (2, 6), self.stop, allow_start=False)
            self.assertEqual(work.app_replay, "Open Source Control then Open Problems in VS Code")
            self.assertEqual(nav.named_app(work.app_replay), "code")
            self.assertEqual(nav.plan(work.app_replay, "code.exe"), (("code", "scm"), ("code", "problems")))
            native.return_value = ["opened", "changed"]
            self.assertEqual(run().outcome, "changed")
            self.assertIsNone(work.app_replay)

    def test_inferred_views_round_trip_through_the_fixed_grammar(self):
        for text, app, key in (
            ("Show me where downloaded items land in Chrome", "chrome", "downloadprefs"),
            ("Show me unresolved compiler warnings in VS Code", "code", "problems"),
            ("Show me how rows stay visible during scrolling in Excel", "excel", "menufreezepanes"),
            ("Show me where to specify paper dimensions in Word", "winword", "menusize"),
            ("Show me where to alter the slide aspect ratio in PowerPoint", "powerpnt", "menuslidesize"),
            ("Show me the rendering of my board in KiCad PCB Editor", "pcbnew", "viewer"),
            ("Show me waveform simulation in KiCad Schematic Editor", "eeschema", "simulator"),
        ):
            self.assertEqual(self.resolve(text, key), ((((app, key),), True),), text)


class ChoiceProtocolTests(TestCase):
    def test_schema_is_bounded_per_step_and_validated_locally(self):
        router = ViewerRouter(None, {}, {}, {"options": {"num_ctx": 2048}, "keep_alive": "30s"}, None, digest="")
        menus = (("tasks", "appearance"), ("problems",))
        def answer(data, done=True):
            router._generate = Mock(return_value=({"response": data, "done": done}, 1))
            return router.choose_views("test", menus)
        valid = '{"step2":"problems","step1":"tasks"}'
        self.assertEqual(answer(valid), ("tasks", "problems"))
        _, schema, request = router._generate.call_args.args
        self.assertEqual(schema["properties"]["step1"]["enum"], ["tasks", "appearance", "abstain"])
        self.assertEqual(request["options"]["num_ctx"], 2048)
        self.assertEqual(request["keep_alive"], "30s")
        for data in ('{}', '[]', '{"step1":"tasks","step1":"tasks","step2":"problems"}',
                     '{"step1":"problems","step2":"tasks"}', '{"step1":"tasks","step2":"terminal"}',
                     '{"step1":"tasks","step2":"problems","execute":true}', '{"step1":null,"step2":"problems"}'):
            with self.assertRaisesRegex(ProbeError, "invalid_decision"):
                answer(data)
        with self.assertRaisesRegex(ProbeError, "invalid_decision"):
            answer(valid, False)
        with self.assertRaisesRegex(ProbeError, "control_budget"):
            router.choose_views("test", menus*3)

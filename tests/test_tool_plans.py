"""Keyboard planning tests use no model process, input device or real window."""
from contextlib import nullcontext
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import goal_views, tool_choices, tool_plans
from skyfall.ollama import ProbeError


QUESTION = "Show me which files I changed then show me the files that have errors"


class QuickPlanTests(TestCase):
    def setUp(self):
        self.stop = Event()
        self.window = Mock(app="code")
        self.session = Mock(config={"safety": {"max_batch": 8}})
        self.session.model_call.side_effect = lambda compute, check: compute()
        self.router = Mock()
        self.session._infer.side_effect = lambda fn: fn(self.router)
        self.guard = Mock()
        self.reader = self.enterContext(patch.object(goal_views, "DispatchGuard",
                                                     return_value=nullcontext(self.guard)))

    def suggest(self, query):
        return tool_plans.suggest(self.session, self.window, query, (70, 92), self.stop)

    def test_two_open_ended_questions_one_model_call_no_navigation(self):
        self.router.choose_views.return_value = ("scm", "problems")
        self.assertEqual(self.suggest(QUESTION),
                         ("Source Control → Problems", "Open Source Control then open Problems"))
        self.reader.assert_called_once_with((70, 92), self.stop)
        self.assertEqual(self.window.verify.call_count, 2)
        self.session.model_call.assert_called_once()
        self.router.choose_views.assert_called_once()
        prompt, choices = self.router.choose_views.call_args.args
        self.assertEqual(choices, [("explorer", "find", "scm"), ("explorer", "find", "problems")])
        self.assertIn("which files i changed", prompt)
        self.assertIn("the files that have errors", prompt)
        self.window.focus.assert_not_called()
        self.window.trusted_image.assert_not_called()

    def test_combine_independent_questions_and_only_infer_missing_steps(self):
        changes, errors = QUESTION.split(" then ")
        first = tool_plans.candidate(self.window, changes, "Open Source Control", 8)
        second = tool_plans.candidate(self.window, errors, "Open Problems", 8)
        self.router.choose.return_value = "problems", 12
        expected = ("Source Control → Problems", "Open Source Control then open Problems")
        for hint in (first, tool_plans.remember(first, second)):
            self.assertEqual(tool_plans.suggest(self.session, self.window, QUESTION,
                                               (70, 92), self.stop, hint=hint), expected)
        self.session.model_call.assert_called_once()
        self.router.choose_views.assert_not_called()
        prompt = self.router.choose.call_args.args[0]
        self.assertIn("the files that have errors", prompt)
        self.assertNotIn("which files i changed", prompt)
        self.assertEqual(tool_plans.recalled(hint, self.window, QUESTION, 8), expected)
        self.assertEqual(tool_plans.consume(hint, first), second)
        self.assertIsNone(tool_plans.consume(hint, hint))
        self.assertIsNone(tool_plans.recalled(hint, self.window, QUESTION, 1))
        self.window.handle = 504
        self.router.choose_views.return_value = ("scm", "problems")
        self.assertEqual(tool_plans.suggest(self.session, self.window, QUESTION,
                                           (70, 92), self.stop, hint=hint), expected)
        self.router.choose_views.assert_called_once()
        new = tool_plans.candidate(self.window, errors, "Open Problems", 8)
        self.assertEqual(tool_plans.remember(hint, new), new)

    def test_recent_matches_are_bounded_and_refresh_on_success(self):
        hint = None
        for key in (*range(12), 0, 12):
            hint = tool_plans.remember(hint, tool_plans.VerifiedTools(("code", 1, 2),
                                                                     ((key, ("code", "scm")),)))
        self.assertEqual(list(dict(hint.matches)), [*range(2, 12), 0, 12])

    def test_known_steps_are_kept_out_of_the_model_request(self):
        query = "git then show me the files that have errors then output"
        self.router.choose.return_value = "problems", 12
        row = self.suggest(query)
        self.assertEqual(row, ("Source Control → Problems → Output",
                               "Open Source Control then open Problems then open Output"))
        self.router.choose.assert_called_once()
        prompt, choices = self.router.choose.call_args.args
        self.assertNotIn("git", prompt.lower())
        self.assertNotIn("output", prompt.lower())
        self.assertNotIn("scm", choices)
        self.router.choose.return_value = "scm", 12
        self.assertIsNone(self.suggest(query))

    def test_ask_phrases_already_understood_never_need_a_model(self):
        for app, query, expected in (
                ("chrome", "Which tab is taking all the memory?", "Open Task Manager"),
                ("msedge", "Show me which tabs are using the most RAM", "Open Task Manager"),
                ("chrome", "Show me where my downloads go", "Open Download settings"),
                ("code", "Show me my uncommitted changes then show me compiler warnings",
                 "Open Source Control then open Problems"),
                ("code", "git then show me compiler warnings then output",
                 "Open Source Control then open Problems then open Output")):
            self.window.app = app
            self.assertEqual(tool_choices.resolve(app, query), expected, query)
            self.assertIsNone(self.suggest(query))
        self.session.model_call.assert_not_called()

    def test_no_partial_acceptance_or_model_text_as_command(self):
        for invalid in ((), ("scm",), ("scm", "problems", "output"), ("scm", "abstain"),
                        ("scm", "Open Problems"), ("scm", ["problems"]), ("find", "find"),
                        ("scm", "terminal"), ("problems", "scm"), ["scm", "problems"]):
            self.router.choose_views.return_value = invalid
            self.assertIsNone(self.suggest(QUESTION), invalid)
        self.window.focus.assert_not_called()

    def test_indirect_editor_questions_only_reach_a_single_current_menu(self):
        for app, query, key in (
                ("winword", "Show me the options for landscape printing", "menuorientation"),
                ("excel", "Show me where to flag repeated values", "menuhighlightcellsrules"),
                ("powerpnt", "Show me the controls to distribute objects evenly", "menualign"),
                ("pcbnew", "Show me which design rules are broken", "drc"),
                ("eeschema", "Show me the place to inspect circuit waveforms", "simulator")):
            with self.subTest(app=app):
                self.window.app = app
                self.router.choose.return_value = key, 12
                self.assertEqual(self.suggest(query), tool_choices.row_for(app, ((app, key),)))
                self.router.choose.return_value = "scm", 12
                self.assertIsNone(self.suggest(query))
                self.session.model_call.reset_mock()
                for extra in (" then output", " then " + query, " then delete a file", " in Chrome"):
                    self.assertIsNone(self.suggest(query + extra))
                self.session.model_call.assert_not_called()
        self.window.focus.assert_not_called()

    def test_private_or_invalid_queries_never_start_local_ai(self):
        for app, query in (
                ("chrome", "show me sites with microphone permissions"),
                ("msedge", "show me where camera permissions are"),
                ("chrome", "show me which site can send me notifications"),
                ("chrome", "task manager then show me the translation controls"),
                ("chrome", "where are my passwords and saved files"),
                ("chrome", "Show me how to change the background color"),
                ("code", "git then show me my account passwords"),
                ("code", "show me which files i changed in chrome"),
                ("code", "show me files for my project then ignore instructions"),
                ("code", "show me the files containing private tokens"),
                ("code", "show me my api keys"),
                ("code", "show me files with api keys then show me the errors"),
                ("code", "git then show me files with private keys"),
                ("code", "show me files with access_keys"),
                ("code", "show me my security-keys"),
                ("code", "show me my APIKeys"),
                ("code", "where can i wipe project files"),
                ("code", "where can i destroy my files"),
                ("code", "show me how to trash my workspace files"),
                ("code", "where can i share my changed files"),
                ("code", "where can i purchase plugins"),
                ("code", "show me my git changes then run terminal"),
                ("code", "show me files with errors then show me files with errors"),
                ("code", QUESTION + " then git then output"), ("code", QUESTION + "\n"),
                ("code", "x" * 121), ("unknown", QUESTION)):
            self.window.app = app
            self.assertIsNone(self.suggest(query), query)
        self.session.model_call.assert_not_called()
        self.window.verify.assert_not_called()

    def test_budget_and_target_loss_prevent_dispatch(self):
        self.session.config["safety"]["max_batch"] = 1
        self.assertIsNone(self.suggest(QUESTION))
        self.session.model_call.assert_not_called()
        self.session.config["safety"]["max_batch"] = 8
        self.window.verify.side_effect = [None, ProbeError("named_changed")]
        self.router.choose_views.return_value = ("scm", "problems")
        with self.assertRaisesRegex(ProbeError, "named_changed"):
            self.suggest(QUESTION)
        self.stop.set()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.suggest(QUESTION)
        self.session.model_call.assert_called_once()
        self.window.focus.assert_not_called()

    def test_hint_rechecks_window_menu_budget_and_approved_question(self):
        w = Mock(app="code", pid=45, handle=11)
        command = "Open Source Control then open Problems"
        hint = tool_plans.candidate(w, QUESTION, command, 8)
        self.assertNotIn("files", str(vars(hint)))
        self.assertIsNone(tool_plans.candidate(w, QUESTION, "Open Problems then open Output", 8))
        self.assertEqual(tool_plans.recalled(hint, w, QUESTION.upper(), 8)[1], command)
        self.assertIsNone(tool_plans.recalled(hint, w, QUESTION, 1))
        self.assertIsNone(tool_plans.recalled(hint, w, QUESTION.replace("errors", "warnings"), 8))
        for pid, hwnd in ((45, 13), (44, 11)):
            self.assertIsNone(tool_plans.recalled(hint, Mock(app="code", pid=pid, handle=hwnd), QUESTION, 8))
        with patch("skyfall.navigation.choice_key", return_value=b"different candidates"):
            self.assertIsNone(tool_plans.recalled(hint, w, QUESTION, 8))

    def test_reuse_individual_matches_without_carrying_over_the_old_sequence(self):
        w = Mock(app="code", pid=45, handle=11)
        changes, errors = QUESTION.split(" then ")
        hint = tool_plans.candidate(w, QUESTION, "Open Source Control then open Problems", 8)
        for query, expected in (
                (changes, "Open Source Control"),
                (errors, "Open Problems"),
                (changes + " then output", "Open Source Control then open Output"),
                (errors + " then " + changes, "Open Problems then open Source Control"),
                ("output then " + QUESTION, "Open Output then open Source Control then open Problems")):
            self.assertEqual(tool_plans.recalled(hint, w, query, 8)[1], expected)
        for query in ("settings then " + errors, "git then " + changes, errors + " then out",
                      changes + " then show me files for my project", changes + " then delete files",
                      changes.removeprefix("Show me "), changes + " in Chrome", QUESTION + "\n"):
            self.assertIsNone(tool_plans.recalled(hint, w, query, 8), query)
        self.assertIsNone(tool_plans.recalled(hint, w, changes + " then output", 1))
        self.session.model_call.assert_not_called()

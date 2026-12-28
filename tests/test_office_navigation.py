"""Office navigation has a separate, bounded UIA surface from document editing."""
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import app_sequence, editors, launch, navigation, voice
from skyfall.ask import Workspace
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError


class OfficeNavigation(TestCase):
    def test_manifest_matches_typed_and_spoken_routes(self):
        phrases = voice.vocabulary(False, ask=True, browser="named")
        voice.grammar_frame(phrases)
        lines = editors.office_resource().decode("ascii").splitlines()
        self.assertEqual(len(set(lines)), 54)
        self.assertEqual(sum(line.count("|") == 5 for line in lines), 10)
        for line in lines:
            app, key, *path = line.split("|")
            self.assertIn(app, editors.OFFICE)
            self.assertIn(path[0], editors.RIBBON_TABS[app])
            self.assertIn(len(path), (1,) if key.startswith("tab") else (3, 4))
            self.assertEqual(navigation.cost(((app, key),)), len(path))
            self.assertEqual(navigation.preview_path(app, key), " → ".join(path))
            title = navigation.LABELS[key].lower()
            suffix = title + " in " + launch.CATALOG[app].spoken
            verb = "are" if title.endswith("s") else "is"
            for words in ("open " + suffix, f"where {verb} the " + suffix, f"where {verb} " + suffix):
                text = phrases[words]
                self.assertEqual(navigation.named_app(text), app)
                self.assertEqual(navigation.plan(text, app+".exe"), ((app, key),))
            request = phrases["open " + launch.CATALOG[app].spoken + " then open " + title]
            chosen, tail = launch.request(request)
            self.assertEqual(chosen, app)
            self.assertEqual(navigation.plan(tail, app+".exe"), ((app, key),))

    def test_nested_menu_is_terminal_and_requires_full_budget(self):
        text = "Open Highlight Cells Rules in Excel"
        routes = navigation.plan(text, "excel.exe")
        self.assertEqual(routes, (("excel", "menuhighlightcellsrules"),))
        self.assertEqual(navigation.preview_path(*routes[0]),
                         "Home → Styles → Conditional Formatting → Highlight Cells Rules")
        self.assertFalse(navigation.plan("Open Highlight Cells Rules then Insert", "excel.exe"))
        self.assertFalse(navigation.plan("Open Highlight Cells Rules then select Duplicate Values", "excel.exe"))
        self.assertFalse(navigation.plan(text, "winword.exe"))
        work = Workspace(Mock(config={"safety": {"max_batch": 3}}))
        work.pid, work.handle, work.writable, work.check = 8, 9, True, Mock()
        work.check.image_name.return_value = "EXCEL.EXE"
        with (patch("skyfall.ask.os", SimpleNamespace(name="nt")),
              patch("skyfall.navigation.navigate_many") as helper):
            self.assertEqual(work.navigate(text, boundary=(1, 9), stop=ApprovalStop()).outcome, "abstain")
            helper.assert_not_called()

    def test_route_scope_and_terminal_menu(self):
        word = navigation.plan("Open Insert then Layout then page margins in Microsoft Word", "WINWORD.EXE")
        self.assertEqual(word, (("winword", "tabinsert"), ("winword", "tablayout"), ("winword", "menumargins")))
        self.assertEqual(navigation.cost(word), 5)
        self.assertEqual(navigation.plan("Open Layout", "powerpnt.exe"), (("powerpnt", "menulayout"),))
        for text in ("Open Margins then Insert", "Open Shapes then select a circle", "Open File", "Open Paste",
                     "Open Layout then save", "Open Layout then Layout", "Show passwords", "Open Excel formulas",
                     "Open Freeze Panes", "Open Margins in Word then Home in Excel"):
            self.assertFalse(navigation.plan(text, "winword.exe"), text)
        for text in ("Open Excel then apply conditional formatting", "Open Word then save",
                     "Open Excel then open Margins", "Open Word then open Insert then print"):
            self.assertIsNone(launch.request(text))
            self.assertFalse(app_sequence.parse(text))
        self.assertFalse(app_sequence.parse("Open Margins in Word then open Search in VS Code"))
        steps = app_sequence.parse("Open Insert in Word then open Freeze Panes in Excel")
        self.assertEqual([s.app for s in steps], ["winword", "excel"])
        replay = app_sequence.replay_command(steps, [(s.routes(), False) for s in steps])
        self.assertEqual([s.routes() for s in app_sequence.parse(replay)], [s.routes() for s in steps])

    def test_ai_is_bound_to_one_app_and_cannot_choose_an_edit(self):
        query = navigation.navigation_question("Where can I change the paper orientation in Word?", "winword.exe")
        self.assertEqual(query, ("winword", "change the paper orientation"))
        model = Mock()
        for response in ("tabformulas", "menuconditionalformatting", "save", "click", "abstain"):
            model.choose.return_value = response, 1
            self.assertIsNone(navigation.select_section(model, query))
        model.choose.return_value = "menuorientation", 1
        self.assertEqual(navigation.select_section(model, query), ("winword", "menuorientation"))
        self.assertIsNone(navigation.navigation_question("Where can I enter my password in Excel?", "excel.exe"))

    def test_picked_preview_and_budget_never_dispatch(self):
        work = Workspace(Mock(config={"safety": {"max_batch": 2}}))
        work.pid, work.handle, work.writable, work.check = 8, 9, True, Mock()
        work.check.image_name.return_value = "EXCEL.EXE"
        text = "Where is conditional formatting in Excel?"
        with (patch("skyfall.ask.os", SimpleNamespace(name="nt")),
              patch("skyfall.navigation.navigate_many") as helper):
            preview = work.preview(text)
            self.assertEqual(preview.outcome, "preview")
            self.assertIn("Home → Styles → Conditional Formatting", preview.detail)
            self.assertEqual(work.navigate(text, boundary=(1, 9), stop=ApprovalStop()).outcome, "abstain")
            helper.assert_not_called()

    def test_reject_mixed_routes_and_untrusted_target_before_focus_or_dispatch(self):
        routes = (("winword", "tabinsert"),)
        owner = Mock()
        owner.image_path.return_value = "unexpected/WINWORD.EXE"
        focus = Mock()
        with (patch("skyfall.navigation.DispatchGuard", return_value=nullcontext(Mock())),
              patch("skyfall.navigation.compiled_helper") as helper,
              patch("skyfall.named_window.Desktop"),
              patch("skyfall.launch.executable", return_value=nullcontext(Path("Office16/WINWORD.EXE"))) as signed,
              patch("skyfall.target.bind", return_value=nullcontext(owner))):
            for request, error in ((routes + (("excel", "tabinsert"),), "named_changed"),
                                   (routes, "launch_untrusted")):
                with self.assertRaisesRegex(ProbeError, error):
                    navigation.navigate_many(Mock(), 2, 4, request, (3, 4), ApprovalStop(), Mock(), focus=focus)
            signed.assert_called_once()
            focus.assert_not_called()
            helper.assert_not_called()

"""Named KiCad preferences require a scoped page and a verified modal."""
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import app_sequence, editors, goal_views, named_window, navigation, routines, tree_goals, tree_navigation, voice
from skyfall.ask import Workspace
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError


class NamedPreferences(TestCase):
    def test_every_page_has_an_explicit_replayable_path(self):
        count = 0
        for app, parent in (("pcbnew", "pcb editor"), ("eeschema", "schematic editor")):
            for key, item in editors.DESTINATIONS[app].items():
                if not item.preference_path:
                    continue
                count += 1
                with self.subTest(app=app, key=key):
                    path = item.preference_path
                    goal = tree_goals.Goal(path)
                    self.assertEqual(tree_goals.request(goal.command()), goal)
                    self.assertEqual(item.path.lower().split(" → "), ["preferences", "preferences", *path])
                    if len(path) > 1:
                        self.assertEqual(path[0], parent)
                    else:
                        self.assertIn(path[0], ("hotkeys", "common"))
                    request = "Open " + item.title + " in " + editors.NAMES[app]
                    routine = routines.from_command("Editor setup", request)
                    self.assertEqual(routine.steps, ((app, False, (key,)),))
                    self.assertEqual(app_sequence.fixed_steps(routine.command()), routine.steps)
                    self.assertEqual(navigation.cost(((app, key),)), 2+len(path))
                    self.assertIs(navigation.preference_page(((app, key),)), item)
        self.assertEqual(count, 16)

    def test_purpose_speech_and_hotkey_list_stay_distinct(self):
        words = voice.vocabulary(False, ask=True, browser="named")
        for spoken, app in (("key cad p c b editor", "pcbnew"), ("key cad schematic", "eeschema")):
            for goal, key in (("colors", "prefcolors"), ("the grid spacing", "prefgrids"),
                              ("keyboard shortcuts", "prefbindings")):
                text = words[f"where can i change {goal} in {spoken}"]
                self.assertEqual(navigation.named_app(text), app)
                self.assertEqual(navigation.plan(text, app+".exe"), ((app, key),))
        self.assertEqual(navigation.plan("Open the hotkey list", "pcbnew.exe"), (("pcbnew", "hotkeys"),))
        self.assertEqual(navigation.plan("Open simulator", "eeschema.exe"), (("eeschema", "simulator"),))
        self.assertEqual(navigation.plan("Open simulator settings", "eeschema.exe"), (("eeschema", "prefsimulation"),))

    def test_terminal_page_and_no_implicit_editor(self):
        for text in ("Open grid settings in KiCad", "Open colors in KiCad", "Where can I change colors in KiCad?",
                     "Open colors in KiCad PCB Editor then open Chrome", "Open simulator settings in KiCad PCB Editor",
                     "Open toolbar settings in KiCad Schematic Editor then save", "Set colors in KiCad PCB Editor",
                     "Open colors in KiCad PCB Editor then open display options",
                     "Open settings in KiCad Schematic Editor then press OK"):
            with self.subTest(text=text):
                self.assertIsNone(navigation.named_app(text, ai=True))
                self.assertFalse(app_sequence.parse(text, ai=True))
                with self.assertRaises(ValueError):
                    app_sequence.fixed_steps(text)
        self.assertEqual(app_sequence.fixed_steps("Open KiCad PCB Editor then open color settings"),
                         (("pcbnew", True, ("prefcolors",)),))
        self.assertEqual(app_sequence.fixed_steps("Open Chrome then open grid settings in KiCad PCB Editor"),
                         (("chrome", True, ()), ("pcbnew", False, ("prefgrids",))))
        with self.assertRaises(ProbeError):
            navigation.preference_page((("pcbnew","prefcolors"), ("pcbnew","stats")))

    def test_picked_editor_previews_the_full_path(self):
        work = Workspace(Mock())
        work.check = Mock()
        work.check.image_name.return_value = "pcbnew.exe"
        with patch("skyfall.ask.os", SimpleNamespace(name="nt")):
            review = work.preview("Where are the Grids in KiCad PCB Editor?")
        self.assertEqual(review.outcome, "preview")
        self.assertIn("Preferences → Preferences → PCB Editor → Grids", review.detail)

    def test_only_relevant_pages_are_offered_to_ai(self):
        for text in ("In KiCad PCB Editor, show me where to adjust the spacing between grid lines",
                     "Where can I adjust the spacing between grid lines in KiCad PCB Editor?"):
            self.assertFalse(navigation.named_app(text))
            self.assertEqual(navigation.named_app(text, ai=True), "pcbnew")
            purpose, = goal_views.single(text, "pcbnew.exe")
            self.assertEqual(list(dict(purpose.choices)), ["prefgrids"])
            self.assertFalse(goal_views.single(text, "eeschema.exe"))
        for text in ("Where can I change schematic colors in KiCad PCB Editor?",
                     "Show me the PCB color palette in KiCad Schematic Editor",
                     "Where can I adjust grid lines in KiCad?",
                     "Where can I apply grid preferences in KiCad PCB Editor?",
                     "In KiCad PCB Editor, show me the grid presets then open Downloads in Chrome",
                     "Where can I press OK in the grid dialog in KiCad PCB Editor?"):
            with self.subTest(text=text):
                self.assertIsNone(navigation.named_app(text, ai=True))
                self.assertFalse(app_sequence.parse(text, ai=True))

    def test_no_start_or_focus_on_inadequate_budget(self):
        work = Workspace(Mock(config={"safety":{"max_batch": 3}}))
        with (patch("skyfall.ask.os", SimpleNamespace(name="nt")), patch("skyfall.launch.acquire") as acquire):
            review = work.navigate_named("Open KiCad PCB Editor then open grid settings",
                                         boundary=(7, 8), stop=ApprovalStop(), allow_start=True)
            self.assertEqual(review.outcome, "abstain")
            acquire.assert_not_called()

    def test_only_preferences_may_reuse_the_verified_popup(self):
        path = r"c:\program files\kicad\10.0\bin\pcbnew.exe"
        desktop, lease = Mock(), Mock()
        lease.image_path.return_value = path
        desktop.roots.return_value = [(44, 97, 22)]
        desktop.enabled.return_value = desktop.ready.return_value = False
        desktop.owner.side_effect = lambda hwnd, kind: 98 if kind == 6 else 0
        desktop.shown.return_value = True
        args = (desktop, "pcbnew", {path}, ApprovalStop())
        with (patch.object(named_window, "bind", return_value=nullcontext(lease)),
              patch("skyfall.preference_window.dialog", return_value=True) as modal):
            with self.assertRaisesRegex(ProbeError, "named_hidden"):
                named_window._single(*args)
            modal.assert_not_called()
            self.assertEqual(named_window._single(*args, preferences=True), (44, 98, 22))
            modal.assert_called_once_with(desktop, 97, 44, 98)
            modal.return_value = False
            with self.assertRaisesRegex(ProbeError, "named_hidden"):
                named_window._single(*args, preferences=True)
            desktop.roots.return_value.append((45, 99, 23))
            with self.assertRaisesRegex(ProbeError, "named_ambiguous"):
                named_window._single(*args, preferences=True)

    def test_wrong_image_stops_before_focus(self):
        focus, lease = Mock(), Mock()
        lease.image_path.return_value = "other/pcbnew.exe"
        page = editors.DESTINATIONS["pcbnew"]["prefgrids"]
        with (patch("skyfall.tree_navigation.os", SimpleNamespace(name="nt")),
              patch("skyfall.target.bind", return_value=nullcontext(lease)),
              patch("skyfall.named_window.Desktop"), patch("skyfall.launch.executable",
                                                          return_value=nullcontext(Path("approved/pcbnew.exe")))):
            with self.assertRaisesRegex(ProbeError, "named_changed"):
                tree_navigation.navigate_preference(Mock(), "pcbnew", page, 44, 97, (1,2), ApprovalStop(), Mock(), focus)
        focus.assert_not_called()

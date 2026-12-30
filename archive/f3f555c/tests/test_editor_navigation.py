"""Editor navigation stays inside one picked app, with specific destinations only."""
from contextlib import nullcontext
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall.ask import Workspace
from skyfall.audit import public_row
from skyfall.editors import DESTINATIONS, IMAGES
from skyfall.interruption import ApprovalStop
from skyfall.navigation import cost, navigate_many, navigation_question, plan, select_section
from skyfall.ollama import ProbeError
from skyfall.voice import grammar_frame, guide_vocabulary, vocabulary


class EditorNavigation(unittest.TestCase):
    def test_exact_editor_and_spoken_questions(self):
        for image, app in IMAGES.items():
            words = vocabulary(False, ask=True, browser=image)
            self.assertLessEqual(len(grammar_frame(words)), 72*1024 + 4)
            for key, entry in DESTINATIONS[app].items():
                expected = ((app, key),)
                phrase = words["open " + entry.title.lower().replace("3d", "three d")]
                self.assertEqual(plan(phrase, image.upper()), expected)
                self.assertEqual(cost(expected), entry.cost)
        questions = guide_vocabulary()
        for words, image, expected in [
            ("where are the keyboard shortcuts in visual studio code", "code", "bindings"),
            ("where are the board statistics in key cad", "pcbnew", "stats"),
            ("where is the electrical rules checker in key cad schematic", "eeschema", "erc"),
        ]:
            self.assertEqual(plan(questions[words], image+".exe"), ((image, expected),))

    def test_code_settings_categories_reserve_each_level_and_stop_at_settings(self):
        route = plan("Open Search then Font Settings", "code.exe")
        self.assertEqual(route, (("code", "find"), ("code", "codefont")))
        self.assertEqual(cost(route), 6)
        for phrase in ("Set editor font size to 22", "Open Font Settings then Output",
                       "Turn on format on save", "Open Font Settings in Chrome",
                       "Open Font Settings then change font size"):
            self.assertFalse(plan(phrase, "code.exe"), phrase)

    def test_code_fields_reserve_one_scroll_and_do_not_allow_writes(self):
        for field, key, parent in (("Font Size", "codefontsize", "Font"),
                                   ("Auto Save Delay", "codedelay", "Files"),
                                   ("Format On Save Mode", "codefmtmode", "Formatting")):
            route = plan(f"Open {field} in VS Code", "Code.exe")
            self.assertEqual(route, (("code", key),))
            self.assertEqual(cost(route), 1 + cost(plan(f"Open {parent} Settings", "Code.exe")))
            for command in (f"Set {field} to 22", f"Open {field} then Output", f"Enable {field}",
                            f"Open {field} in Chrome", f"Open {field} and change it"):
                self.assertFalse(plan(command, "Code.exe"), command)

    def test_verified_fields_can_continue_only_to_other_fields(self):
        for text, expected in (("Editor Font Size then Font Family", 7),
                               ("Editor Font Size then Auto Save Delay", 8),
                               ("Format On Save then Format On Paste then Format On Type", 8),
                               ("Search then Editor Font Size then Auto Save Delay", 9)):
            routes = plan("Open "+text, "Code.exe")
            self.assertEqual(len(routes), 1 + text.count(" then "))
            self.assertEqual(cost(routes), expected)
        for end in ("Editor Font Size", "Terminal", "Font Settings", "change font size",
                    "Auto Save in Chrome", "Auto Save then Output"):
            self.assertFalse(plan("Open Editor Font Size then "+end, "Code.exe"))

    def test_known_actions_and_no_ambiguous_scope(self):
        self.assertEqual(plan("Please open VS Code settings", "Code.exe"), (("code", "codeprefs"),))
        self.assertEqual(plan("Where is the DRC in KiCad?", "pcbnew.exe"), (("pcbnew", "drc"),))
        self.assertEqual(plan("Open ERC", "eeschema.exe"), (("eeschema", "erc"),))
        for text in ("open settings in Chrome", "open settings in KiCad", "open VS Code settings in VS Code",
                     "open a terminal", "Open Search then run a task", "Show me how to open extensions",
                     "open extensions then install one", "DO NOT open settings", "Open Settings\n",
                     "Open Command Palette then Output", "open explorer then explorer",
                     "Open Search then Extensions in Edge", "Open output then delete all files",
                     "Open search then source control then explorer then extensions then problems"):
            self.assertEqual(plan(text, "Code.exe"), (), text)
        for text in ("run DRC", "Where is the ERC?", "Open the schematic editor",
                     "Open board statistics then preferences", "Edit board setup"):
            self.assertEqual(plan(text, "pcbnew.exe"), ())
        self.assertFalse(plan("Open preferences", "code - insiders.exe"))
        self.assertFalse(plan("Open board statistics", "eeschema.exe"))

    def test_ai_can_only_choose_a_view(self):
        router = Mock()
        query = navigation_question("Where can I see compiler errors in VS Code?", "code.exe")
        self.assertEqual(query, ("code", "see compiler errors"))
        router.choose.return_value = ("problems", 42)
        self.assertEqual(select_section(router, query), ("code", "problems"))
        for answer in ("terminal", "board", "open file", "delete", "abstain", "tasks", "codefontsize", "codedelay"):
            router.choose.return_value = (answer, 42)
            self.assertIsNone(select_section(router, query))
        for text in ("where can i check passwords in vs code", "where can i execute a command in vs code",
                     "where can i see errors in KiCad", "where can I open files then run tasks in vscode",
                     "where do i save my work in vscode", "where do i view 1234 in vscode"):
            self.assertIsNone(navigation_question(text, "code.exe"))

    def test_native_batch_rechecks_each_step(self):
        routes = plan("Open Search then Explorer then Keyboard Shortcuts", "code.exe")
        self.assertEqual(cost(routes), 5)
        guard, run = Mock(), Mock()
        guard.signal.key = "c"*32
        with (patch("skyfall.navigation.DispatchGuard", return_value=nullcontext(guard)),
              patch("skyfall.navigation.compiled_helper", return_value=nullcontext("editor.exe")) as compiler,
              patch("skyfall.navigation.nav_process") as proc):
            proc.run.side_effect = [SimpleNamespace(returncode=0, stdout=b"opened\n"),
                                    SimpleNamespace(returncode=1, stdout=b"changed\n")]
            self.assertEqual(navigate_many(run, 2, 4, routes, (3, 4), ApprovalStop(), Mock()), ["opened", "changed"])
            compiler.assert_called_once_with(run, "EditorNav")
            self.assertEqual(proc.run.call_count, 2)
            self.assertEqual(proc.run.call_args.args[0], ["editor.exe", "2", "4", "code", "explorer", "c"*32, "find"])
            self.assertEqual(public_row(run.emit.call_args.args[0]),
                             dict(event="editor_navigation", status="incomplete"))

    def test_workspace_requires_fresh_grant_and_budget(self):
        work = Workspace(Mock(config={"safety": {"max_batch": 2}}))
        work.check = Mock()
        work.check.image_name.return_value = "Code.exe"
        work.pid, work.handle = 8, 9
        with (patch("skyfall.ask.os", SimpleNamespace(name="nt")), patch("skyfall.navigation.navigate_many") as helper):
            with self.assertRaisesRegex(ProbeError, "tabs_window"):
                work.navigate("Open search", boundary=(1, 9), stop=ApprovalStop())
            work.writable = True
            self.assertEqual(work.navigate("Open keyboard shortcuts", boundary=(1, 9),
                                           stop=ApprovalStop()).outcome, "abstain")
            self.assertEqual(work.preview("Open Search then Explorer").outcome, "preview")
            helper.assert_not_called()

    def test_panels_can_precede_other_verified_views(self):
        self.assertEqual(plan("Open Problems then Output then Search then Settings in VS Code", "code.exe"),
                         (("code","problems"), ("code","output"), ("code","find"), ("code","codeprefs")))
        for text in ("Open Problems then Output then Problems", "Open Output then Settings then Search",
                     "Open Problems then Run", "Open Output then New Terminal"):
            self.assertFalse(plan(text, "code.exe"), text)

    def test_docking_requires_spare_action_and_cannot_be_repeated(self):
        guard, run = Mock(), Mock()
        guard.signal.key = "d"*32
        with (patch("skyfall.navigation.DispatchGuard", return_value=nullcontext(guard)),
              patch("skyfall.navigation.compiled_helper", return_value=nullcontext("editor.exe")),
              patch("skyfall.navigation.nav_process") as proc):
            proc.run.return_value = SimpleNamespace(returncode=0, stdout=b"opened-docked")
            routes = plan("Open Search then Explorer", "code.exe")
            def send(spare):
                return navigate_many(run, 2, 4, routes, (3, 4), ApprovalStop(), Mock(), spare=spare)
            self.assertEqual(send(0), ["unavailable"])
            self.assertEqual(send(1), ["opened", "unavailable"])
            self.assertEqual(proc.run.call_args.args[0][6:], ["find"])
            self.assertEqual(send(3), ["opened", "unavailable"])

    def test_view_recovery_spends_only_extra_actions_and_does_not_retry(self):
        routes = plan("Open Search then Explorer then Extensions then Output", "code.exe")
        guard, run = Mock(), Mock()
        guard.signal.key = "d"*32
        def reply(status):
            return SimpleNamespace(returncode=0, stdout=status.encode("ascii"))
        with (patch("skyfall.navigation.DispatchGuard", return_value=nullcontext(guard)),
              patch("skyfall.navigation.compiled_helper", return_value=nullcontext("editor.exe")),
              patch("skyfall.navigation.nav_process") as proc):
            def send(spare):
                return navigate_many(run, 2, 4, routes, (3, 4), ApprovalStop(), Mock(), spare=spare)
            proc.run.side_effect = list(map(reply, ("opened", "opened-menu", "budget")))
            self.assertEqual(send(1), ["opened", "opened", "budget"])
            self.assertEqual([c.args[0][6:] for c in proc.run.call_args_list],
                             [["allow-view"], ["find", "allow-view"], ["explorer"]])
            events = [c.args[0] for c in run.emit.call_args_list]
            self.assertEqual([row.get("via") for row in events], [None,"view",None])
            self.assertEqual(public_row(events[1]), {"event":"editor_navigation","status":"verified"})
            for spare, state, expected in [(0, "opened-menu", "unavailable"), (True, "opened-menu", "unavailable"),
                                           (2, "verify", "verify"), (3, "changed", "changed")]:
                proc.run.reset_mock()
                proc.run.side_effect = [reply(state)]
                self.assertEqual(send(spare), [expected])
                proc.run.assert_called_once()
            proc.run.reset_mock()
            proc.run.side_effect = list(map(reply, ("present", "opened", "opened", "opened")))
            self.assertEqual(send(3), ["present", "opened", "opened", "opened"])
            self.assertNotIn("allow-view", proc.run.call_args.args[0])

    def test_overflow_charges_each_additional_level_and_reserves_other_views(self):
        routes = plan("Open Search then Problems then Output then Explorer", "code.exe")
        guard, run = Mock(), Mock()
        guard.signal.key = "d"*32
        def answer(state, code=0):
            return SimpleNamespace(returncode=code, stdout=state.encode("ascii"))
        with (patch("skyfall.navigation.DispatchGuard", return_value=nullcontext(guard)),
              patch("skyfall.navigation.compiled_helper", return_value=nullcontext("editor.exe")),
              patch("skyfall.navigation.nav_process") as proc):
            def send(spare):
                return navigate_many(run, 2, 4, routes, (3, 4), ApprovalStop(), Mock(), spare=spare)
            proc.run.side_effect = [answer("opened-overflow"), answer("opened-overflow"),
                                    answer("present"), answer("budget")]
            self.assertEqual(send(3), ["opened","opened","present","budget"])
            self.assertEqual([c.args[0][6:] for c in proc.run.call_args_list],
                             [["allow-overflow"], ["find", "allow-overflow"], ["problems"], ["output"]])
            events = [c.args[0] for c in run.emit.call_args_list]
            self.assertEqual([r.get("via") for r in events], ["overflow","overflow",None,None])
            self.assertEqual(public_row(events[0]), {"event":"editor_navigation","status":"verified"})
            for spare, code in ((0,0), (1,0), (True,0), (3,1)):
                proc.run.reset_mock()
                proc.run.side_effect = [answer("opened-overflow", code)]
                self.assertEqual(send(spare), ["unavailable"])
                proc.run.assert_called_once()

    def test_overflow_grant_is_only_for_vs_code(self):
        guard, run = Mock(), Mock()
        guard.signal.key = "e"*32
        notice = Mock(key="f"*32)
        notice.is_set.return_value = False
        with (patch("skyfall.navigation.DispatchGuard", return_value=nullcontext(guard)),
              patch("skyfall.navigation.DispatchNotice", return_value=notice),
              patch("skyfall.interruption.input_reader", return_value=lambda: (3, 4)),
              patch("skyfall.interruption.StopSignal", return_value=guard.signal),
              patch("skyfall.navigation.compiled_helper", return_value=nullcontext("test.exe")),
              patch("skyfall.navigation.nav_process") as proc):
            proc.run.return_value = SimpleNamespace(returncode=0, stdout=b"opened-overflow")
            for route in (("pcbnew","board"),("chrome","tasks")):
                result = navigate_many(run, 2, 4, (route,), (3,4), ApprovalStop(), Mock(), spare=4)
                self.assertEqual(result, ["unavailable"])
                self.assertEqual(proc.run.call_args.args[0][6:], [])

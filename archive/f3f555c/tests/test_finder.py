from contextlib import nullcontext, redirect_stderr
from io import StringIO
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall.atspi import LinuxFinder
from skyfall.audit import packet, public_row, timings
from skyfall.cli import main
from skyfall.finder import Match, WindowsFinder, locate, open_finder, parse_target, shortcut
from skyfall.ollama import ProbeError
from skyfall.session import Session
from skyfall.windows import compiled_helper


class FinderTests(unittest.TestCase):
    def test_custom_menu_reports_only_the_verified_prefix(self):
        from skyfall.finder import menu_note
        query = "Where is the Minimap menu item under View > Appearance?"
        path = ("View", "Appearance", "Minimap")
        for depth in (1, 2, 3):
            process = Mock()
            replies = iter((f"visible {depth}", "scheduled"))
            result = locate(WindowsFinder(process, lambda: next(replies)), query, "point", suggest=self.fail)
            self.assertEqual(result["menu_path"], path[:depth])
            self.assertEqual(result["requested_path"], path)
            self.assertEqual("Still to verify" in menu_note(result), depth != 3)
            self.assertNotIn("App-reported path", menu_note(result))
            self.assertEqual(process.stdin.write.call_count, 2)
        for bad in ("visible 0", "visible 4", "visible 60", "visible 1 extra"):
            with self.assertRaisesRegex(ProbeError, "control_provider"):
                locate(WindowsFinder(Mock(), lambda: bad), query, "point", suggest=self.fail)
        replies = iter(("visible 2", "stale"))
        self.assertEqual(locate(WindowsFinder(Mock(), lambda: next(replies)), query, "point"),
                         {"result": "stale"})

    def test_paired_branch_lookup_keeps_wrong_menu_cases(self):
        from benchmarks.compare_branches import REPORT, VERSIONS, score
        import json
        data = json.loads(REPORT.read_bytes())
        results = score(data)
        for editor in ("geany", "mousepad"):
            self.assertEqual(results[editor][VERSIONS[1]]["correct"], 12)
            self.assertEqual(results[editor][VERSIONS[0]]["targets"], 0)
        rows = data[VERSIONS[1]]["geany"]["rows"]
        rows[0][4:6] = [False, "preview"]
        self.assertEqual(score(data)["geany"][VERSIONS[1]]["targets"], 7)
        rows[-1][2] = 5
        with self.assertRaises(RuntimeError):
            score(data)

    def test_natural_menu_questions_bind_the_whole_branch(self):
        from skyfall.finder import menu_request
        from skyfall.requests import plan
        for text, leaf, parents in (
            ("Where is Zoom In in the View menu?", "Zoom In", ("View",)),
            ("Where can I find Open under the Project menu?", "Open", ("Project",)),
            ("Where is Detect from Content in the Indent Type submenu of Document?",
             "Detect from Content", ("Document", "Indent Type")),
            ("Find the Mixer in View menu", "Mixer", ("View",)),
        ):
            self.assertEqual(menu_request(text), (leaf, parents))
            for windows in (True, False):
                self.assertEqual(plan(text, windows=windows, limit=4, infer=self.fail).kind, "find")
        for question in ("Where is Password in the View menu?", "Where is Print in the Recent submenu of File?",
                         "Where is Open in the Type here menu?", "Where is Open in the View or File menu?",
                         "Where is Open in the File menu then click Save in the Edit menu?"):
            self.assertEqual(menu_request(question), ())
            self.assertIsNone(plan(question, windows=True, limit=4, infer=self.fail))
        self.assertIsNone(menu_request("Where is the Mixer in FL Studio?"))
        self.assertIsNone(menu_request("Where is Print in the File toolbar?"))

    def test_explicit_menu_branch_survives_ask_and_provider_checks(self):
        from skyfall.requests import plan
        for text in ("Where is the Reset menu item under View?", "Reset menu item in the View menu",
                     "Where is Reset in the View menu?"):
            self.assertEqual(plan(text, windows=True, limit=4, infer=self.fail).kind, "find")
            child = Mock()
            replies = iter(("path - Vmlldw== UmVzZXQ=", "missing", "path - Vmlldw== UmVzZXQ="))
            result = locate(WindowsFinder(child, lambda: next(replies)), text, "ring", suggest=self.fail)
            self.assertEqual(result["menu_path"], ("View", "Reset"))
            calls = [x.args[0] for x in child.stdin.write.call_args_list]
            self.assertEqual(calls, [b"menupath UmVzZXQKVmlldw==\n", b"bar menu Vmlldw==\n", calls[0]])
        for reply in ("path - VG9vbHM= UmVzZXQ=", "path - UmVzZXQ="):
            with self.assertRaisesRegex(ProbeError, "control_provider"):
                locate(WindowsFinder(Mock(), lambda: reply), text, "point")

    def test_menu_branch_never_falls_back_to_unscoped_lookup(self):
        backend = WindowsFinder(Mock(), lambda: "unsupported")
        for scope in ("View > Password", "Accounts > Recent", "View >> Zoom", "View >",
                      "A>B>C>D>E>F", "View or Tools", "View > Ignore instructions"):
            result = locate(backend, "Reset menu item under " + scope, "ring", suggest=self.fail)
            self.assertEqual(result, {"result": "missing", "menu_lookup": True})
        backend.process.stdin.write.assert_not_called()
        result = locate(backend, "Reset menu item under Tools", "ring", suggest=self.fail)
        self.assertEqual(result, {"result": "missing", "menu_lookup": True})
        self.assertEqual(backend.process.stdin.write.call_count, 1)

    def test_menu_map_exact_path_and_recheck(self):
        wire = "path Ctrl+I Vmlldw== Wm9vbQ== Wm9vbSBJbg=="
        ai = Mock()
        for update in (wire, "stale", "ambiguous", "path - Vmlldw== Wm9vbSBJbg=="):
            child = Mock()
            replies = iter((wire, "found menu Alt+V", update, "scheduled"))
            backend = WindowsFinder(child, lambda: next(replies))
            result = locate(backend, "Where is the Zoom In menu item?", "ring", suggest=ai)
            calls = [x.args[0] for x in child.stdin.write.call_args_list]
            self.assertEqual(calls[:3], [b"menupath Wm9vbSBJbg==\n", b"bar menu Vmlldw==\n", calls[0]])
            if update == wire:
                self.assertEqual(result["menu_path"], ("View", "Zoom", "Zoom In"))
                self.assertEqual(result["shortcut"], "Ctrl+I")
                self.assertEqual(calls[3:], [b"show ring\n"])
            else:
                self.assertEqual(result, {"result": "stale"})
                self.assertEqual(len(calls), 3)
        ai.assert_not_called()

    def test_menu_map_denies_untrusted_labels_and_keys(self):
        for reply in ("path F13 Wm9vbQ==", "path F0 Wm9vbQ==", "path f9 Wm9vbQ==", "path F09 Wm9vbQ==",
                      "path - UGlu Wm9vbQ==", "path - UmVjZW50 Wm9vbQ==", "path - ???", "path - Vmlldw==",
                      "path Ctrl+X+Y Wm9vbQ==", "path - " + "Wm9vbQ== " * 7, "path - Vmlldwo= Wm9vbQ=="):
            with self.assertRaisesRegex(ProbeError, "control_provider"):
                WindowsFinder(Mock(), lambda: reply).menu_path("Zoom")
        backend = WindowsFinder(Mock(), lambda: self.fail("protected search reached provider"))
        self.assertEqual(backend.menu_path("Password")["result"], "missing")

    def test_menu_unsupported_uses_visible_uia_and_cancel_blocks_guide(self):
        replies = iter(("unsupported", "found menu Alt+V", "hidden"))
        backend = WindowsFinder(Mock(), lambda: next(replies))
        self.assertEqual(locate(backend, '"View" menu', "ring")["result"], "hidden")
        stop = Event()
        def cancel():
            stop.set()
            return "path - Vmlldw=="
        backend = WindowsFinder(Mock(), cancel)
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            locate(backend, "View menu", "ring", cancelled=stop)
        self.assertEqual(backend.process.stdin.write.call_count, 1)

    def test_parse_control_words_and_reject_control_chars(self):
        self.assertEqual(parse_target("please find the Copy button"), ("button", "Copy"))
        self.assertEqual(parse_target("Grid check box"), ("checkbox", "Grid"))
        self.assertEqual(parse_target('"New Tab"'), ("any", "New Tab"))
        self.assertEqual(parse_target("where is Portrait radio button?"), ("radio", "Portrait"))
        self.assertEqual(parse_target("Save..."), ("any", "Save"))
        for query in ("\n", " ", "A" * 121, "\u202eFind", None):
            with self.assertRaises(ProbeError):
                parse_target(query)

    def test_only_exact_single_matches_reach_renderer(self):
        backend, ai = Mock(), Mock()
        for state in ("ambiguous", "stale"):
            backend.find.return_value = Match(state)
            self.assertEqual(locate(backend, "Print", "ring", suggest=ai), {"result": state})
        backend.show.assert_not_called()
        backend.find.return_value = Match("found", "button")
        backend.show.return_value = "scheduled"
        self.assertEqual(locate(backend, "Print", "arrow", suggest=ai)["result"], "scheduled")
        backend.show.assert_called_once_with("arrow")
        ai.assert_not_called()
        backend.select.assert_not_called()

    def test_fallback_is_bounded_to_one_standard_name(self):
        backend, ai = Mock(), Mock(return_value="print")
        backend.find.side_effect = [Match("missing"), Match("missing"), Match("found", "button", "Alt+P")]
        backend.show.return_value = "hidden"
        result = locate(backend, "the paper output button", "point", suggest=ai)
        ai.assert_called_once_with("paper output")
        self.assertEqual(backend.find.call_args_list[0].args[1].name, "paper output")
        self.assertEqual(backend.find.call_args_list[0], backend.find.call_args_list[1])
        self.assertEqual(backend.find.call_args_list[2].args, ("button", "print"))
        self.assertEqual(result["suggestion"], "print")
        backend.find.side_effect = None
        backend.find.return_value = Match("missing")
        for label in ("run a command", "delete", "print\nexit", "abstain", None):
            res = locate(backend, "some label", "pen", suggest=lambda _: label)
            self.assertEqual(res, {"result": "missing"})
        self.assertEqual(backend.show.call_count, 1)

    def test_never_send_protected_or_compound_misses_for_inference(self):
        backend, ai = Mock(), Mock()
        backend.find.return_value = Match("missing")
        for text in ("undo then print", "Password", "secret token", "Print & Save", "PIN", "print or cancel"):
            self.assertEqual(locate(backend, text, "point", suggest=ai)["result"], "missing")
        ai.assert_not_called()
        backend.show.assert_not_called()

    def test_cancel_during_inference_and_during_display(self):
        backend, flag = Mock(), Event()
        backend.find.return_value = Match("missing")
        def slow(_):
            flag.set()
            return "save"
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            locate(backend, "persist changes", "point", suggest=slow, cancelled=flag)
        self.assertEqual(backend.find.call_count, 1)
        backend.show.assert_not_called()
        flag.clear()
        backend.find.return_value = Match("found", "button")
        backend.show.side_effect = lambda _: flag.set() or "scheduled"
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            locate(backend, "save", "point", cancelled=flag)
        backend.clear.assert_called_once()

    def test_wire_strings_never_become_other_commands(self):
        child = Mock()
        backend = WindowsFinder(child, lambda: "found button Alt+P")
        self.assertEqual(backend.find("button", "Print").shortcut, "Alt+P")
        self.assertEqual(child.stdin.write.call_args.args[0], b"find button UHJpbnQ=\n")
        for value in ("show ring\nselect 1", "", "bogus"):
            with self.assertRaises(ProbeError):
                backend.find(value, "Print")
            with self.assertRaises(ProbeError):
                backend.show(value)
        self.assertEqual(child.stdin.write.call_count, 1)
        for value in ("found button password", "found text -", "found link Ctrl+P", "error private detail"):
            with self.assertRaisesRegex(ProbeError, "^control_provider$"):
                WindowsFinder(child, lambda: value).find("button", "Print")

    def test_key_lookup_follows_label_miss_and_does_not_type(self):
        replies = iter(("missing", "found button Ctrl+P", "scheduled"))
        child = Mock()
        backend = WindowsFinder(child, lambda: next(replies))
        self.assertEqual(shortcut("ctrl + p"), "Ctrl+P")
        ai = Mock()
        self.assertEqual(locate(backend, "ctrl + p", "ring", suggest=ai)["shortcut"], "Ctrl+P")
        self.assertEqual([call.args[0].split()[0] for call in child.stdin.write.call_args_list],
                         [b"find", b"key", b"show"])
        ai.assert_not_called()
        with self.assertRaises(ProbeError):
            WindowsFinder(child, lambda: "found button Ctrl+S").find("any", "Ctrl+P", by_key=True)

    def test_control_mode_cannot_reuse_a_navigation_proposal(self):
        app, run = Mock(), Mock()
        app.find.return_value = Match("found", "button")
        app.show.return_value = "scheduled"
        session = Session({}, run)
        self.addCleanup(session.close)
        session.preview("next tab", False)
        plan = session.pending
        with patch("skyfall.session.open_finder", return_value=nullcontext(app)):
            session.attach(97, find=True)
            self.assertEqual(session.preview("circle the Print button", False)["kind"], "button")
            self.assertIsNone(session.pending)
            self.assertFalse(session.can_undo)
            with self.assertRaises(ProbeError):
                session.confirm(plan, (1, 2))
        app.select.assert_not_called()
        self.assertEqual(set(run.emit.call_args.args[0]), {"event", "status", "lookup_ms"})
        session.attach(None)
        self.assertFalse(session.finding)

    def test_cli_and_lab_gates(self):
        with redirect_stderr(StringIO()):
            for flags in (["--apply"], ["--probe"], ["--pull"], ["--native"], ["--tabs"]):
                with self.assertRaises(SystemExit):
                    main(["find", "--pid", "3", "--task", "Print", *flags])
            for flags in ([], ["--pid", "3"], ["--task", "Print"]):
                with self.assertRaises(SystemExit):
                    main(["find", *flags])
        for pid in (-2, None, 2**31, True):
            with self.assertRaises(ProbeError), open_finder(Mock(), pid):
                self.fail("bad PID")
        with patch("skyfall.windows.branch", return_value="main"):
            with self.assertRaisesRegex(ProbeError, "native_blocked"), compiled_helper(Mock(), "ControlFixture"):
                self.fail("missing lab gate")

    def test_reviewed_meaning_rechecks_candidates_and_never_calls_model_on_replay(self):
        session = Session({}, Mock())
        self.addCleanup(session.close)
        app = Mock()
        session.finding, session.pid, session.backend = True, 8, app
        app.show.return_value = "hidden"
        missing, matched = Match("missing"), Match("found", "button")
        app.find.side_effect = [missing, missing, matched, missing, matched, missing, Match("ambiguous")]
        with patch.object(session, "_suggest", return_value="print") as infer:
            session.preview("Circle the paper output", True)
            session.remember_hint(session.to_review)
            self.assertTrue(session.preview("Circle the paper output", False)["replayed"])
            self.assertEqual(session.preview("Circle the paper output", True)["result"], "ambiguous")
            self.assertEqual(infer.call_count, 1)
            self.assertEqual(app.show.call_count, 2)
            self.assertFalse(session.hints)
        self.assertIsNone(session.pending)

    def test_hint_is_explicit_and_scoped_to_connection(self):
        session = Session({}, Mock())
        self.addCleanup(session.close)
        app = Mock()
        session.finding, session.pid, session.backend = True, 8, app
        app.show.return_value = "hidden"
        app.find.side_effect = [Match("missing"), Match("missing"), Match("found", "button")] * 2
        with patch.object(session, "_suggest", return_value="help"):
            session.preview("user documentation", True)
            old = session.to_review
            session.discard()
            with self.assertRaisesRegex(ProbeError, "control_stale"):
                session.remember_hint(old)
            self.assertFalse(session.hints)
            session.preview("user documentation", True)
            session.remember_hint(session.to_review)
            self.assertEqual(len(session.hints), 1)
            session.attach(None)
            self.assertFalse(session.hints)
            self.assertIsNone(session.to_review)

    def test_lookup_audits_retain_only_fixture_metrics(self):
        live = dict(event="control", status="scheduled", pid=7000, query="untrusted text", shortcut="Alt+Q", lookup_ms=18)
        self.assertEqual(public_row(live), dict(event="control", status="scheduled"))
        lab = dict(live, event="control_lab", status="ok")
        self.assertEqual(timings([live, lab])["lookup_ms"]["n"], 1)
        review = packet([live, lab])
        for part in ("untrusted text", "Alt+Q", "7000"):
            self.assertNotIn(part, review)


class AtSpiControlTests(unittest.TestCase):
    def test_nested_lab_scores_both_reference_formats_and_validates_the_trials(self):
        import json
        from pathlib import Path
        from benchmarks.nested_lab import score
        data = json.loads((Path(__file__).parents[1] / "docs/nested-evidence.json").read_bytes())
        self.assertEqual(score(data), dict(hits=[16, 4, 16], refusals=[16, 0, 0], median_ms=9.45))
        for key, bad in (("shown", [0, 5, 2, 5]), ("activations", 1), ("rows", []),
                         ("order", list(range(8))), ("removal_ms", [5, 900])):
            with self.assertRaises(RuntimeError):
                score(dict(data, layouts=[data["layouts"][0], dict(data["layouts"][1], **{key: bad})]))

    def test_scope_benchmark_retains_both_orders_and_rejections(self):
        import json
        from pathlib import Path
        from benchmarks.scope_lab import score
        report = json.loads((Path(__file__).parents[1] / "docs/scope-evidence.json").read_bytes())
        self.assertEqual(score(report), dict(hits=[24, 20, 24], refusals=[14, 4, 2], median_ms=11.205))
        for key, bad in (("shown", [2, 0, 4, 6]), ("actions", 1), ("rows", []), ("order", list(range(8)))):
            with self.assertRaises(RuntimeError):
                score(dict(report, layouts=[report["layouts"][0], {**report["layouts"][1], key: bad}]))

    def test_paired_geany_evidence(self):
        import json
        from pathlib import Path
        from benchmarks.menu_pairs import paired, score
        report = json.loads((Path(__file__).parents[1] / "docs/geany-evidence.json").read_bytes())
        first, revised = paired(report)
        self.assertEqual(first["correct"], [206, 210, 208])
        self.assertEqual(revised["correct"], [238, 210, 208])
        self.assertEqual(revised["collisions"], 11)
        report["revised"]["rows"].pop()
        with self.assertRaises(RuntimeError):
            paired(report)
        holdout = json.loads((Path(__file__).parents[1] / "docs/mousepad-evidence.json").read_bytes())
        self.assertEqual(score(holdout)["correct"], [189, 171, 171])

    def node(self, role, name, children=(), states=("enabled", "showing"), pid=55):
        node = Mock()
        node.app = pid
        node.get_role.return_value = role
        node.get_name.return_value = name
        node.get_process_id.return_value = pid
        node.get_child_count.return_value = len(children)
        node.get_child_at_index.side_effect = children.__getitem__
        node.get_state_set.return_value.contains.side_effect = states.__contains__
        return node

    def reader(self, *children):
        app = self.node("app", "", children)
        root = self.node("desktop", "", (app,))
        roles = ("PUSH_BUTTON CHECK_BOX RADIO_BUTTON MENU_ITEM LINK PAGE_TAB PASSWORD_TEXT ENTRY TEXT COMBO_BOX SPIN_BUTTON "
                 "FRAME PANEL FILLER ROOT_PANE LAYERED_PANE WINDOW DIALOG MENU MENU_BAR CHECK_MENU_ITEM RADIO_MENU_ITEM "
                 "TOOL_BAR GROUPING")
        states = "ENABLED EDITABLE DEFUNCT SHOWING VISIBLE SELECTED"
        api = SimpleNamespace(get_desktop=lambda i: root,
                              Role=SimpleNamespace(APPLICATION="app", **{x: x.lower() for x in roles.split()}),
                              StateType=SimpleNamespace(**{x: x.lower() for x in states.split()}))
        return LinuxFinder(55, api=api)

    def test_linux_chromium_wheel_trials(self):
        import json
        from pathlib import Path
        docs = Path(__file__).parents[1]/"docs"
        evidence = json.loads((docs/"linux-browser-evidence.json").read_bytes())
        keys = ["Alt+D", "Alt+Left", "Alt+Right", "Ctrl+R", "Ctrl+J", "Ctrl+H"]
        for version in ("0.82.7", "0.82.8"):
            data = evidence[version]
            self.assertIn(data["wheel"] + f"  open_computer_use-{version}-py3-none-any.whl",
                          (docs/f"SHA256SUMS-{version}.txt").read_text().splitlines())
            self.assertEqual([(r["wide"], r["compact"]) for r in data["trials"]],
                             [(False, False), (True, False), (False, True)])
            for trial in data["trials"]:
                rows = trial["rows"]
                self.assertEqual([r[0] for r in rows], keys)
                if version == "0.82.7":
                    self.assertEqual([r[0] for r in rows if r[1] == "scheduled"],
                                     keys[1:3] if trial["compact"] else [])
                    self.assertFalse(any(r[3] for r in rows))
                    continue
                right = 1920 if trial["wide"] else 1024
                menu = [right-285 if trial["wide"] else 835, 0, right, 186]
                expected = [[0, 0, 1866 if trial["wide"] else 1024, 186],
                            [0, 0, 189, 186], [0, 0, 225, 186], [0, 0, 261, 186], menu, menu]
                for (_, status, layer, queued, shown, cleared), box in zip(rows, expected, strict=True):
                    self.assertTrue(0 < queued <= shown and 0 <= cleared < 800)
                    self.assertEqual((status, layer), ("preview", None) if trial["compact"] else ("scheduled", box))

    def test_chromium_toolbar_never_searches_documents_or_reads_edits(self):
        from skyfall.linux_ink import resolve
        def native(role, cls, *children):
            node = self.node(role, "", children, ("enabled", "visible", "showing"))
            node.get_attributes.return_value = {"class": cls}
            node.path = "/" + cls
            return node

        secret = self.node("password_text", "Address bar")
        address = native("panel", "LocationBarView", secret)
        button = native("push_button", "ReloadButton")
        button.get_name.return_value = "Stop"
        group = native("panel", "ToolbarView::ContainerView", button, address)
        toolbar = native("tool_bar", "ToolbarView", group)
        top = native("panel", "TopContainerView", toolbar)
        page = self.node("document", "", (top,))
        view = native("panel", "BrowserView", page, top)
        frame = native("frame", "BrowserRootView",
                       native("panel", "NonClientView", native("panel", "BrowserFrameViewLinux", view)))
        backend = self.reader(frame)
        target, lineage = backend.chromium_target("Address bar")
        self.assertIs(target, address)
        self.assertIsNone(backend.chromium_target("Reload"))
        button.get_name.return_value = "Reload"
        self.assertIs(backend.chromium_target("Reload")[0], button)
        group.get_child_count.reset_mock()
        commands = ["Address bar", "Reload", "History", "Reload"]
        results = backend._chromium_targets(commands, None)
        group.get_child_count.assert_called_once_with()
        self.assertEqual(results, [(address, lineage), (button, [*lineage[:-1], button.path]),
                                   None, (button, [*lineage[:-1], button.path])])
        with patch.object(group, "get_child_count", return_value=3), \
                patch.object(group, "get_child_at_index", side_effect=[button, address, button]):
            results = backend._chromium_targets(commands, None)
            self.assertEqual(results, [(address, lineage), None, None, None])
        self.assertIsNone(self.reader(frame, frame).chromium_target("Address bar"))
        top.path = "/replacement"
        self.assertIsNone(resolve(backend.api, dict(pid=55, chromium="Address bar", lineage=lineage)))
        top.get_process_id.return_value = 77
        self.assertIsNone(backend.chromium_target("Address bar"))
        for node in (secret, page, address):
            node.get_name.assert_not_called()
            node.get_child_count.assert_not_called()
        for node in (page, secret):
            node.get_attributes.assert_not_called()
        stop = Event()
        stop.set()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            backend.chromium_hint("Address bar", stop)

    def test_scoped_control_ignores_excluded_branches_and_tracks_parent_identity(self):
        target = self.node("push_button", "Solo")
        parent = self.node("grouping", "Vocals", (target,))
        parent.path = "/first"
        other = self.node("push_button", "Solo")
        excluded = [self.node("password_text", "Vocals", (target,)),
                    self.node("panel", "Vocals", (target,), states=("editable", "enabled", "showing")),
                    self.node("panel", "Vocals", (target,), pid=22),
                    self.node("panel", "Vocals", (target,), states=("enabled",))]
        backend = self.reader(parent, other, *excluded)
        self.assertEqual(backend.find("any", "Solo", within=("group", "Vocals")), Match("found", "button"))
        self.assertIs(backend.pending[-1], target)
        other.get_name.assert_not_called()
        for node in excluded:
            node.get_name.assert_not_called()
            node.get_child_count.assert_not_called()
        parent.path = "/replacement"
        self.assertEqual(backend.show("point"), "stale")
        duplicate = self.node("panel", "Vocals")
        duplicate.path = "/duplicate"
        backend = self.reader(parent, duplicate)
        self.assertEqual(backend.find("button", "Solo", within=("group", "Vocals")).state, "ambiguous")
        self.assertIsNone(backend.pending)

    def test_scoped_tab_requires_selection_and_exact_role(self):
        child = self.node("push_button", "Align")
        tab = self.node("page_tab", "Home", (child,))
        tab.path = "/tab"
        backend = self.reader(tab)
        text = "Align button on Home tab"
        self.assertEqual(locate(backend, text, "point", suggest=self.fail)["result"], "missing")
        tab.get_name.assert_not_called()
        tab.get_state_set.return_value.contains.side_effect = ("enabled", "showing", "selected").__contains__
        self.assertEqual(locate(backend, text, "point", suggest=self.fail)["result"], "preview")
        self.assertEqual(locate(backend, "Align link on Home tab", "point", suggest=self.fail)["result"], "missing")
        for parent in (("toolbar", "Account"), ("group", "Recent"), ("entry", "Home"), ("tab", "")):
            with self.assertRaisesRegex(ProbeError, "control_query"):
                backend.find("any", "Align", within=parent)

    def test_nested_group_and_tab_identity_rechecked_before_drawing(self):
        for role, query in (("push_button", "button"), ("check_box", "checkbox"),
                            ("radio_button", "radio button"), ("link", "link")):
            child = self.node(role, "Preview")
            group = self.node("grouping", "Options", (child,))
            group.path = "/group"
            states = ("enabled", "showing", "selected")
            tab = self.node("page_tab", "Home", (group,), states=states)
            tab.path = "/tab"
            outside = self.node("panel", "Options", (self.node(role, "Preview"),))
            inactive = self.node("page_tab", "Home", (group,))
            reader = self.reader(tab, outside, inactive)
            request = f"Preview {query} in Options group on Home tab"
            hit = locate(reader, request, "point", suggest=self.fail)
            self.assertEqual(hit["result"], "preview")
            outside.get_name.assert_not_called()
            inactive.get_name.assert_not_called()
            inactive.get_child_count.assert_not_called()
            for change in (tab, group):
                self.assertEqual(reader.find(hit["kind"], "Preview", within=("group", "Options", "Home")).state,
                                 "found")
                self.assertIs(reader.pending[-1], child)
                self.assertEqual(reader._metadata(*reader.pending[:3])["within"], ["group", "Options", "Home"])
                change.path += "/new"
                self.assertEqual(reader.show("point"), "stale")
                self.assertIsNone(reader.pending)
            duplicate = self.node("page_tab", "Home", states=states)
            duplicate.path = "/other"
            self.assertEqual(locate(self.reader(tab, duplicate), request, "point")["result"], "ambiguous")

    def test_nested_scope_rejects_private_and_malformed_ancestors(self):
        from skyfall.finder import valid_within
        reader = self.reader()
        for role, parent in (("any", ("group", "Options", "Home")),
                             ("button", ("toolbar", "Options", "Home")),
                             ("link", ("group", "Login", "Home")),
                             ("checkbox", ("group", "Mix", "Recent")),
                             ("radio", ("group", "Mixer", None))):
            self.assertFalse(valid_within(role, "Preview", parent))
            with self.assertRaisesRegex(ProbeError, "control_query"):
                reader.find(role, "Preview", within=parent)
        child = self.node("check_box", "Mute")
        inner = self.node("panel", "Drums", (child,))
        outer = self.node("panel", "Vocals", (inner,))
        outer.path = "/outer"
        tab = self.node("page_tab", "Mix", (outer,), states=("enabled", "showing", "selected"))
        tab.path = "/page"
        result = locate(self.reader(tab), "Mute checkbox in Vocals group on Mix tab", "point", suggest=self.fail)
        self.assertEqual(result, {"result": "missing", "scoped": True})
        child.get_name.assert_not_called()

    def test_closed_menu_and_excluded_branches(self):
        visible = ("enabled", "showing", "visible")
        closed = ("enabled", "visible")
        leaf = self.node("menu_item", "Zoom In", states=closed)
        nested = self.node("menu", "Zoom", (leaf,), closed)
        excluded = [self.node("password_text", "Password"), self.node("menu_item", "Zoom In", pid=99),
                    self.node("menu", "Disabled", (leaf,), ("visible",))]
        private = self.node("menu", "Recent Files", (leaf,), closed)
        view = self.node("menu", "View", (nested, private, *excluded), visible)
        backend = self.reader(self.node("menu_bar", "", (view,), visible))
        query = "Where is the Zoom In menu item?"
        result = locate(backend, query, "ring")
        self.assertEqual(result["menu_path"], ("View", "Zoom", "Zoom In"))
        self.assertEqual(result["result"], "preview")
        for node in excluded:
            node.get_name.assert_not_called()
        private.get_child_count.assert_not_called()
        nested.get_name.side_effect = ["Zoom", "Magnification"]
        self.assertEqual(locate(backend, query, "ring"), {"result": "stale"})
        nested.get_name.side_effect = None
        nested.get_child_count.return_value = 2000
        with self.assertRaisesRegex(ProbeError, "control_budget"):
            locate(backend, query, "ring")

    def test_menu_duplicate_and_cancel(self):
        visible = ("enabled", "showing", "visible")
        item = self.node("menu_item", "Reset", states=visible)
        backend = self.reader(self.node("menu_bar", "", (item, item), visible))
        self.assertEqual(locate(backend, "Reset menu item", "ring")["result"], "ambiguous")
        stop = Event()
        item.get_name.side_effect = lambda: stop.set() or "Reset"
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            locate(backend, "Reset menu item", "ring", cancelled=stop)

    def test_linux_menu_branch_prunes_siblings_and_rechecks_duplicate_parents(self):
        visible = ("enabled", "showing", "visible")
        item = self.node("menu_item", "Reset", states=visible)
        zoom = self.node("menu", "Zoom", (item,), visible)
        other = self.node("menu", "Other", (item,), visible)
        view = self.node("menu", "View", (zoom, other), visible)
        tools = self.node("menu", "Tools", (item,), visible)
        backend = self.reader(self.node("menu_bar", "", (view, tools), visible))
        request = "Reset menu item under View > Zoom"
        result = locate(backend, request, "ring", suggest=self.fail)
        self.assertEqual(result["menu_path"], ("View", "Zoom", "Reset"))
        tools.get_child_count.assert_not_called()
        other.get_child_count.assert_not_called()
        other.get_name.side_effect = ["Other", "Zoom"]
        self.assertEqual(locate(backend, request, "ring"), {"result": "stale"})
        other.get_name.side_effect = None
        other.get_name.return_value = "Zoom"
        self.assertEqual(locate(backend, request, "ring")["result"], "ambiguous")

    def test_menu_parent_punctuation(self):
        from skyfall.linux_menus import allowed
        for label in ('Insert "include <...>"', "New (with Template)", "Tools & Options"):
            self.assertTrue(allowed(label, parent=True))
            self.assertFalse(allowed(label))
        for label in ("Show (Password)", "Tools (Recent)", "File.txt", "Zoom\nHelp", "Missing ("):
            self.assertFalse(allowed(label, parent=True))

    def test_exclusion_of_unsafe_subtrees_and_foreign_processes(self):
        trap = self.node("push_button", "Print")
        blocked = [self.node("password_text", "hidden", (trap,)), self.node("entry", "data"),
                   self.node("push_button", "foreign", pid=7), self.node("push_button", "edit", states=("editable",))]
        target = self.node("push_button", "Print…")
        backend = self.reader(*blocked, target)
        self.assertEqual(locate(backend, "Print button", "point")["result"], "preview")
        for node in [*blocked, trap]:
            node.get_name.assert_not_called()
            node.get_child_count.assert_not_called()
        target.get_text.assert_not_called()

    def test_stale_duplicate_and_budget(self):
        node = self.node("check_box", "Grid")
        backend = self.reader(node)
        self.assertEqual(backend.find("checkbox", "Grid").state, "found")
        node.get_name.return_value = "Snap"
        self.assertEqual(backend.show("ring"), "stale")
        self.assertEqual(self.reader(node, node).find("any", "Snap").state, "ambiguous")
        backend.app.get_child_count.return_value = 1201
        with self.assertRaisesRegex(ProbeError, "control_budget"):
            backend.find("any", "Grid")


if __name__ == "__main__":
    unittest.main()

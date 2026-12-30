from contextlib import redirect_stderr
from io import StringIO
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from benchmarks.compare_tabs import score
from skyfall.atspi import LinuxTabs
from skyfall.audit import packet, timings
from skyfall.cli import main
from skyfall.ollama import ProbeError
from skyfall.tabs import Strip, WinTabs, execute, intent, position, windows_tabs


class TabTests(unittest.TestCase):
    def setUp(self):
        self.tabs = Mock()
        self.tabs.read.return_value = Strip(5, 3)

    def test_zero_token_navigation(self):
        request = Mock()
        self.tabs.select.return_value = 4
        result = execute(self.tabs, "please go to the fourth tab", apply=True, suggest=request)
        self.assertEqual(result, {"result": "verified", "count": 5, "active": 3, "target": 4})
        self.tabs.select.assert_called_once_with(4)
        request.assert_not_called()

    def test_boundaries_and_grammar(self):
        self.assertEqual(position(Strip(3, 3), "next"), 1)
        self.assertEqual(position(Strip(3, 1), "previous"), 3)
        self.assertEqual(intent("go to the last tab, please."), "last")
        self.assertEqual(intent("switch to tab number 7"), 7)
        self.assertEqual(score(intent)["matched"], 20)
        self.assertEqual(score(intent)["unexpected_tab_matches"], 0)
        for count, active in [(2, 0), (1, 2), (65, 1), (True, 1)]:
            with self.assertRaises(ProbeError):
                Strip(count, active)

    def test_no_mutation_on_preview_noop_or_out_of_range(self):
        self.assertEqual(execute(self.tabs, "tab 4")["result"], "preview")
        for query, expected in [("status", "observed"), ("tab 3", "unchanged"),
                                ("tab 6", "out_of_range"), ("close tab", "abstain")]:
            self.assertEqual(execute(self.tabs, query, apply=True)["result"], expected)
        self.tabs.select.assert_not_called()

    def test_local_inference_never_authorizes_an_action(self):
        for task in ("Move this tab to the end", "Go left two tabs", "Select the next tab with a photo"):
            self.assertEqual(execute(self.tabs, task, apply=True, suggest=self.fail), {"result": "abstain"})
        response = execute(self.tabs, "go rightward", apply=True, suggest=lambda _: "next")
        self.assertEqual(response["result"], "suggestion")
        self.assertEqual(response["target"], 4)
        for answer in ("undo", "delete", 4, "next and click", "abstain"):
            result = execute(self.tabs, "move", apply=True, suggest=lambda _: answer)
            self.assertEqual(result["result"], "abstain")
        self.tabs.select.assert_not_called()

    def test_control_characters_cannot_become_commands(self):
        for text in ("next\ntab", "next\ttab", "x" * 241):
            with self.assertRaisesRegex(ProbeError, "tabs_invalid"):
                execute(self.tabs, text, apply=True)
        self.tabs.read.assert_not_called()

    def test_undo_and_postcondition(self):
        self.tabs.select.return_value = 1
        self.assertEqual(execute(self.tabs, "undo", apply=True)["target"], 1)
        self.tabs.select.assert_called_with("undo")
        with self.assertRaisesRegex(ProbeError, "tabs_postcondition"):
            execute(self.tabs, "next", apply=True)

    def test_read_protocol_fails_closed(self):
        for reply in ("view 5 6", "view 1 0", "view 3 1 extra", "error stale", "secret"):
            with self.assertRaises(ProbeError) as error:
                WinTabs(Mock(), lambda: reply).read()
            self.assertNotIn("secret", str(error.exception))
        bridge = WinTabs(Mock(), lambda: "selected 3")
        for bad in (True, -1, 0, "3\nselect 1", 65, 2):
            with self.assertRaises(ProbeError):
                bridge.select(bad)

    def test_cli_and_lab_separation(self):
        with redirect_stderr(StringIO()):
            for args in (["tabs"], ["tabs", "--pid", "-1"], ["lab", "--pid", "1"],
                         ["tabs", "--pid", "5", "--pull"], ["bench", "--apply"],
                         ["tabs", "--pid", "3", "--native"], ["tabs", "--pid", "1", "--tabs"]):
                with self.assertRaises(SystemExit):
                    main(args)
        with patch("skyfall.tabs.branch", return_value="main"):
            with self.assertRaises(ProbeError), windows_tabs(None, None, fixture=True):
                self.fail("lab gate bypass")
        with self.assertRaises(ProbeError), windows_tabs(None, 100, fixture=True):
            self.fail("external PID supplied to fixture")

    def test_logs_have_no_pid_app_or_request(self):
        events = [dict(event="tabs", status="verified", tab_ms=132.75, pid=12345,
                       text="private request", title="secret", active=14)]
        report = packet(events)
        for fragment in ("12345", "private request", "secret", "active"):
            self.assertNotIn(fragment, report)
        self.assertEqual(timings(events)["tab_ms"]["p95"], 132.75)


class AtSpiTests(unittest.TestCase):
    def node(self, role, *children, pid=12, states=()):
        return SimpleNamespace(
            get_role=lambda: role, get_process_id=lambda: pid,
            get_child_count=lambda: len(children), get_child_at_index=children.__getitem__,
            get_state_set=lambda: SimpleNamespace(contains=lambda state: state in states))

    def reader(self, *groups):
        role = SimpleNamespace(PAGE_TAB_LIST="strip", PAGE_TAB="tab", PASSWORD_TEXT="password",
                               ENTRY="entry", TEXT="text")
        state = SimpleNamespace(ENABLED="enabled", SELECTED="active", EDITABLE="editable")
        hidden = self.node("password", self.node("strip"))
        other = self.node("app", self.node("strip"), pid=33)
        desktop = self.node("desktop", self.node("app", hidden, *groups), other)
        return LinuxTabs(12, api=SimpleNamespace(Role=role, StateType=state, get_desktop=lambda _: desktop))

    def test_positive_read_without_names_or_access_to_password_descendants(self):
        tabs = self.node("strip", self.node("tab", states=("enabled",)),
                         self.node("tab", states=("enabled", "active")))
        self.assertEqual(self.reader(tabs).read(), Strip(2, 2))

    def test_ambiguous_or_editable_tabs_fail_closed(self):
        tabs = self.node("strip", self.node("tab", states=("enabled", "active", "editable")))
        for reader in (self.reader(), self.reader(tabs, tabs), self.reader(tabs)):
            with self.assertRaises(ProbeError):
                reader.read()

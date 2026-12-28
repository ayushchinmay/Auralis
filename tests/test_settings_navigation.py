"""Settings launch authorization and reporting without OS activation."""
from contextlib import nullcontext
from dataclasses import replace
from io import BytesIO
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import audit, settings_navigation as nav
from skyfall.ask import Workspace
from skyfall.ollama import ProbeError
from skyfall.settings_pages import PAGES


class SettingsNavigationTests(TestCase):
    def setUp(self):
        self.enterContext(patch.object(nav, "os", SimpleNamespace(name="nt")))
        self.stop, self.run = Event(), Mock()
        self.approval = (17, 30)
        self.page = PAGES["sound"]
        self.target = Mock()
        self.caller = self.enterContext(patch.object(nav.target, "caller", return_value=nullcontext(self.target)))
        self.guard = Mock()
        self.guard_type = self.enterContext(patch.object(nav, "DispatchGuard", return_value=nullcontext(self.guard)))
        self.compile = self.enterContext(patch.object(nav, "compiled_helper", return_value=nullcontext("verified.exe")))
        self.helper = self.enterContext(patch.object(nav, "helper_process"))

    def launch(self, *replies):
        self.pipe, self.receive = BytesIO(), Mock(side_effect=replies)
        self.helper.return_value = nullcontext((SimpleNamespace(stdin=self.pipe), self.receive))
        return nav.navigate(self.run, self.page, self.stop, self.approval)

    def test_closed_launch_protocol(self):
        self.assertEqual(self.launch("ready", "verified", None), "verified")
        self.caller.assert_called_once_with(30)
        self.target.assert_called_once_with()
        self.guard_type.assert_called_once_with(self.approval, self.stop)
        self.assertEqual(self.guard.check.call_count, 2)
        self.compile.assert_called_once_with(self.run, "SettingsPage")
        self.helper.assert_called_once_with("verified.exe", "open", "ms-settings:sound", "Sound", run=self.run)
        self.assertEqual(self.pipe.getvalue(), b"go 17 30\n")
        self.receive.assert_called_with(eof=True)

    def test_no_dispatch_for_foreign_page_or_malformed_approval(self):
        for page in (replace(self.page), replace(self.page, uri="ms-settings:sound?file=foo"), 4):
            with self.assertRaises(ProbeError):
                nav.navigate(self.run, page, self.stop, self.approval)
        for boundary in (None, (True, 5), (2**32, 5), (0, 0), ("01", 5), (55, -1), (0, 2**63)):
            with self.assertRaises(ProbeError):
                nav.navigate(self.run, self.page, self.stop, boundary)
        self.stop.set()
        self.assertEqual(self.launch(), "cancelled")
        self.compile.assert_not_called()
        self.helper.assert_not_called()

    def test_no_command_until_ready_and_caller_still_valid(self):
        for reply in ("unavailable", "verified", "open", "ready extra", ProbeError("native_timeout")):
            self.assertEqual(self.launch(reply, None), "unavailable")
            self.assertFalse(self.pipe.getvalue())
        self.target.side_effect = ProbeError("tabs_window")
        self.assertEqual(self.launch("ready"), "unavailable")
        self.assertFalse(self.pipe.getvalue())

    def test_interruption_latched_at_last_check(self):
        def cancel():
            self.stop.set()
            raise ProbeError("tabs_cancelled")

        self.target.side_effect = cancel
        self.assertEqual(self.launch("ready"), "cancelled")
        self.assertFalse(self.pipe.getvalue())

    def test_no_retry_or_false_success_on_ambiguous_handoff(self):
        for reply in ("accepted", "cancelled", "failed", "unknown", ProbeError("native_timeout")):
            with self.subTest(reply=reply):
                result = self.launch("ready", reply, None)
                self.assertEqual(result, reply if reply in ("accepted", "cancelled", "failed") else "uncertain")
                self.assertNotEqual(nav.outcome(self.page, result)[0], "Page confirmed")
                self.assertEqual(self.pipe.getvalue(), b"go 17 30\n")
        self.assertEqual(self.launch("ready", "verified", ProbeError("native_failed")), "uncertain")
        self.assertIn("Advanced display", nav.outcome(PAGES["advanceddisplay"], "accepted")[1])

    def test_request_scope_and_audit(self):
        work = Workspace(SimpleNamespace(run=self.run))
        text = "Where can I change which speakers Windows uses?"
        with patch.object(nav, "_launch", return_value="accepted") as launch:
            def request(command=text):
                return work.open_windows_settings(command, boundary=self.approval, stop=self.stop)
            work.check = Mock()
            with self.assertRaises(ProbeError):
                request()
            work.check = None
            self.assertEqual(request("ms-settings:sound").outcome, "abstain")
            launch.assert_not_called()
            work.app_replay = "earlier app"
            self.assertEqual(request().title, "Check Windows Settings")
            self.assertIsNone(work.app_replay)
            launch.assert_called_once_with(self.run, self.page, self.stop, self.approval)
        self.run.emit.assert_called_once_with({"event": "windows_settings", "status": "accepted"})
        for status in ("verified", "accepted", "uncertain", "cancelled", "failed", "unavailable"):
            row = audit.public_row(dict(event="windows_settings", status=status, uri=self.page.uri, command=text))
            self.assertEqual(row, dict(event="windows_settings", status="verified" if status == "verified" else "incomplete"))

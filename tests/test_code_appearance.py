"""Protocol and safety gates independent of VS Code or a live user session."""
from contextlib import contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import code_appearance as code
from skyfall.ask import Workspace
from skyfall.audit import public_row
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError


TOKEN = "c"*64
POST = "a"*64
VERIFIED = "verified "+POST
SNAPSHOT = "ready "+TOKEN+" 1"


class CodeAppearanceTests(TestCase):
    def setUp(self):
        self.work = Workspace(Mock(config={"safety": {"max_batch": 7}}))
        self.work.pid, self.work.handle, self.work.writable = 34, 87, True
        self.work.check = Mock()
        self.work.check.image_name.return_value = "Code.exe"
        self.work.check.image_path.return_value = "code.exe"
        self.boundary = (22, 87)
        self.stop = ApprovalStop()
        self.enable = self.enterContext(patch.object(code, "os", SimpleNamespace(name="nt")))
        self.desktop = self.enterContext(patch.object(code.named_window, "Desktop"))
        self.focus = self.enterContext(patch.object(code.named_window, "focus_window"))
        self.image = self.enterContext(patch.object(code.launch, "executable",
                                                    side_effect=lambda *_: nullcontext(Path("code.exe"))))
        self.compiled = self.enterContext(patch.object(code, "compiled_helper",
                                                       side_effect=lambda *_: nullcontext("helper")))
        self.guard = Mock(boundary=self.boundary)
        self.guard.signal.key = "1"*32
        self.enterContext(patch.object(code, "DispatchGuard", return_value=nullcontext(self.guard)))
        self.child = Mock()
        self.receive = Mock()

        @contextmanager
        def bridge(*args, **kwargs):
            yield self.child, self.receive

        self.helper = self.enterContext(patch.object(code, "helper_process", side_effect=bridge))

    def apply(self, text, *output):
        self.receive.side_effect = output
        return self.work.code_appearance(text, boundary=self.boundary, stop=self.stop).outcome

    def writes(self):
        return [call.args[0] for call in self.child.stdin.write.call_args_list]

    def test_only_whole_commands_in_picked_editor(self):
        for text, expected in (
            ("Please hide the minimap in VS Code.", ("minimap", 0)),
            ("Show Visual Studio Code breadcrumbs", ("breadcrumbs", 1)),
            ("Turn on the sticky scroll", ("sticky", 1)),
            ("disable VSCode mini map", ("minimap", 0)),
            ("Undo VS Code change", ("undo", None)),
        ):
            self.assertEqual(code.request(text, "CODE.EXE"), expected)
            for image in (None, "code - insiders.exe", "chrome.exe", "mycode.exe"):
                self.assertIsNone(code.request(text, image))
        for text in ("Hide minimap then show breadcrumbs", "don't hide minimap", "Show minimap in Excel",
                     "Show VS Code minimap in VS Code", "open view", "enable terminal", "show passwords",
                     "Show minimap\n", "Disable trust", "Hide minimap; delete configuration", None):
            self.assertEqual(self.apply(text), "abstain", text)
        self.focus.assert_not_called()
        self.helper.assert_not_called()

    def test_layout_phrases_and_undo_retain_both_original_states(self):
        for text, desired in (("Give me more room to code", 0), ("Show only the side bar", 1),
                              ("Open the panel then hide the sidebar", 2), ("Show both panels", 3),
                              ("Show the primary sidebar and the panel in VS Code", 3)):
            self.assertEqual(code.request(text, "code.exe"), ("layout", desired))
            self.assertIsNone(code.request(text, "chrome.exe"))
        for text in ("Hide panel and show panel", "Hide sidebar then run terminal", "Hide side bar and minimap"):
            self.assertIsNone(code.request(text, "code.exe"))
        with patch.dict(self.work.session.config["safety"], max_batch=5):
            self.assertEqual(self.apply("Show both panels"), "limit")
        with patch.dict(self.work.session.config["safety"], max_batch=6):
            self.assertEqual(self.apply("Show only the panel", SNAPSHOT, VERIFIED, None), "changed")
            self.assertEqual(self.work.code_receipt, code.Receipt("layout", 1, 2, POST))
            self.assertEqual(self.apply("Undo VS Code change", "ready "+POST+" 2", VERIFIED, None), "undone")
        self.assertEqual(self.writes(), [b"set layout 2\n", b"continue\n",
                                        f"undo layout 1 2 {POST}\n".encode(), b"continue\n"])

    def test_scope_budget_identity_and_foreground_gate(self):
        for key, value in (("writable", False), ("handle", 0), ("pid", None)):
            with patch.object(self.work, key, value), self.assertRaisesRegex(ProbeError, "tabs_window"):
                self.apply("hide minimap")
        self.assertEqual(self.apply("Undo VS Code change"), "stale")
        with patch.dict(self.work.session.config["safety"], max_batch=6):
            self.assertEqual(self.apply("hide minimap"), "limit")
        self.compiled.assert_not_called()
        self.work.check.image_path.return_value = "other/code.exe"
        with self.assertRaisesRegex(ProbeError, "launch_untrusted"):
            self.apply("hide minimap")
        self.focus.assert_not_called()
        self.work.check.image_path.return_value = "code.exe"
        self.guard.boundary = (22, 42)
        with self.assertRaisesRegex(ProbeError, "named_focus"):
            self.apply("hide minimap")
        self.helper.assert_not_called()

    def test_only_single_verified_change_grants_reviewed_undo(self):
        self.assertEqual(self.apply("hide minimap", SNAPSHOT, VERIFIED, None), "changed")
        expected = code.Receipt("minimap", 1, 0, POST)
        self.assertEqual(self.work.code_receipt, expected)
        self.assertEqual(self.helper.call_args.args, ("helper", "34", "87", "code", "codeoption", "1"*32))
        self.assertNotIn(POST, repr(expected))
        self.assertEqual(self.apply("hide minimap", "present", None), "present")
        self.assertEqual(self.work.code_receipt, expected)
        with patch.dict(self.work.session.config["safety"], max_batch=6):
            self.assertEqual(self.apply("undo vs code change"), "limit")
            self.assertEqual(self.work.code_receipt, expected)
        self.assertEqual(self.apply("Undo VS Code change", "ready "+POST+" 0", "verified "+TOKEN, None), "undone")
        self.assertIsNone(self.work.code_receipt)
        self.assertEqual(self.apply("Undo VS Code change"), "stale")
        self.assertEqual(self.writes(), [b"set minimap 0\n", b"continue\n", b"set minimap 0\n",
                                         ("undo minimap 1 0 "+POST+"\n").encode("ascii"), b"continue\n"])
        self.receive.assert_called_with(cancelled=self.stop, eof=True)
        self.work.session.model_call.assert_not_called()

    def test_no_acknowledgement_when_state_or_identity_changed(self):
        for message in (SNAPSHOT, "ready "+"a"*64+" 0", "ready "+TOKEN+" 2", "present", "stale", "verified"):
            self.work.code_receipt = code.Receipt("minimap", 1, 0, TOKEN)
            self.assertEqual(self.apply("Undo VS Code change", message), "stale")
            self.assertIsNone(self.work.code_receipt)
        self.assertEqual(self.apply("Show minimap", SNAPSHOT), "unavailable")
        self.assertNotIn(b"continue\n", self.writes())

    def test_stop_and_connection_change_at_last_boundary(self):
        with patch.object(code, "ready", side_effect=lambda *_: self.stop.set()):
            self.assertEqual(self.apply("hide breadcrumbs", SNAPSHOT), "interrupted")
        self.stop.clear()
        with patch.object(code, "ready", side_effect=lambda *_: setattr(self.work, "handle", 42)):
            self.assertEqual(self.apply("hide breadcrumbs", SNAPSHOT), "unavailable")
        self.assertEqual(self.writes(), [b"set breadcrumbs 0\n"]*2)
        self.assertIsNone(self.work.code_receipt)

    def test_uncertain_write_never_retried_or_eligible_for_undo(self):
        for tail in (("control",), ("verify",), (ProbeError("native_timeout"),),
                     ("verified",), (VERIFIED, ProbeError("native_failed")), (OSError(),)):
            self.child.reset_mock()
            self.work.code_receipt = code.Receipt("minimap", 1, 0, TOKEN)
            self.assertEqual(self.apply("Hide sticky scroll", SNAPSHOT, *tail), "uncertain")
            self.assertIsNone(self.work.code_receipt)
            self.assertEqual(self.writes(), [b"set sticky 0\n", b"continue\n"])

    def test_history_and_logs_do_not_retain_authority(self):
        self.assertEqual(self.apply("hide breadcrumbs", SNAPSHOT, VERIFIED, None), "changed")
        self.work.session.run.emit.assert_called_once_with({"event": "code_appearance", "status": "changed"})
        self.assertEqual(public_row(dict(event="code_appearance", status="changed", before=1, identity=TOKEN)),
                         {"event": "code_appearance", "status": "verified"})
        self.work.connect(None)
        self.assertIsNone(self.work.code_receipt)

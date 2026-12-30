from base64 import b64decode
from contextlib import nullcontext, redirect_stderr
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall.annotations import Annotations, encode_stroke
from skyfall.audit import packet
from skyfall.cli import main
from skyfall.local import panel_client
from skyfall.ollama import ProbeError
from skyfall.session import Session, guidance
from skyfall.tabs import WinTabs


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.session = Session({}, Mock())
        self.addCleanup(self.session.close)

    def test_proposals_expire_and_do_not_authorize_another_selection(self):
        session = self.session
        session.preview("next tab", False)
        old = session.pending
        session.preview("next tab", False)
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            session.confirm(old)
        self.assertEqual(session.backend.read().active, 1)
        session.preview("next tab", False)
        approved = session.pending
        self.assertEqual(session.confirm(approved).active, 2)
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            session.confirm(approved)
        self.assertTrue(session.can_undo)
        session.preview("undo", False)
        self.assertEqual(session.confirm(session.pending).active, 1)
        self.assertEqual(session.preview("undo", False)["result"], "no_undo")

    def test_edit_cancel_and_reconnect_invalidate_preview(self):
        session = self.session
        for invalidate in (session.discard, session.clear_marks, lambda: session.attach(None),
                           lambda: session.preview("erase private files", False)):
            session.preview("tab 3", False)
            before = session.pending
            invalidate()
            with self.assertRaises(ProbeError):
                session.confirm(before)
            self.assertEqual(session.backend.read().active, 1)

    def test_guidance_never_arms_apply(self):
        session = self.session
        session.ink = Mock()
        session.ink.guide.return_value = True
        labels = (101, 102, 103, 104, 105)
        for query, tool, index in [("circle the first tab", "ring", 1),
                                   ("Please point to tab 2.", "point", 2),
                                   ("draw an arrow to the third tab", "arrow", 3),
                                   ("underline the last tab", "pen", 5)]:
            result = session.preview(query, False, labels)
            self.assertEqual(result["result"], "guide")
            session.ink.guide.assert_called_with(100 + index, index, tool)
            self.assertIsNone(session.pending)
            self.assertEqual(session.backend.read().active, 1)
        session.ink.guide.reset_mock()
        for query in ("circle tab 99", "point to undo", "highlight status", "circle tab 1 and select tab 2"):
            self.assertEqual(session.preview(query, False, labels)["result"], "abstain")
        session.ink.guide.assert_not_called()
        with patch.object(session, "_suggest", return_value="previous"):
            self.assertEqual(session.preview("show me the one behind this", True, labels)["result"], "guide")
            session.ink.guide.assert_called_with(105, 5, "point")
            self.assertIsNone(session.pending)
        self.assertEqual(guidance("circle tab\n3")[0], None)

    def test_inference_is_opt_in_and_decisions_require_review(self):
        session = self.session
        with patch.object(session, "_suggest", return_value="last") as ai:
            self.assertEqual(session.preview("something else", False)["result"], "abstain")
            session.preview("previous tab", True)
            ai.assert_not_called()
            result = session.preview("far end please", True)
            self.assertEqual(result["result"], "suggestion")
            self.assertEqual(session.backend.read().active, 1)
            self.assertEqual(session.confirm(session.pending).active, 5)
            ai.assert_called_once_with("far end please")

    def test_release_every_resource_even_after_a_failure(self):
        session = self.session
        done = []
        session.app.callback(done.append, "tabs")
        session.inference.callback(done.append, "model")
        with patch.object(session.ink, "close", side_effect=ProbeError("native_failed")):
            with self.assertRaises(ProbeError):
                session.close()
        self.assertEqual(done, ["tabs", "model"])

    def test_panel_flags_and_nondefault_port(self):
        with redirect_stderr(StringIO()):
            for flag in ("--probe", "--pull", "--apply", "--ai", "--native"):
                with self.assertRaises(SystemExit):
                    main(["panel", flag])
        with patch("skyfall.local.offline") as offline:
            with panel_client({"url": "http://127.0.0.1:11435"}) as client:
                self.assertEqual(client.port, 11435)
            offline.assert_not_called()

    def test_router_failure_releases_context(self):
        session = self.session
        session.config = {"safety": {"double_esc_ms": 350}, "ollama": {}}
        session.run = SimpleNamespace(directory=Path("test"), emit=Mock())
        with patch("skyfall.session.panel_client", return_value=nullcontext(Mock())), \
                patch("skyfall.session.router_session", side_effect=ProbeError("no_router")):
            with self.assertRaises(ProbeError):
                session.preview("go elsewhere", True)
        self.assertIsNone(session.router)
        self.assertIsNone(session.pending)

    def test_idle_session_is_released_before_next_explicit_request(self):
        session = self.session
        done = []
        session.config = {"safety": {"double_esc_ms": 350}, "ollama": {},
                          "roles": {"reflex_router": {"keep_alive": "30s"}}}
        session.run = SimpleNamespace(directory=Path("test"), emit=Mock())
        session.router = Mock()
        session.release_at = 0
        session.inference.callback(done.append, "released")
        fresh = Mock()
        fresh.choose.return_value = "last", 0
        with patch("skyfall.session.panel_client", return_value=nullcontext(Mock())), \
                patch("skyfall.session.router_session", return_value=nullcontext(fresh)):
            session.preview("something unfamiliar", True)
        self.assertEqual(done, ["released"])
        self.assertIs(session.router, fresh)
        self.assertGreater(session.release_at, 0)


class InkTests(unittest.TestCase):
    def test_caption_integrity_and_injection(self):
        text = "Réunion à 2h 👋"
        tool, color, data = encode_stroke("point", "blue", text).split(" ")
        self.assertEqual((tool, color), ("point", "blue"))
        self.assertEqual(b64decode(data).decode(), text)
        self.assertEqual(encode_stroke("ring", "mint", ""), "ring mint -")
        with self.assertRaisesRegex(ProbeError, "ink_empty"):
            encode_stroke("text", "mint", " ")
        ink = Annotations(None)
        with patch.object(ink, "open") as start:
            for args in (("pen\nquit", "blue", ""), ("arrow", "blue quit", ""),
                         ("pen", "blue", "text\nclear"), ("pen", "blue", "a" * 61),
                         ("pen", "blue", "\u202eprivate"), ("pen", "blue", None)):
                with self.assertRaises(ProbeError):
                    ink.draw(*args)
            for handle in (-1, True, "1\nquit", 2**63):
                with self.assertRaises(ProbeError):
                    ink.guide(handle, 1, "ring")
            ink.undo()
            ink.clear()
            ink.dismiss()
            start.assert_not_called()

    def test_guide_protocol_and_safe_diagnostics(self):
        process = Mock()
        bridge = WinTabs(process, lambda: "scheduled")
        self.assertTrue(bridge.highlight(2, "arrow"))
        process.stdin.write.assert_called_once_with(b"highlight 2 arrow\n")
        self.assertFalse(WinTabs(process, lambda: "skipped").highlight(1))
        for tool in ("circle", "pen\nselect 2", ""):
            with self.assertRaises(ProbeError):
                bridge.highlight(1, tool)
        with self.assertRaises(ProbeError):
            bridge.clear()
        report = packet([dict(event="ink", status="ok", caption="private label")])
        self.assertIn("Offscreen layer", report)
        self.assertNotIn("private label", report)
        self.assertNotIn("passed password", report)

    def test_closed_protocol_on_failure(self):
        ink = Annotations(None)
        child = Mock()
        ink.pipe = child, lambda: "sensitive text"
        with self.assertRaisesRegex(ProbeError, "^ink_unavailable$"):
            ink.undo()
        self.assertIsNone(ink.pipe)
        child.stdin.write.assert_called_once_with(b"undo\n")

    def test_only_fixed_numeric_input_boundaries_cross_the_pipe(self):
        child = Mock()
        bridge = WinTabs(child, lambda: "selected 3")
        for value in (True, (1,), (True, 2), (3, "4\nselect 5"), (-1, 3), (2**32, 4)):
            with self.assertRaises(ProbeError):
                bridge.select(3, boundary=value)
        child.stdin.write.assert_not_called()
        bridge.select(3, boundary=(42, 900))
        child.stdin.write.assert_called_once_with(b"confirm 42 900 select 3\n")


if __name__ == "__main__":
    unittest.main()

from base64 import b64encode
from dataclasses import replace
from threading import Event
import unittest
from unittest.mock import Mock, patch

from skyfall.audit import packet
from skyfall.finder import (Label, Match, WindowsFinder, choose_label,
                            eligible_label, label_options)
from skyfall.ollama import ProbeError
from skyfall.session import Session
from skyfall.windows import compiled_helper


def encode(text):
    return "button:" + b64encode(text.encode()).decode()


class LabelTests(unittest.TestCase):
    def setUp(self):
        self.finder = WindowsFinder(Mock(), Mock())
        self.finder.clear = Mock()
        self.finder.find = Mock(return_value=Match("missing"))
        self.finder.choices = Mock(return_value=(Label(3, "button", "Colors"), Label(7, "button", "Align")))
        self.finder.choice = Mock(return_value="scheduled")
        self.s = Session({}, Mock())
        self.addCleanup(self.s.close)
        self.s.backend, self.s.pid, self.s.finding = self.finder, 25, True

    def menu(self):
        self.s.preview("circle palette", False)
        return self.s.review_labels(self.s.fallback_request)

    def test_filter_unreviewable_labels_preserves_original_slot(self):
        raw = "choices " + " ".join(encode(x) for x in ("Zoom", "zoom", "Token", "Color menu", "OTP", "A123456"))
        self.assertEqual(label_options(raw), (Label(3, "button", "Color menu"),))
        for value in ("Password", "One-time code", "Sign in", "x\nNext", "test@example.com", "https://example.com",
                      "C:\\private", "\u202ehidden", " "):
            self.assertFalse(eligible_label(value))
        for reply in ("error", "choices " + " ".join([encode("x")] * 25), "choices tab:QQ==",
                      "choices button:!!!", "choices button:/w=="):
            with self.assertRaises(ProbeError):
                label_options(reply)

    def test_discard_rejects_modified_replayed_and_expired_reviews(self):
        with patch.object(self.s, "_infer") as model:
            for approval in (False, 1, True):
                review = self.menu()
                expected = replace(review) if approval is True else review
                with self.assertRaisesRegex(ProbeError, "control_stale"):
                    self.s.analyze_labels(expected, approved=approval)
                with self.assertRaisesRegex(ProbeError, "control_stale"):
                    self.s.analyze_labels(review, approved=True)
            review = self.menu()
            with patch("skyfall.session.time.monotonic", return_value=review.expires):
                with self.assertRaises(ProbeError):
                    self.s.analyze_labels(review, approved=True)
            review = self.menu()
            self.s.discard()
            with self.assertRaises(ProbeError):
                self.s.analyze_labels(review, approved=True)
            model.assert_not_called()
            self.finder.choice.assert_not_called()

    def test_label_permission_cannot_be_cast_to_a_crop(self):
        menu = self.menu()
        with self.assertRaises(ProbeError):
            self.s.analyze_crop(menu, approved=True, ai=True)
        with self.assertRaises(ProbeError):
            self.s.capture_crop(None)
        self.assertIsNone(self.s.pending)

    def test_one_verified_slot_no_persistent_label_or_action(self):
        menu = self.menu()
        router = Mock()
        router.choose.return_value = "button Colors", 50
        with patch.object(self.s, "_infer", side_effect=lambda operation: operation(router)):
            result = self.s.analyze_labels(menu, approved=True)
        self.finder.choice.assert_called_once_with("ring", menu.labels[0])
        self.assertEqual(result, {"result": "scheduled", "label": "Colors"})
        self.assertIsNone(self.s.pending)
        self.assertIsNone(self.s.active_review)
        self.assertFalse(self.s.hints)
        events = [call.args[0] for call in self.s.run.emit.call_args_list]
        for output in (str(events), packet(events), repr(menu)):
            self.assertNotIn("Colors", output)
            self.assertNotIn("palette", output)

    def test_ambiguous_output_or_cancellation_suppresses_drawing(self):
        menu = self.menu()
        router = Mock()
        router.choose.return_value = "abstain", 50
        self.assertIsNone(choose_label(router, menu))
        router.choose.return_value = "select 99", 50
        with self.assertRaises(ProbeError):
            choose_label(router, menu)
        flag = Event()
        with patch.object(self.s, "_infer", side_effect=lambda _: flag.set() or menu.labels[0]):
            with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                self.s.analyze_labels(menu, approved=True, cancelled=flag)
        self.finder.choice.assert_not_called()
        self.finder.clear.assert_called()

    def test_native_protocol_contains_index_and_tool_only(self):
        backend = WindowsFinder(Mock(), lambda: "hidden")
        self.assertEqual(backend.choice("arrow", Label(1, "button", "Align")), "hidden")
        backend.process.stdin.write.assert_called_once_with(b"choice arrow 1\n")
        for index in (-1, 24, "1\nclear", True):
            with self.assertRaises(ProbeError):
                backend.choice("point", Label(index, "button", "Colors"))
        with patch("skyfall.windows.branch", return_value="main"):
            with self.assertRaisesRegex(ProbeError, "native_blocked"):
                with compiled_helper(None, "ControlBridge", offscreen_controls=True):
                    self.fail("test-only build escaped branch gate")

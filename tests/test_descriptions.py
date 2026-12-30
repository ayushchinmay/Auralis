from itertools import permutations
from threading import Event
import unittest
from unittest.mock import Mock

from benchmarks.command_lab import CASES, TITLES
from benchmarks.grounding_lab import recorded, sky
from skyfall.finder import locate, Match
from skyfall.grounding import shortened
from skyfall.ollama import ProbeError


def buttons(*names):
    return recorded([dict(role="AXButton", title=label, id=index, x=30*index, y=40, w=21, h=18)
                     for index, label in enumerate(names)])


class DescriptionTests(unittest.TestCase):
    def test_fixture_answers_in_both_orders(self):
        for order in (TITLES["editor"], TITLES["editor"][::-1]):
            backend = buttons(*order)
            for _, text, answer in CASES:
                with self.subTest(text=text):
                    self.assertEqual(sky(backend, text), order.index(answer) if answer else None)

    def test_exact_label_precedence_and_ambiguity(self):
        for labels in permutations(("Zoom In", "Zoom In", "Magnify this view")):
            self.assertEqual(sky(buttons(*labels), "magnify this view"), labels.index("Magnify this view"))
        self.assertIsNone(sky(buttons("Zoom In", "Zoom In"), "magnify this view"))
        self.assertIsNone(sky(buttons("Zoom In"), '"magnify this view"'))
        self.assertIsNone(sky(buttons("Print Preview"), "Make a hard copy of my page"))
        self.assertIsNone(sky(buttons("Save As"), "Store my changes"))
        self.assertIsNone(sky(buttons("Zoom In"), "shrink my page"))

    def test_exact_role_and_complete_phrase_only(self):
        query = shortened("any", "app preferences")
        self.assertEqual(query.grade("button", "Settings"), 1)
        self.assertEqual(query.grade("menu", "Settings"), 1)
        for role in ("radio", "tab", "link", "checkbox"):
            self.assertEqual(query.grade(role, "Settings"), 0)
        for text in ("app preferences and print", "where can i store my password", "store my changes online",
                     "do not enlarge the page", "shrink this view and then run a command"):
            self.assertIsNone(shortened("any", text))

    def test_no_inference_on_known_label_miss_or_collision(self):
        for state in ("ambiguous", "missing"):
            bridge = Mock()
            bridge.find.return_value = Match(state)
            result = locate(bridge, "enlarge the page", "ring", suggest=self.fail)
            self.assertEqual(result["result"], state)
            bridge.find.assert_called_once()
            bridge.show.assert_not_called()

    def test_single_scan_and_cancel_before_display(self):
        bridge = Mock()
        stop = Event()
        def find(kind, spec):
            self.assertEqual(spec.alternate, "undo")
            stop.set()
            return Match("found", "button", partial=True)
        bridge.find.side_effect = find
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            locate(bridge, "reverse my last action", "ring", suggest=self.fail, cancelled=stop)
        bridge.find.assert_called_once()
        bridge.show.assert_not_called()

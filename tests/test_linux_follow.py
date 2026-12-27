"""A guide may follow the mouse only if it has no capability to dispatch actions."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skyfall.linux_ink import Layer, menu_target
from skyfall.linux_input import MenuDismissal, X11Guard
from skyfall.ollama import ProbeError


class LinuxMenuFollowTests(unittest.TestCase):
    def setUp(self):
        flags = "EDITABLE DEFUNCT ENABLED VISIBLE SHOWING".split()
        self.api = SimpleNamespace(StateType=SimpleNamespace(**{k: k for k in flags}),
                                   CoordType=SimpleNamespace(SCREEN=0))
        self.nodes = [Mock() for _ in range(3)]
        self.states = []
        for i, node in enumerate(self.nodes):
            node.get_process_id.return_value = 42
            node.get_extents.return_value = SimpleNamespace(x=10+i*100, y=20, width=102, height=25)
            self.states.append({"ENABLED", "VISIBLE", "SHOWING"})
            node.get_state_set.return_value.contains.side_effect = self.states[i].__contains__

    def target(self, *owners):
        with patch("skyfall.linux_ink.visible_owner", side_effect=owners) as visible:
            result = menu_target(self.api, None, self.nodes, 1, 50, 42)
        return result, [call.args[1] for call in visible.call_args_list]

    def test_overlap_allowed_only_on_intermediate_popup(self):
        result, boxes = self.target(1, 2, 3)
        self.assertEqual(result, (3, [210, 20, 102, 25], 3))
        self.assertEqual(boxes, [[10, 20, 102, 25], [112, 20, 98, 25], [210, 20, 102, 25]])
        self.states[-1].remove("SHOWING")
        self.assertEqual(self.target(1, 2)[0], (2, [110, 20, 102, 25], 2))

    def test_covered_reused_or_changed_window(self):
        for owners in ((1, 2, None), (1, 1, 3), (1, 2, 2), (9, 2, 3)):
            self.assertIsNone(self.target(*owners)[0])

    def test_stale_or_untrusted_branch(self):
        for flag in ("DEFUNCT", "EDITABLE", "ENABLED", "SHOWING", "VISIBLE"):
            self.states[1].symmetric_difference_update([flag])
            self.assertIsNone(self.target()[0])
            self.states[1].symmetric_difference_update([flag])
        self.nodes[1].get_process_id.return_value = 99
        self.assertIsNone(self.target()[0])

    def test_dismissal_never_authorizes_actions(self):
        with self.assertRaises(ProbeError):
            X11Guard(object.__new__(MenuDismissal))

    def test_focus_change_and_closing_branch_end_tracking(self):
        display = Mock()
        layer = Layer(display, self.api)
        layer.engaged = True
        layer.owner = 1
        layer.request = {"pid": 42}
        display.get_input_focus.return_value.focus.id = 2
        self.assertFalse(layer.follow_menu())
        display.get_input_focus.return_value.focus.id = 1
        layer.step = (3, 3)
        layer.chain = self.nodes
        layer.native = Mock()
        with patch("skyfall.linux_ink.resolve", return_value=(self.nodes, "Menu")), \
                patch("skyfall.linux_ink.menu_target", return_value=(2, [1, 2, 3, 4], 2)):
            self.assertFalse(layer.follow_menu())

from dataclasses import replace
import json
from pathlib import Path
import unittest

from skyfall.config import load_config
from benchmarks.safety_lab import exercise
from skyfall.safety import Action, BargeIn, Blocked, Control, Fixture, RISK, Sandbox

ROOT = Path(__file__).resolve().parents[1]
SAFETY = load_config(ROOT / "config.yaml")["safety"]
ACTIVATE = dict(op="activate", risk="ui_nav", target="focus", window="test", revision=0)
SAVE = dict(op="save_fixture", risk="file_write", target="save", window="test", revision=1)
GRANTS = {"ui_nav", "file_write"}


class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.initial = Fixture("test", (Control("focus", False, tree=True, shortcut=True),
                                        Control("save", False, shortcut=True, safe_roi=(8, 8))))
        self.box = Sandbox(self.initial, SAFETY)

    def test_schema_agrees_with_runtime_risk_map(self):
        schema = json.loads((ROOT / "skyfall/action.schema.json").read_text())
        pairs = [r["properties"] for r in schema["oneOf"]]
        self.assertEqual({p["op"]["const"]: p["risk"]["const"] for p in pairs}, RISK)
        self.assertEqual(set(schema["required"]), set(ACTIVATE))
        self.assertFalse(schema["additionalProperties"])

    def test_malformed_and_downgraded_actions(self):
        for change in (dict(risk="read"), dict(text="secret"), dict(revision=True),
                       dict(target="../a"), dict(target="field\n"), dict(op="shell")):
            with self.assertRaises(Blocked):
                Action.parse({**ACTIVATE, **change})
        with self.assertRaises(Blocked):
            self.box.run([ACTIVATE] * 9)
        with self.assertRaises(Blocked):
            self.box.run([{**ACTIVATE, "op": "request_privilege", "risk": "registry_or_sudo"}],
                         dry_run=False, grants={"registry_or_sudo"})

    def test_dry_run_never_mutates_or_caches(self):
        self.assertEqual(self.box.run([ACTIVATE, SAVE], remember="save"), ["tree", "shortcut"])
        self.assertIs(self.box.state, self.initial)
        self.assertFalse(self.box.skills)
        with self.assertRaisesRegex(Blocked, "grant"):
            self.box.run([ACTIVATE, SAVE], dry_run=False, grants={"ui_nav"})
        self.assertIs(self.box.state, self.initial)

    def test_stale_second_action_rolls_back_first(self):
        with self.assertRaisesRegex(Blocked, "stale"):
            self.box.run([ACTIVATE, {**SAVE, "revision": 0}], dry_run=False, grants=GRANTS)
        self.assertEqual(self.box.state, self.initial)

    def test_first_esc_expires_double_esc_latches(self):
        stop = BargeIn(350)
        stop.escape(now=0)
        stop.escape(now=0.5)
        stop.check()
        stop.escape(now=0.8)
        with self.assertRaisesRegex(Blocked, "cancelled"):
            stop.check()

    def test_physical_input_during_second_action(self):
        box = self.box

        class CancelOnSave:
            hidden = False

            def show(self, target, route):
                if target == "save":
                    box.stop.physical_input()

            def hide(self):
                self.hidden = True

        box.overlay = CancelOnSave()
        with self.assertRaisesRegex(Blocked, "cancelled"):
            box.run([ACTIVATE, SAVE], dry_run=False, grants=GRANTS, remember="save")
        self.assertTrue(box.overlay.hidden)
        self.assertIs(box.state, self.initial)
        self.assertFalse(box.skills)
        with self.assertRaisesRegex(Blocked, "cancelled"):
            box.run([ACTIVATE])

    def test_protected_unknown_ambiguous_or_oversize_blocked(self):
        for controls in [(Control("focus", p, True, True, (64, 64)),) for p in (True, None)] + [
            (Control("focus", False, safe_roi=(512, 513)),),
            (self.initial.controls[0],) * 2, (),
        ]:
            self.box.state = replace(self.initial, controls=controls)
            with self.assertRaises(Blocked):
                self.box.run([ACTIVATE])

    def test_zero_token_replay_rechecks_state_and_permission(self):
        self.box.run([ACTIVATE, SAVE], dry_run=False, grants=GRANTS, remember="demo")
        self.assertTrue(self.box.state.saved)
        with self.assertRaisesRegex(Blocked, "stale"):
            self.box.replay("demo")
        self.box.state = self.initial
        with self.assertRaisesRegex(Blocked, "grant"):
            self.box.replay("demo", dry_run=False)
        self.assertEqual(self.box.replay("demo", dry_run=False, grants=GRANTS), ["tree", "shortcut"])
        self.assertTrue(self.box.state.saved)

    def test_repeated_lab_fixtures(self):
        rows = []
        exercise(SAFETY, 3, rows.append)
        self.assertEqual([r["route"] for r in rows], ["tree", "shortcut", "roi"] * 3)

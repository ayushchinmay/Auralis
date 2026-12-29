"""KiCad menu navigation can open a tool but never authorize actions in it."""

from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import navigation, voice
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError


class KiCadTools(TestCase):
    def test_questions_and_spoken_aliases_choose_the_right_editor(self):
        words = voice.vocabulary(False, ask=True, browser="named")
        for text, app, key in (
            (words["where are the footprint libraries in key cad"], "pcbnew", "footprints"),
            (words["open symbol libraries in key cad schematic"], "eeschema", "symbollibs"),
            ("Where can I manage my footprint libraries in KiCad PCB Editor?", "pcbnew", "footprints"),
            ("Where can I browse footprints in KiCad PCB Editor?", "pcbnew", "footbrowser"),
            ("Where can I manage symbol libraries in KiCad Schematic Editor?", "eeschema", "symbollibs"),
            ("Where can I browse symbols in KiCad Schematic Editor?", "eeschema", "symbolbrowser"),
            ("Where is the DRC rule editor in KiCad?", "pcbnew", "ruleeditor"),
            ("Where are the router settings in KiCad?", "pcbnew", "routersettings"),
            ("Where can I manage zones in KiCad PCB Editor?", "pcbnew", "zones"),
            ("Open schematic setup in KiCad Schematic Editor", "eeschema", "schematicsetup"),
            ("Open keyboard shortcuts in KiCad Schematic Editor", "eeschema", "hotkeys"),
        ):
            with self.subTest(text=text):
                self.assertEqual(navigation.named_app(text), app)
                self.assertEqual(navigation.plan(text, app + ".exe"), ((app, key),))
                self.assertEqual(navigation.cost(((app, key),)), 2)

    def test_shared_destinations_require_the_editor(self):
        named = voice.vocabulary(False, ask=True, browser="named")
        for subject in ("keyboard shortcuts", "design block libraries"):
            words = "where are the " + subject + " in key cad"
            self.assertNotIn(words, named)
            self.assertEqual(navigation.named_app(named[words + " p c b editor"]), "pcbnew")
        for text, key in (("Open library paths", "kicadpaths"), ("Open design block libraries", "blocklibs"),
                          ("Open the hotkey list", "hotkeys")):
            self.assertIsNone(navigation.named_app(text + " in KiCad"))
            for app in ("pcbnew", "eeschema"):
                self.assertEqual(navigation.plan(text, app + ".exe"), ((app, key),))

    def test_wrong_app_changes_and_subsequent_actions_are_refused(self):
        for text in ("Open the symbol library browser", "Open footprint libraries then preferences",
                     "Where are my libraries?", "Update footprints from library", "Edit design rules",
                     "Open footprint libraries and press OK", "Remove footprint libraries",
                     "Open library paths in KiCad Schematic Editor", "Run DRC", "Open the scripting console"):
            self.assertFalse(navigation.plan(text, "pcbnew.exe"), text)
        self.assertFalse(navigation.plan("Open footprint libraries", "eeschema.exe"))
        self.assertFalse(navigation.plan("Open schematic setup then symbol libraries", "eeschema.exe"))

    def guard(self, key="footprints", *, sent=True):
        marker = Mock()
        marker.is_set.return_value = sent
        guard = navigation._KiCadGuard((80, 4), ApprovalStop(), 4, 23, marker, key)
        guard.signal = Mock()
        return guard

    def test_popup_identity_requires_same_process_thread_and_expected_owner(self):
        with patch("skyfall.named_window.Desktop") as factory:
            desktop = factory.return_value
            desktop.visible.return_value = desktop.enabled.return_value = True
            for key, cls, owner in (("footprints", "#32770", 4), ("symbolbrowser", "wxWindowNR", None)):
                guard = self.guard(key)
                for pid, thread, name, parent, ok in (
                    (23, 7, cls, owner, True), (99, 7, cls, owner, False), (23, 9, cls, owner, False),
                    (23, 7, "Other", owner, False), (23, 7, cls, 14, False)):
                    def identity(hwnd, out):
                        out._obj.value = 23 if hwnd == 4 else pid
                        return 7 if hwnd == 4 else thread

                    desktop.identity.side_effect = identity
                    desktop.window_class.side_effect = lambda h, out, size: setattr(out, "value", name) or len(name)
                    desktop.owner.return_value = parent
                    self.assertEqual(guard._candidate(8), ok)

    def test_input_before_or_after_focus_and_wrong_windows_cancel(self):
        for tick, sent, valid in ((81, True, True), (80, False, True), (80, True, False)):
            guard = self.guard(sent=sent)
            guard.sample = lambda: (tick, 8)
            guard._candidate = Mock(return_value=valid)
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                guard.check()
            self.assertTrue(guard.stop.is_set())
            guard.signal.set.assert_called_once()
            if not sent or tick != 80:
                guard._candidate.assert_not_called()
        guard = self.guard()
        guard._candidate = Mock(return_value=True)
        guard.sample = Mock(side_effect=[(80, 8), (81, 8)])
        guard.check()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            guard.result("opened 8")

    def test_focus_alone_cannot_confirm_a_request_or_authorize_another_window(self):
        for reply, expected in (("opened 8", "opened"), ("opened 9", "verify"), ("present", "verify"),
                                ("opened", "verify"), ("opened 4", "verify")):
            guard = self.guard()
            guard._candidate = Mock(return_value=True)
            guard.sample = Mock(side_effect=[(80, 8), (80, 8), (80, 9)])
            guard.check()
            self.assertEqual(guard.result(reply), expected)
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                guard.check()
            guard._candidate.assert_called_once_with(8)

"""A display question can authorize a preview, never a write by itself."""
from contextlib import nullcontext
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import chrome_appearance, code_appearance, display_turn as turn, voice
from skyfall.ask import Workspace
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError


TOKEN = "a" * 64


class DisplayTurnTests(TestCase):
    def setUp(self):
        self.work = Workspace(Mock(config={"safety": {"max_batch": 8}}))
        self.work.pid, self.work.handle, self.work.writable = 34, 87, True
        self.work.check = Mock()
        self.work.check.image_name.return_value = "Code.exe"
        self.work.check.image_path.return_value = turn.CODE
        self.boundary = (22, 87)
        self.stop = ApprovalStop()
        self.guard = Mock(boundary=self.boundary)
        self.guard.signal.key = "1" * 32
        self.enterContext(patch.object(turn.named_window, "Desktop"))
        self.enterContext(patch.object(turn.named_window, "focus_window"))
        self.enterContext(patch.object(turn.launch, "executable",
                                       side_effect=lambda app, _: nullcontext(Path(app + ".exe"))))
        self.pipe, self.receive = BytesIO(), Mock()
        child = SimpleNamespace(stdin=self.pipe)
        for module in (turn, chrome_appearance, code_appearance):
            for name, value in (("os", SimpleNamespace(name="nt")),
                                ("DispatchGuard", Mock(return_value=nullcontext(self.guard))),
                                ("compiled_helper", Mock(return_value=nullcontext("helper"))),
                                ("helper_process", Mock(return_value=nullcontext((child, self.receive))))):
                self.enterContext(patch.object(module, name, value))

    def read(self, *replies, image=turn.CODE):
        self.work.check.image_name.return_value = image.upper()
        self.work.check.image_path.return_value = image
        self.receive.side_effect = replies
        text = "Is the minimap on?" if image == turn.CODE else "Is the Home button on?"
        return self.work.check_display(text, boundary=self.boundary, stop=self.stop).outcome

    def approve(self, text, approval):
        return self.work.change_checked(text, approval, boundary=self.boundary, stop=self.stop).outcome

    def test_only_single_setting_in_matching_app(self):
        for app, keys in ((turn.CODE, ("minimap", "breadcrumbs", "sticky")),
                          (turn.CHROME, ("bar", "home", "recent", "groups"))):
            for text, key in zip(turn.SPOKEN[app], keys):
                self.assertEqual(turn.question(text, app), key)
                self.assertIsNone(turn.question(text, "explorer.exe"))
            for text in ("Is password saving on?", "Check the bookmarks bar and minimap",
                         "Turn it off then close", "Show it\n", "Hide it?", "Turn it on in Chrome"):
                self.assertIsNone(turn.question(text, app))
                self.assertIsNone(turn.follow(text, app))
        self.assertIsNone(turn.follow("Show it on new tabs only", turn.CODE))

    def test_offline_grammar_is_scoped_and_all_phrases_resolve(self):
        for app, other in ((turn.CODE, turn.CHROME), (turn.CHROME, turn.CODE)):
            commands = voice.vocabulary(False, ask=True, browser=app)
            voice.grammar_frame(commands)
            for phrase in (*turn.SPOKEN[app], *turn.FOLLOW):
                with self.subTest(phrase=phrase):
                    self.assertEqual(commands[phrase.lower()], phrase)
                    self.assertTrue(turn.question(phrase, app) or turn.follow(phrase, app))
                    self.assertIsNone(turn.question(phrase, other))
            self.assertIsNone(turn.question("Is my minimap enabled and my Home button on?", app))
            self.assertIsNone(turn.follow("Disable it and close the app", app))
        for app in ("named", "msedge.exe"):
            commands = voice.vocabulary(False, ask=True, browser=app)
            self.assertFalse(set(phrase.lower() for phrase in turn.FOLLOW) & commands.keys())

    def test_natural_question_and_review_only_speech(self):
        from skyfall.panel import Panel
        self.assertEqual(turn.question("Is my minimap enabled in VS Code?", turn.CODE), "minimap")
        self.assertEqual(turn.question("Please check my bookmarks bar", turn.CHROME), "bar")
        self.assertEqual(turn.question("Is my Home button visible?", turn.CHROME), "home")
        self.assertEqual(turn.follow("Switch it off", turn.CODE), "hide")
        self.assertEqual(turn.follow("Enable it", turn.CHROME), "show")
        commands = voice.vocabulary(False, ask=True, browser=turn.CODE)
        self.assertEqual(voice.decode_natural(b"match 50 disable it", commands, 80, True), (None, False))
        for words in ("is my minimap enabled", "turn it off", "switch it on"):
            text, review = voice.decode_natural(f"match 82 {words}".encode(), commands, 80, True)
            self.assertEqual((text, review), (commands[words], True))
            panel = Mock()
            Panel.voice_draft(panel, voice.Draft(text, "draft", 800, 20, True, review))
            panel.text.set.assert_called_once_with(text)
            panel.preview_display.assert_not_called()
            panel.open_destination.assert_not_called()
            panel.dispatch.assert_not_called()

    def test_read_only_and_one_use_preview(self):
        self.assertEqual(self.read(f"observed minimap 1 {TOKEN}", None), "present")
        self.assertEqual(self.pipe.getvalue(), b"read minimap\n")
        self.receive.assert_called_with(cancelled=self.stop, eof=True)
        grant = turn.review(self.work, "Turn it off", turn.CODE)
        self.assertEqual(grant, (self.work.display_reading, 0))
        with patch.object(self.work, "code_appearance") as change:
            self.approve("Hide it", grant)
            self.assertEqual(change.call_args.kwargs["checked"], grant)
            self.assertEqual(self.approve("Hide it", grant), "stale")
            change.assert_called_once()

    def test_wrong_read_or_incomplete_exit_cannot_reuse_prior_check(self):
        for response in (f"observed sticky 1 {TOKEN}", "observed minimap 1 invalid",
                         f"observed minimap 2 {TOKEN}", f"observed minimap 1 {TOKEN}"):
            self.assertEqual(self.read(f"observed minimap 1 {TOKEN}", None), "present")
            self.assertEqual(self.read(response, ProbeError("native_incomplete")), "unavailable")
            self.assertIsNone(self.work.display_reading)
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.read(ProbeError("tabs_cancelled"))

    def test_window_lease_age_and_control_are_bound(self):
        self.read(f"observed minimap 1 {TOKEN}", None)
        row = self.work.display_reading
        with patch.object(turn, "monotonic", return_value=row.created + 120):
            self.assertIsNone(turn.review(self.work, "Hide it", turn.CODE))
        for fields in (dict(lease=Mock()), dict(handle=88), dict(pid=19), dict(value=True),
                       dict(key="home"), dict(identity=None), dict(image=turn.CHROME)):
            self.work.display_reading = replace(row, **fields)
            self.assertIsNone(turn.review(self.work, "Hide it", turn.CODE))
        self.work.display_reading = replace(row)
        self.assertEqual(self.approve("Hide it", (row, 0)), "stale")
        self.work.display_reading = row
        self.assertEqual(self.approve("Show it", (row, 0)), "stale")
        self.assertEqual(self.pipe.getvalue(), b"read minimap\n")

    def test_bookmarks_bar_has_three_distinct_values(self):
        self.read(f"observed home 1 {TOKEN}", None, image=turn.CHROME)
        self.assertIsNone(turn.review(self.work, "Show it on new tabs only", turn.CHROME))
        self.work.display_reading = replace(self.work.display_reading, key="bar")
        for value, text in enumerate(("Show it", "Show it on new tabs only", "Hide it")):
            self.assertEqual(turn.review(self.work, text, turn.CHROME)[1], value)

    def test_changed_snapshot_blocks_native_acknowledgement(self):
        for app, key, reply in ((turn.CODE, "minimap", "ready " + "f"*64 + " 1"),
                                (turn.CHROME, "home", f"ready home:{TOKEN}:0")):
            self.pipe.seek(0)
            self.pipe.truncate()
            self.read(f"observed {key} 1 {TOKEN}", None, image=app)
            self.receive.side_effect = [reply]
            grant = turn.review(self.work, "Turn it off", app)
            self.assertEqual(self.approve("Turn it off", grant), "stale")
            self.assertEqual(self.pipe.getvalue(), f"read {key}\nfollow {key} 0 1 {TOKEN}\n".encode())
            self.assertIsNone(self.work.display_reading)
            self.assertNotIn(TOKEN, str(self.work.session.run.emit.call_args_list))

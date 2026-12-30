"""An app's menu may lead to one settings dialog. Never trust proposed arbitrary commands."""
from dataclasses import replace
from io import BytesIO
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import page_goals, page_intent, tree_goals, voice
from skyfall.menu_preferences import DialogRef, MenuGuard
from skyfall.ollama import ProbeError


class MenuRequests(TestCase):
    def test_dialog_only_requires_specific_request_and_picked_editor(self):
        words = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        for text in (words["open preferences"], "Where are the app settings?", "Show me application options"):
            goal = tree_goals.request(text, "Mixer.exe")
            self.assertEqual(goal, tree_goals.Dialog())
            self.assertEqual(tree_goals.request(tree_goals.menu_command(goal), "Mixer.exe"), goal)
            for image in (None, "chrome.exe", "powershell.exe", "Code.exe", "audacity.exe", "pcbnew.exe"):
                self.assertIsNone(tree_goals.request(text, image))
        for text in ("Open Windows settings", "Open preferences and save", "Now open preferences"):
            self.assertIsNone(tree_goals.request(text, "Mixer.exe"))

    def test_explicit_menu_and_deterministic_replay(self):
        for group in page_goals._GROUPS:
            goal = page_goals.Search(group)
            self.assertEqual(tree_goals.request(tree_goals.menu_command(goal), "Editor.exe"), goal)
        for text in ("Open preferences and find the buffer size", "Open settings then show me buffer size",
                     "Open app options to change the buffer size"):
            self.assertEqual(tree_goals.request(text, "Mixer.exe").labels[0], "buffer size")
        exact = tree_goals.request("Open settings and find the Routing page", "Mixer.exe")
        self.assertEqual(exact.labels, ("routing",))
        self.assertEqual(tree_goals.request(tree_goals.menu_command(exact), "Mixer.exe"), exact)
        self.assertIsNone(tree_goals.menu_body("Where can I change the buffer size?", "Mixer.exe"))
        self.assertEqual(tree_goals.request("Open preferences to reduce audio latency", "Mixer.exe").labels[0],
                         "buffer size")

    def test_open_and_follow_exact_settings_path(self):
        words = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        text = words["open preferences and find the colors page under display"]
        for command, labels in ((text, ("display", "colors")),
                                ("Open settings then open the Units page under Display under Layout",
                                 ("layout", "display", "units"))):
            goal = tree_goals.request(command, "Mixer.exe")
            self.assertEqual(goal, tree_goals.Goal(labels))
            self.assertEqual(tree_goals.request(tree_goals.menu_command(goal), "Mixer.exe"), goal)
            for image in (None, "chrome.exe", "pcbnew.exe", "powershell.exe", "audacity.exe"):
                self.assertIsNone(tree_goals.request(command, image))
        for suffix in ("Display and save", "Security", "Passwords", "Display then reset", "Display > Colors"):
            self.assertIsNone(tree_goals.request("Open preferences and find the Colors page under " + suffix,
                                                 "Mixer.exe"))

    def test_no_menu_without_a_compatible_picked_target(self):
        text = "Open preferences and find the buffer size"
        for image in (None, "", "chrome.exe", "editor.exe.exe", "bitwarden.exe", "powershell.exe",
                      "systemsettings.exe", "word.exe.exe", "pcbnew.exe", "eeschema.exe", "Code.exe"):
            self.assertIsNone(tree_goals.request(text, image), image)
        for text in ("Open preferences and find the password page",
                     "Open preferences and find the Hotkeys page then press OK",
                     "Open settings and find the Security page", "Open settings and reset all preferences",
                     "Open settings to enable the microphone", "Open preferences and find audio devices and save",
                     "Open preferences to change the audio buffer and exit",
                     "Open preferences and find the settings tree audio > devices"):
            self.assertIsNone(tree_goals.request(text, "Mixer.exe"), text)

    def test_follow_up_requires_picked_target_and_known_intent(self):
        speech = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        for words, label in (("now find the fonts page", "fonts"), ("now find audio devices", "audio devices"),
                             ("now find the colors page under display", "display")):
            self.assertTrue(tree_goals.is_continuation(speech[words]))
            self.assertEqual(tree_goals.request(speech[words], "Mixer.exe").labels[0], label)
            self.assertIsNone(tree_goals.menu_body(speech[words], "Mixer.exe"))
            for image in (None, "chrome.exe", "audacity.exe", "pcbnew.exe", "pwsh.exe"):
                self.assertIsNone(tree_goals.request(speech[words], image))
        self.assertTrue(tree_goals.request("Now show me the playback offset setting", "Mixer.exe").control)
        for text in ("Now find audio devices and save", "Now open settings and find audio devices",
                     "Now open the password page", "Now find my secret", "Now open a browser",
                     "Now find the units page under security", "Now change the sample rate"):
            self.assertIsNone(tree_goals.request(text, "Mixer.exe"), text)

    def test_speech_for_picked_desktop_only(self):
        words = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        key = "open preferences to reduce audio latency"
        self.assertEqual(tree_goals.request(words[key], "Mixer.exe").labels[0], "buffer size")
        self.assertEqual(tree_goals.request(words["open preferences to reduce latency for audio recordings"],
                                             "Mixer.exe").labels[0], "buffer size")
        self.assertIsInstance(tree_goals.request(words["open preferences to adjust buffering for audio recordings"],
                                                  "Mixer.exe"), page_intent.Purpose)
        self.assertNotIn(key, voice.vocabulary(False, ask=True, browser="named"))


class MenuController(TestCase):
    def setUp(self):
        self.d = Mock()
        self.d.owner.return_value = 0
        self.d.enabled.return_value = self.d.shown.return_value = True
        self.child = SimpleNamespace(stdin=BytesIO())
        self.stop = Event()
        self.guard = MenuGuard((60, 70), self.stop, self.d, 45, 80)

    def exchange(self, lines, *, limit=6, progress=None, locate=False):
        def verify():
            if self.stop.is_set():
                raise ProbeError("tabs_cancelled")
        replies = iter(lines)
        return self.guard.exchange(self.child, lambda **kw: next(replies), limit, verify, progress, locate=locate)

    def test_close_empty_heading_before_another_and_keep_budget_for_page(self):
        commands = ["expand tools", "collapse tools", "expand edit", "invoke preferences", "dispatched"]
        self.assertEqual(self.exchange(commands, limit=5, locate=True), (None, 1))
        self.assertEqual(self.child.stdin.getvalue().splitlines(), [b"locate 5", b"go", b"go", b"go", b"go"])
        self.assertEqual(self.guard.command, "preferences")
        self.assertEqual(self.guard.heading, "edit")

    def test_submenu_reserves_a_page_move_and_caches_only_the_heading(self):
        commands = ["expand file", "submenu preferences", "invoke settings", "dispatched"]
        self.assertEqual(self.exchange(commands, limit=4), (None, 1))
        self.assertEqual(self.guard.command, "settings")
        self.assertEqual(self.guard.heading, "file")

    def test_custom_settings_search_backtracks_and_exposes_only_fixed_progress(self):
        captions = []
        script = ["scan 1", "return 1", "scan 1", "scan 2", "invoke application preferences", "dispatched"]
        result = self.exchange(script, limit=8, progress=lambda i, n, label: captions.append(label))
        self.assertEqual(result, (None, 3))
        self.assertEqual(captions, ["Checking app menu", "Closing app menu", "Checking app menu",
                                    "Checking submenu", "Opening Preferences"])
        self.assertEqual(self.child.stdin.getvalue().splitlines(), [b"menu 8"] + [b"go"]*5)
        self.assertIsNone(self.guard.heading)
        self.assertEqual(self.guard.command, "preferences")

    def test_discovery_below_a_known_branch_keeps_only_the_known_heading(self):
        replies = ["expand tools", "submenu options", "scan 3", "invoke application settings", "dispatched"]
        self.assertEqual(self.exchange(replies, limit=6), (None, 2))
        self.assertEqual((self.guard.heading, self.guard.command), ("tools", "settings"))

    def test_empty_scan_requires_all_returns_before_failure(self):
        self.assertEqual(self.exchange(["scan 1", "scan 2", "return 2", "return 1", "exhausted"]),
                         ("menu_exhausted", 0))
        self.assertIsNone(self.guard.command)
        self.assertEqual(self.exchange(["scan 1", "return 1", "budget"], limit=3), ("menu_limit", 0))

    def test_scan_budget_can_cover_a_four_level_hit_or_a_complete_return(self):
        path = ["scan 1", "scan 2", "scan 3", "scan 4"]
        self.assertEqual(self.exchange(path + ["return 4", "return 3", "return 2", "return 1", "exhausted"],
                                       limit=8), ("menu_exhausted", 0))
        self.assertEqual(self.exchange(path + ["invoke application options", "dispatched"], limit=8), (None, 3))

    def test_order_hint_bound_to_verified_dialog_connection_and_time(self):
        lease = object()
        a, b, c = ("~" + name*32 for name in "abc")
        self.guard.order_menus(lease, None)
        steps = [f"scan 1 {a}", "return 1", f"scan 1 {b}", f"scan 2 {c}",
                 "invoke application options", "dispatched"]
        self.assertEqual(self.exchange(steps, limit=8), (None, 3))
        with patch.object(self.guard, "check_dialog", side_effect=ProbeError("tabs_stale")):
            with self.assertRaisesRegex(ProbeError, "tabs_stale"):
                self.guard.verified_trail(lease)
        with patch.object(self.guard, "check_dialog"):
            hint = self.guard.verified_trail(lease)
        self.assertEqual(hint.tags, (b, c))
        self.assertNotIn(hint.scope, repr(hint))
        other = MenuGuard((60, 70), self.stop, self.d, 45, 80)
        for stale in (replace(hint, created=hint.created - 121), replace(hint, created=hint.created + 120),
                      replace(hint, editor=900), replace(hint, pid=7), replace(hint, lease=object()),
                      replace(hint, scope="name"), replace(hint, tags=(a, a)), replace(hint, created=None),
                      replace(hint, tags=("private menu",))):
            other.order_menus(lease, stale)
            self.assertEqual(other.prior, ())
            self.assertNotEqual(other.scope, hint.scope)
        other.order_menus(lease, hint)
        self.assertEqual((other.scope, other.prior), (hint.scope, (b, c)))
        self.assertIsNone(other.command)

    def test_scoped_search_rejects_missing_or_repeated_identifiers(self):
        tag = "~" + "a"*32
        for lines in (["scan 1"], ["scan 1 private"], [f"scan 1 {tag}", f"scan 2 {tag}"]):
            self.guard.order_menus(object(), None)
            with self.assertRaisesRegex(ProbeError, "tabs_unverified"):
                self.exchange(lines)
            self.assertIsNone(self.guard.command)

    def test_scan_rejects_unqualified_commands_wrong_depth_and_overspending(self):
        for lines, limit, allowed in (
            (["scan 1", "invoke options"], 5, 1),
            (["scan 1", "invoke application reset"], 5, 1),
            (["scan 1", "expand tools"], 5, 1),
            (["scan 1", "submenu settings"], 5, 1),
            (["scan 1", "scan 2", "return 1"], 5, 2),
            (["scan 1", "dispatched"], 5, 1),
            (["scan 1", "exhausted"], 5, 1),
            (["scan 1", "return 1", "invoke application settings"], 5, 2),
            (["expand edit", "scan 1"], 6, 1),
            (["expand edit", "scan 2", "return 2", "invoke options"], 6, 3),
            (["inspect toolbar", "scan 1"], 6, 1),
            (["scan 2"], 6, 0),
            (["scan 1 private"], 6, 0),
            (["scan 1", "scan 2"], 3, 1),
            (["expand tools", "scan 2"], 3, 1),
            (["scan 1", "scan 2", "scan 3", "scan 4", "scan 5"], 8, 4),
        ):
            with self.subTest(lines=lines):
                self.child.stdin = BytesIO()
                with self.assertRaisesRegex(ProbeError, "tabs_unverified"):
                    self.exchange(lines, limit=limit)
                self.assertEqual(self.child.stdin.getvalue().splitlines()[1:], [b"go"] * allowed)
                self.assertIsNone(self.guard.command)

    def test_stop_at_discovered_application_command_withholds_invocation(self):
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.exchange(["scan 1", "invoke application options"],
                          progress=lambda i, *_: self.stop.set() if i == 2 else None)
        self.assertIsNone(self.guard.command)
        self.assertEqual(self.child.stdin.getvalue(), b"menu 6\ngo\n")

    def test_verified_heading_is_only_an_order_hint(self):
        self.guard.preferred = "edit"
        self.assertEqual(self.exchange(["expand tools", "invoke options", "dispatched"], limit=3), (None, 1))
        self.assertEqual(self.child.stdin.getvalue().splitlines(), [b"menu 3 edit", b"go", b"go"])
        self.assertEqual(self.guard.heading, "tools")

    def test_shared_channel_stays_open_and_charges_menu_steps(self):
        receive = Mock(side_effect=["expand tools", "invoke preferences", "dispatched"])
        def verify():
            if self.guard.command:
                self.guard.destination = 88
                self.guard.boundary = (60, 88)
                self.d.enabled.return_value = False
        with (patch("skyfall.menu_preferences.helper_process") as spawn,
              patch.object(self.guard, "check_dialog") as check, patch.object(self.guard, "dwell")):
            result = self.guard.enter(None, None, 5, verify, None, channel=(self.child, receive))
        self.assertEqual(result, (None, 3))
        self.assertEqual(check.call_count, 2)
        self.assertEqual(self.child.stdin.getvalue(), b"menu 5\ngo\ngo\n")
        spawn.assert_not_called()

    def test_cancel_after_dispatch_blocks_dialog_handoff(self):
        receive = Mock(side_effect=["inspect edit", "invoke preferences", "dispatched"])
        def verify():
            if self.guard.command:
                raise ProbeError("tabs_cancelled")
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.guard.enter(None, None, 4, verify, None, channel=(self.child, receive))
        self.assertNotIn(b"bind", self.child.stdin.getvalue())

    def test_reject_invalid_heading_before_contacting_helper(self):
        for hint in ("settings\ninvoke options", "send", "View", "", 1):
            self.guard.preferred = hint
            with self.assertRaises(ProbeError):
                self.exchange(["missing"])
        self.assertEqual(self.child.stdin.getvalue(), b"")

    def test_no_active_fallback_after_a_menu_step(self):
        self.assertEqual(self.exchange(["missing"], locate=True, limit=1), ("menu_missing", 0))
        self.assertEqual(self.exchange(["budget"], locate=True, limit=2), ("budget", 0))
        self.assertEqual(self.exchange(["expand edit", "collapse edit", "budget"], limit=4), ("menu_limit", 0))
        self.assertEqual(self.exchange(["expand tools", "collapse tools", "exhausted"]), ("menu_exhausted", 0))
        self.assertIsNone(self.guard.command)
        self.assertIsNone(self.guard.heading)

    def test_two_submenus_recheck_progress_and_reserve_page(self):
        steps = []
        commands = ["expand tools", "submenu options", "submenu settings", "invoke preferences", "dispatched"]
        self.assertEqual(self.exchange(commands, limit=5, progress=lambda i, n, s: steps.append(s)), (None, 1))
        self.assertEqual(steps, ["Opening Tools", "Opening Tools → Options",
                                 "Opening Tools → Options → Settings", "Opening Preferences"])
        self.assertEqual(self.guard.heading, "tools")

    def test_no_overlapping_repeated_unrelated_or_over_budget_dispatch(self):
        for commands, limit, permitted in (
            (["submenu options"], 6, 0),
            (["inspect tools", "submenu settings"], 6, 1),
            (["expand tools", "submenu reset"], 6, 1),
            (["expand tools", "submenu options"], 3, 1),
            (["expand tools", "submenu options", "submenu options"], 6, 2),
            (["expand tools", "submenu options", "submenu preferences"], 4, 2),
            (["expand tools", "submenu options", "submenu settings", "submenu preferences"], 8, 3),
            (["expand tools", "expand edit"], 6, 1),
            (["expand tools", "collapse edit"], 6, 1),
            (["expand tools", "missing"], 6, 1),
            (["expand tools", "collapse tools", "expand tools"], 6, 2),
            (["expand file", "invoke save"], 5, 1),
            (["expand help"], 5, 0),
            (["inspect tools", "expand tools"], 6, 1),
            (["expand settings", "collapse settings", "invoke preferences"], 5, 2),
            (["expand edit"], 2, 0),
            (["inspect toolbar"], 2, 0),
            (["expand edit", "collapse edit", "expand tools"], 4, 2),
        ):
            with self.subTest(commands=commands):
                self.child.stdin = BytesIO()
                with self.assertRaisesRegex(ProbeError, "tabs_unverified"):
                    self.exchange(commands, limit=limit, locate=True)
                self.assertEqual(self.child.stdin.getvalue().splitlines().count(b"go"), permitted)

    def test_stop_during_discovery_does_not_collapse_or_invoke(self):
        def interrupt(step, total, title):
            if step == 2:
                self.stop.set()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.exchange(["expand edit", "collapse edit", "expand tools"], progress=interrupt)
        self.assertEqual(self.child.stdin.getvalue().splitlines(), [b"menu 6", b"go"])
        self.assertIsNone(self.guard.heading)

    def test_charge_for_route_and_invocation(self):
        steps = []
        result = self.exchange(["inspect edit", "invoke preferences", "dispatched"],
                               progress=lambda n, _, label: steps.append(label))
        self.assertEqual(result, (None, 4))
        self.assertEqual(self.guard.command, "preferences")
        self.assertEqual(steps, ["Checking Edit", "Opening Preferences"])
        self.assertEqual(self.child.stdin.getvalue().splitlines(), [b"menu 6", b"go", b"go"])

    def test_native_submenu_with_one_settings_category(self):
        steps = []
        self.assertEqual(self.exchange(["inspect file preferences", "invoke settings", "dispatched"],
                                       limit=3, progress=lambda n, _, label: steps.append(label)), (None, 1))
        self.assertEqual(steps, ["Checking File → Preferences", "Opening Settings"])
        self.assertEqual(self.guard.command, "settings")
        self.assertIsNone(self.guard.heading)

    def test_two_native_categories_need_only_one_inspection_and_one_invocation(self):
        steps = []
        result = self.exchange(["inspect file preferences options", "invoke settings", "dispatched"],
                               limit=3, progress=lambda n, _, label: steps.append(label))
        self.assertEqual(result, (None, 1))
        self.assertEqual(steps, ["Checking File → Preferences → Options", "Opening Settings"])
        self.assertEqual(self.child.stdin.getvalue().splitlines(), [b"menu 3", b"go", b"go"])

    def test_discovered_native_command_is_bound_to_the_inspection(self):
        for command in ("preferences", "options", "settings"):
            with self.subTest(command=command):
                steps = []
                self.guard = MenuGuard((60, 70), self.stop, self.d, 45, 80)
                self.child.stdin = BytesIO()
                lines = [f"inspect application {command}", f"invoke {command}", "dispatched"]
                result = self.exchange(lines, limit=3, locate=True,
                                       progress=lambda n, _, label: steps.append(label))
                self.assertEqual(result, (None, 1))
                self.assertEqual(steps, [f"Checking app {command}", f"Opening {command.title()}"])
                self.assertEqual(self.child.stdin.getvalue().splitlines(), [b"locate 3", b"go", b"go"])
                self.assertIsNone(self.guard.heading)
                self.assertEqual(self.guard.command, command)

    def test_discovered_command_cannot_be_substituted_repeated_or_used_after_stop(self):
        first = "inspect application preferences"
        for lines, moves in ((["inspect application apply"], 0),
                             (["inspect application preferences other"], 0),
                             ([first, "invoke options"], 1), ([first, "dispatched"], 1),
                             ([first, "expand tools"], 1), ([first, first], 1)):
            self.child.stdin = BytesIO()
            with self.assertRaisesRegex(ProbeError, "tabs_unverified"):
                self.exchange(lines)
            self.assertEqual(self.child.stdin.getvalue().splitlines().count(b"go"), moves)
            self.assertIsNone(self.guard.command)
        self.child.stdin = BytesIO()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.exchange([first, "invoke preferences"], progress=lambda n, *_: self.stop.set() if n == 2 else None)
        self.assertEqual(self.child.stdin.getvalue().splitlines(), [b"menu 6", b"go"])
        self.assertIsNone(self.guard.command)

    def test_invalid_action_receives_no_approval(self):
        for lines, allowed in ((["invoke preferences"], 0), (["dispatched"], 0), (["inspect file"], 0),
                               (["inspect file options options"], 0), (["inspect edit options settings preferences"], 0),
                               (["inspect toolbar preferences settings"], 0), (["inspect tools preferences document"], 0),
                               (["inspect file document"], 0), (["inspect file preferences tools"], 0),
                               (["inspect toolbar preferences"], 0), (["inspect file preferences", "invoke save"], 1),
                               (["inspect tools", "invoke apply"], 1), (["inspect tools", "inspect edit"], 1),
                               (["inspect tools", "missing"], 1), (["inspect edit", "dispatched"], 1),
                               (["inspect toolbar", "invoke options", "invoke settings"], 2)):
            with self.subTest(lines=lines):
                self.child.stdin = BytesIO()
                with self.assertRaises(ProbeError):
                    self.exchange(lines)
                self.assertEqual(self.child.stdin.getvalue().splitlines().count(b"go"), allowed)

    def test_reserve_one_page_move_and_honor_interruption(self):
        with self.assertRaises(ProbeError):
            self.exchange(["inspect tools", "invoke preferences"], limit=2)
        self.assertEqual(self.child.stdin.getvalue(), b"")
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.exchange(["inspect tools", "invoke options"], progress=lambda n, *_: self.stop.set() if n == 2 else None)
        self.assertEqual(self.child.stdin.getvalue().splitlines(), [b"menu 6", b"go"])

    def test_dialog_reference_rechecks_identity_caption_and_lease(self):
        thread = 100
        def identity(h, ref):
            ref._obj.value = 45
            return thread
        self.d.identity.side_effect = identity
        self.d.owner.side_effect = lambda h, k: {(80, 6): 91, (91, 4): 80}.get((h, k), 0)
        self.d.enabled.side_effect = lambda h: h == 91
        lease = object()
        with patch("skyfall.menu_preferences._caption", return_value="Preferences") as caption:
            guard = MenuGuard((60, 70), self.stop, self.d, 45, 80)
            ref = DialogRef.capture(guard, lease)
            self.assertTrue(ref.matches(guard, lease))
            self.assertFalse(ref.matches(guard, object()))
            caption.return_value = "Program Preferences"
            self.assertFalse(ref.matches(guard, lease))
            caption.return_value = "Preferences"
            thread = 101
            self.assertFalse(ref.matches(guard, lease))
            thread = 100
            self.d.enabled.return_value = True
            self.d.enabled.side_effect = None
            with self.assertRaises(ProbeError):
                ref.matches(guard, lease)
            self.assertFalse(ref.matches(self.guard, lease))

    def test_transfers_only_after_dispatch_to_correct_popup(self):
        def identity(h, ref):
            ref._obj.value = 45
            return 100
        self.d.identity.side_effect = identity
        self.d.owner.side_effect = lambda h, k: {(80, 6): 91, (91, 4): 80}.get((h, k), 0)
        self.guard.boundary = (60, 80)
        with patch("skyfall.menu_preferences._caption", return_value="Options") as title:
            self.assertFalse(self.guard._allows_focus(91))
            self.guard.command = "preferences"
            self.assertFalse(self.guard._allows_focus(91))
            title.return_value = "Preferences"
            self.assertFalse(self.guard._allows_focus(92))
            self.assertTrue(self.guard._allows_focus(91))
            with self.assertRaises(ProbeError):
                self.guard.check_dialog()
            self.d.enabled.side_effect = lambda h: h == 91
            self.guard.check_dialog()
            title.return_value = "Save changes"
            with self.assertRaises(ProbeError):
                self.guard.check_dialog()
            with self.assertRaises(ProbeError):
                MenuGuard((60,70), self.stop, self.d, 45, 80)

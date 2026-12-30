"""Desktop tab commands use a picked window and a separate, temporary opt-in."""
from queue import SimpleQueue
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import panel, tab_explore, voice


class Value:
    """The StringVar and BooleanVar operations used by the headless controller."""

    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class ExplorePanelTests(TestCase):
    def test_hands_free_panel_scope(self):
        p = self.p
        p.auto_panels, p.reviewed_menu = Value(False), None
        p.text.set("Hide the Output panel")
        p.auto_open.set(True)
        p.open_destination(automatic=True)
        p.work.inspect_menu.assert_called_once()
        p.work.set_panel.assert_not_called()
        p.auto_panels.set(True)
        p.open_destination(preview=True)
        p.open_destination(automatic=True, origin=(17, 34))
        p.work.set_panel.assert_not_called()
        p.open_destination(automatic=True, origin=(17, 33))
        p.work.set_panel.assert_called_once_with(p.text.get(), boundary=(17, 33), stop=p.stop)
        p.text.set("Turn off Dark Mode in the menu")
        p.open_destination(automatic=True)
        self.assertEqual(p.work.inspect_menu.call_count, 2)
        p.work.apply_menu.assert_not_called()
        p.work.set_panel.assert_called_once()

    def test_unnamed_tab_offers_manual_retry_for_the_same_window_and_request(self):
        p = self.p
        phrase = "Where is the Playback tab?"
        p.text.set(phrase)
        p.auto_open.set(True)
        p.work.explore_tabs.return_value = SimpleNamespace(outcome="offer_ocr", title="OCR", detail="Choose")
        self.assertEqual(p.navigation_action(), "Open tab")
        p.open_destination(automatic=True)
        p.work.explore_tabs.assert_called_once()
        self.assertIs(p.work.explore_tabs.call_args.kwargs["ocr_approved"], False)
        self.assertEqual(p.navigation_action(), "Open with OCR")
        self.assertFalse(p.automatic_action())
        p.controls()
        p.tool_toggle.pack_forget.assert_called()
        p.tool_toggle.pack.assert_not_called()
        self.assertTrue(any(c.kwargs.get("text") == "Open with OCR" for c in p.open_button.configure.call_args_list))
        p.open_destination(automatic=True)
        p.work.explore_tabs.assert_called_once()
        p.work.handle += 1
        self.assertEqual(p.navigation_action(), "Open tab")
        p.work.handle -= 1
        p.text.set("Open the Recording tab")
        self.assertEqual(p.navigation_action(), "Open tab")
        p.text.set(phrase)
        p.open_destination()
        self.assertEqual(p.work.explore_tabs.call_args.args, ("open the playback tab using windows ocr",))
        self.assertIs(p.work.explore_tabs.call_args.kwargs["ocr_approved"], True)

    def test_painted_tab_requires_the_manual_button_even_with_auto_open(self):
        p = self.p
        phrase = "Open the Playback tab using Windows OCR"
        p.text.set(phrase)
        p.auto_open.set(True)
        p.ai.set(True)
        self.assertEqual(p.navigation_action(), "Open with OCR")
        self.assertFalse(p.automatic_action())
        p.open_destination(automatic=True)
        self.assertIn("unnamed tab headers", p.message.call_args.args[1])
        p.open_destination(preview=True)
        p.voice_draft(SimpleNamespace(text=phrase))
        p.work.explore_tabs.assert_not_called()
        p.open_destination()
        p.work.explore_tabs.assert_called_once()
        self.assertIs(p.work.explore_tabs.call_args.kwargs["ocr_approved"], True)
        p.target_image = "browserhelper.exe"
        self.assertNotEqual(p.navigation_action(), "Open with OCR")

    def test_ocr_offer_preserves_the_control_and_both_tab_names(self):
        p = self.p
        phrase = "Compare the Mute checkbox on the Playback and Recording tabs"
        p.text.set(phrase)
        p.auto_open.set(True)
        p.work.explore_tabs.return_value = SimpleNamespace(outcome="offer_ocr", title="OCR", detail="Choose")
        self.assertEqual(p.navigation_action(), "Find in tabs")
        p.open_destination(automatic=True)
        self.assertEqual(p.navigation_action(), "Open with OCR")
        self.assertFalse(p.automatic_action())
        p.open_destination(automatic=True)
        p.work.explore_tabs.assert_called_once()
        for detail in ("Playback", "Recording", "mute", "starting tab", "unnamed tab headers"):
            self.assertIn(detail, p.message.call_args.args[1])
        p.text.set(phrase.replace("Recording", "Advanced"))
        self.assertEqual(p.navigation_action(), "Find in tabs")
        p.text.set(phrase)
        p.open_destination()
        self.assertIs(p.work.explore_tabs.call_args.kwargs["ocr_approved"], True)
        self.assertEqual(p.work.explore_tabs.call_args.args, (phrase.lower() + " using windows ocr",))

    def test_menu_discovery_requires_picked_app_and_navigation_opt_in(self):
        p = self.p
        p.text.set("Where is the Color Themes menu?")
        self.assertEqual(p.navigation_action(), "Open menu")
        p.open_destination(automatic=True)
        self.assertIn("Search accessible submenus", p.message.call_args.args[1])
        p.work.open_menu.assert_not_called()
        p.auto_open.set(True)
        p.open_destination(preview=True)
        p.work.open_menu.assert_not_called()
        p.open_destination(automatic=True)
        p.work.open_menu.assert_called_once()
        self.assertIs(p.work.open_menu.call_args.kwargs["stop"], p.stop)
        p.work.writable = False
        self.assertNotEqual(p.navigation_action(), "Open menu")
        p.work.confirm.assert_not_called()

    def test_unfamiliar_display_purpose_requires_ai_and_navigation_grants(self):
        p = self.p
        p.text.set("Find a setting to wrap overflowing lines at the edge of the editor")
        self.assertEqual(p.navigation_action(), "Find in tabs")
        for automatic, ai in ((True, False), (False, True)):
            p.auto_open.set(automatic)
            p.ai.set(ai)
            p.open_destination(automatic=True)
            p.work.explore_tabs.assert_not_called()
        self.assertIn("one display setting", p.message.call_args.args[1])
        p.auto_open.set(True)
        p.open_destination(automatic=True)
        self.assertTrue(p.work.explore_tabs.call_args.kwargs["ai"])
        p.work.confirm.assert_not_called()

    def test_auto_navigation_only_arms_a_separate_display_review(self):
        p = self.p
        p.text.set("Find and turn on gridlines")
        self.assertEqual(p.navigation_action(), "Find in tabs")
        p.open_destination(automatic=True)
        p.work.explore_tabs.assert_not_called()
        self.assertIn("Apply is separate", p.message.call_args.args[1])
        p.auto_open.set(True)
        review = SimpleNamespace(kind="views", title="Review", detail="Gridlines Off → On")
        p.work.pending = p.work.explore_tabs.return_value = review
        p.open_destination(automatic=True)
        self.assertIs(p.plan, review)
        self.assertIn("Apply within", p.message.call_args.args[1])
        p.work.confirm.assert_not_called()

    def test_scoped_preview_preserves_target_and_separate_approval(self):
        p = self.p
        for phrase in ("Find and turn on gridlines on the Display tab",
                       "Is Mute checked on the Playback tab?",
                       "Where is the Monitor button on the Recording tab?",
                       "Find out if the Mute checkbox is checked on the Playback tab"):
            p.text.set(phrase)
            self.assertEqual(p.navigation_action(), "Find in tabs")
            p.open_destination(preview=True)
            detail = p.message.call_args.args[1].lower()
            self.assertIn(phrase.split()[-2].lower(), detail)
            self.assertNotIn("first matching", detail)
            self.assertIn("up to 2", detail)
            if "gridlines" in phrase:
                self.assertIn("apply is separate", detail)
        p.work.explore_tabs.assert_not_called()
        p.work.confirm.assert_not_called()

    def test_voice_state_search_requires_navigation_grant_and_never_applies(self):
        p = self.p
        phrase = voice.desktop_tab_commands()["open the tab where mute is checked"]
        p.text.set(phrase)
        self.assertEqual(p.navigation_action(), "Find in tabs")
        p.open_destination(automatic=True)
        p.work.explore_tabs.assert_not_called()
        for term in ("checked", "current tab first", "return"):
            self.assertIn(term, p.message.call_args.args[1].lower())
        p.auto_open.set(True)
        p.voice_draft(SimpleNamespace(text=phrase))
        p.work.explore_tabs.assert_called_once()
        p.work.confirm.assert_not_called()

    def test_comparison_preview_and_navigation_grant(self):
        p = self.p
        phrase = "Compare the Mute checkbox on the Playback and Recording tabs"
        p.text.set(voice.desktop_tab_commands()[phrase.lower()])
        self.assertEqual(p.navigation_action(), "Find in tabs")
        p.open_destination(automatic=True)
        p.work.explore_tabs.assert_not_called()
        for term in ("playback", "recording", "return", "3 moves"):
            self.assertIn(term, p.message.call_args.args[1].lower())
        p.auto_open.set(True)
        p.voice_draft(SimpleNamespace(text=phrase))
        p.work.explore_tabs.assert_called_once()
        p.work.confirm.assert_not_called()

    def test_indicator_question_uses_explicit_tab_navigation(self):
        p = self.p
        p.text.set("Find out if the Mute checkbox is checked")
        self.assertEqual(p.navigation_action(), "Find in tabs")
        p.open_destination(preview=True)
        self.assertIn("read its state", p.message.call_args.args[1])
        p.work.explore_tabs.assert_not_called()
        p.open_destination()
        p.work.explore_tabs.assert_called_once()

    def setUp(self):
        self.enterContext(patch.object(panel, "os", SimpleNamespace(name="nt")))
        self.boundary = self.enterContext(patch.object(panel, "input_boundary", return_value=(17, 33)))
        p = self.p = panel.Panel.__new__(panel.Panel)
        p.menu_data = None
        p.approved_routines, p.routine_button, p.tool_toggle = {}, Mock(), Mock()
        p.work = Mock(pid=18, handle=24, writable=True, tab_replay="", app_replay=None, menu_hints=None,
                      can_undo=False, can_replay=False, hint_result="")
        p.session = Mock(config={"safety": {"max_batch": 5}}, guiding=False)
        p.target_image, p.pid_text = "tabexplorefixture.exe", Value("18")
        p.text = Value("Open the tab with the Monitor button")
        p.ask_mode = Value(True)
        p.auto_open, p.auto_sites, p.auto_sudoku, p.allow_start = (Value(False) for _ in range(4))
        p.ai, p.find_mode, p.view_mode, p.move_mode = (Value(False) for _ in range(4))
        p.app_updates, p.stop = SimpleQueue(), Event()
        p.busy = p.closing = p.drawing = False
        p.plan = p.review_ticket = p.review_hint = None
        p.message = Mock()
        p.dispatch = Mock(side_effect=lambda job, done, **options: done(job()))
        for name in ("entry", "detail", "pid", "auto_toggle", "launch_toggle", "site_toggle", "sudoku_toggle",
                     "checkbox", "mode_button", "ask_button", "view_button", "crop_button", "caption",
                     "open_button", "undo", "replay", "apply", "remember", "forget", "model_controls",
                     "app_choices", "tool_options", "note", "strip", "position", "target", "forget_plan_button",
                     "menu_hint_button", "plan_button"):
            setattr(p, name, Mock())
        p.shortcuts, p.swatches = [], []
        p.buttons = [p.open_button, p.undo, p.replay, p.apply]
        p.crop_button.winfo_manager.return_value = ""
        p.app_choices.winfo_manager.return_value = ""
        p.auto_toggle.winfo_manager.return_value = ""

    def test_verified_voice_repeat_is_opt_in_and_carries_no_launch_or_model_grant(self):
        from skyfall.navigation import ToolContext, next_goals
        p = self.p
        p.work.pid, p.target_image = None, ""
        p.pid_text.set("")
        text = "Now show me the files changed with Git then open Output"
        ctx = ToolContext("code", 11, 12)
        verified = ctx.after_success(11, 12, next_goals(ctx, text, ai=True),
                                     (("code", "scm"), ("code", "output")))
        p.work.tool_context = verified
        p.text.set(text)
        p.ai.set(True)
        p.allow_start.set(True)
        p.preview_request = Mock()
        self.assertEqual(p.navigation_action(), "Reuse views")
        self.assertFalse(p.automatic_action())
        p.open_destination(automatic=True)
        p.work.navigate_named.assert_not_called()
        p.auto_open.set(True)
        p.session.config["safety"]["max_batch"] = 1
        self.assertFalse(p.automatic_action())
        p.session.config["safety"]["max_batch"] = 8
        self.assertTrue(p.automatic_action())
        p.open_destination(preview=True)
        p.voice_draft(voice.Draft(text, "draft", 800, 25, True, True), origin=(17, 33))
        p.voice_draft(voice.Draft(text, "draft", 800, 25, True), origin=(16, 33))
        p.work.navigate_named.assert_not_called()
        p.work.navigate_named.return_value = SimpleNamespace(title="Output", detail="Verified", outcome="opened")
        p.voice_draft(voice.Draft(text, "draft", 800, 25, True), origin=(17, 33))
        p.work.navigate_named.assert_called_once_with(text, boundary=(17, 33), stop=p.stop, ai=False,
                                                      allow_start=False, replay_context=verified)
        p.text.set("Now show me the files changed with Git then show me unresolved compiler warnings")
        self.assertFalse(p.automatic_action())

    def test_forget_hints_removes_named_view_choices(self):
        from skyfall.navigation import ToolContext, next_goals
        p = self.p
        text = "Now show me files with pending edits"
        ctx = ToolContext("code", 11, 12)
        p.work.tool_context = ctx.after_success(11, 12, next_goals(ctx, text, ai=True), (("code", "scm"),))
        self.assertTrue(next_goals(p.work.tool_context, text, ai=False))
        p.forget_hints()
        self.assertFalse(next_goals(p.work.tool_context, text, ai=False))
        self.assertEqual(p.work.tool_context.views, ("scm",))

    def test_permission_followup_preview_and_auto_open_stay_scoped(self):
        from skyfall.navigation import ToolContext
        p = self.p
        p.work.pid, p.target_image = None, ""
        p.pid_text.set("")
        p.text.set("What about notifications?")
        p.work.tool_context = None
        p.preview_request()
        self.assertIn("Check notification permissions in Chrome", p.message.call_args.args[1])
        p.work.tool_context = ToolContext("chrome", 11, 12, views=("locationprefs",), permission_read=True)
        p.preview_request()
        self.assertIn("No permission changes", p.message.call_args.args[1])
        self.assertIn("same window", p.message.call_args.args[1])
        p.allow_start.set(True)
        p.open_destination(automatic=True)
        p.work.navigate_named.assert_not_called()
        p.auto_open.set(True)
        p.work.navigate_named.return_value = SimpleNamespace(title="Chrome", detail="Notification Ask", outcome="opened")
        p.open_destination(automatic=True)
        self.assertFalse(p.work.navigate_named.call_args.kwargs["allow_start"])

    def test_menu_hint_is_opt_in_and_requires_a_fresh_pick(self):
        p = self.p
        p.applying = False
        p.work.menu_hints = hint = Mock(saved=None)
        p.work.preference_heading = None
        p.controls()
        p.menu_hint_button.pack.assert_not_called()
        p.work.preference_heading = "edit"
        p.controls()
        p.menu_hint_button.pack.assert_called_once()
        hint.change.assert_not_called()
        p.pid_text.set("22")
        p.change_menu_hint()
        hint.change.assert_not_called()
        p.pid_text.set("18")
        p.change_menu_hint()
        hint.change.assert_called_once_with(p.work, "edit", archive=False, approved=True)

    def test_only_writable_picked_desktop_window(self):
        p = self.p
        self.assertEqual(p.navigation_action(), "Find in tabs")
        for obj, name, value in ((p.work, "pid", None), (p.work, "handle", 0), (p.work, "writable", False),
                                 (p, "pid_text", Value("22")), (p, "ask_mode", Value(False)),
                                 (p, "target_image", None), (p, "target_image", "chrome.exe"),
                                 (p, "target_image", "msedge.exe"), (p, "target_image", "code.exe"),
                                 (p, "target_image", "winword.exe")):
            with self.subTest(name=name, value=value), patch.object(obj, name, value):
                self.assertFalse(panel._desktop_tabs(p))
                self.assertNotIn(p.navigation_action(), panel.TAB_ACTIONS)
        with patch.object(panel.os, "name", "posix"):
            self.assertFalse(panel._desktop_tabs(p))
        p.work.explore_tabs.assert_not_called()

    def test_picking_a_new_target_never_carries_a_grant(self):
        p = self.p
        p.work.check.image_name.return_value = "TabExploreFixture.exe"
        p.auto_open.set(True)
        p.allow_start.set(True)
        p.attach(18, 24)
        self.assertEqual(p.target_image, "tabexplorefixture.exe")
        self.assertFalse(p.auto_open.get() or p.allow_start.get())
        p.auto_toggle.configure.assert_called_with(text="Open tabs, menus or settings pages on Enter or voice")
        p.auto_toggle.pack.assert_called_once()
        p.work.explore_tabs.assert_not_called()
        p.auto_open.set(True)
        p.work.tab_replay = "Open the Playback tab"
        p.pid_text.set("19")
        p.pid_changed()
        self.assertFalse(p.auto_open.get() or p.work.tab_replay)
        self.assertFalse(panel._desktop_tabs(p))
        p.auto_toggle.pack_forget.assert_called()

    def test_tree_page_routing_needs_window_and_its_own_navigation_grant(self):
        p = self.p
        p.text.set("Open the Colors page under Display")
        for switch in (p.auto_sites, p.auto_sudoku, p.allow_start, p.ai):
            switch.set(True)
        p.voice_draft(SimpleNamespace(text=p.text.get()))
        p.open_destination(automatic=True)
        p.open_destination(preview=True)
        self.assertEqual(p.navigation_action(), "Open page")
        self.assertIn("Display", p.message.call_args.args[1])
        self.assertFalse(p.automatic_action())
        self.boundary.assert_not_called()
        p.work.navigate_tree.assert_not_called()
        p.auto_open.set(True)
        self.assertTrue(p.automatic_action())
        p.voice_draft(SimpleNamespace(text=p.text.get()))
        args, kwargs = p.work.navigate_tree.call_args
        self.assertEqual(args, (p.text.get(),))
        self.assertIs(kwargs["stop"], p.stop)
        self.assertEqual(kwargs["boundary"], (17, 33))
        p.work.explore_tabs.assert_not_called()
        p.work.navigate.assert_not_called()
        for image in ("msedge.exe", "explorer.exe", "code.exe", "cmd.exe", None):
            p.target_image = image
            self.assertIsNone(p.navigation_action())
            self.assertFalse(p.automatic_action())
        p.target_image = "pcbnew.exe"
        p.text.set("Where are the color settings?")
        self.assertEqual(p.navigation_action(), "Open page")
        p.preview_request()
        self.assertIn("Preferences → PCB Editor → Colors", p.message.call_args.args[1])
        p.pid_text.set("19")
        p.pid_changed()
        self.assertFalse(p.auto_open.get())
        self.assertIsNone(p.navigation_action())
        p.work.navigate_tree.assert_called_once()

    def test_preview_and_auto_permission_are_separate(self):
        p = self.p
        p.auto_sites.set(True)
        p.allow_start.set(True)
        p.preview_request()
        p.open_destination(automatic=True)
        p.voice_draft(SimpleNamespace(text=p.text.get()))
        self.assertFalse(p.automatic_action())
        self.assertEqual(p.message.call_args.args[0], "Find in tabs")
        for term in ("5 tab moves", "starting tab", "No buttons"):
            self.assertIn(term, p.message.call_args.args[1])
        self.boundary.assert_not_called()
        p.dispatch.assert_not_called()
        p.text.set("Open the Playback tab")
        self.assertEqual(p.navigation_action(), "Open tab")
        p.auto_open.set(True)
        self.assertTrue(p.automatic_action())
        p.open_destination(preview=True)
        p.dispatch.assert_not_called()
        p.pid_changed()
        self.assertFalse(p.auto_open.get())

    def test_voice_grant_and_progress(self):
        p = self.p
        p.auto_open.set(True)

        def explore(text, *, ai, boundary, stop, progress, ocr_approved):
            self.assertEqual(text, "Open the tab with the Monitor button")
            self.assertIs(ocr_approved, False)
            self.assertEqual(boundary, (17, 33))
            self.assertFalse(ai)
            self.assertIs(stop, p.stop)
            progress(1, 3, "Checking tabs")
            return SimpleNamespace(title="Found", detail="Verified")

        p.work.explore_tabs.side_effect = explore
        p.voice_draft(SimpleNamespace(text=p.text.get()))
        p.work.explore_tabs.assert_called_once()
        self.assertEqual(p.app_updates.get_nowait(), (0, 3, "Checking tabs"))
        p.message.assert_called_with("Found", "Verified")
        p.work.navigate_named.assert_not_called()
        p.work.visit.assert_not_called()

    def test_voice_review_uses_only_fixed_prompts_and_never_dispatches(self):
        p = self.p
        send = p.session.task_badge.voice_prompt
        origin = (17, 33)
        for action, expected in (("Open with AI", "choose"), ("Reuse views", "reuse"), ("Open", "review")):
            with patch.object(p, "navigation_action", return_value=action), patch.object(p, "preview_request"):
                p.voice_draft(SimpleNamespace(text="Open a view"), origin=origin)
                send.assert_called_once_with(origin, expected)
                send.reset_mock()
        p.voice_draft(SimpleNamespace(text="Private draft", review_only=True), origin=origin)
        send.assert_called_once_with(origin, "review")
        send.reset_mock()
        p.voice_draft(SimpleNamespace(text=None, outcome="empty"), origin=origin)
        send.assert_called_once_with(origin, "missed")
        send.reset_mock()
        p.voice_draft(SimpleNamespace(text="Now open Search"), origin=origin)
        send.assert_called_once_with(origin, "scope")
        send.reset_mock()
        p.session.task_badge = None
        p.voice_draft(SimpleNamespace(text="Private draft", review_only=True), origin=origin)
        send.assert_not_called()
        p.dispatch.assert_not_called()

    def test_input_during_speech_or_command_resolution_revokes_automation(self):
        p = self.p
        p.auto_open.set(True)
        draft = SimpleNamespace(text=p.text.get())
        for samples in ([(18, 33)], [(17, 33), (18, 33)], [(17, 33), (17, 34)]):
            with self.subTest(samples=samples):
                self.boundary.side_effect = samples
                p.voice_draft(draft, origin=(17, 33))
                self.assertEqual(p.message.call_args.args[0], "Voice action paused")
                p.dispatch.assert_not_called()
                self.assertEqual(p.text.get(), draft.text)
        self.boundary.side_effect = None
        p.voice_draft(draft, origin=(17, 33))
        p.work.explore_tabs.assert_called_once()
        p.session.task_badge.voice_prompt.assert_not_called()

    def test_focus_loss_or_cancel_at_recognizer_handoff_discards_transcript(self):
        p = self.p
        p.auto_open.set(True)
        original = p.text.get()
        for sample in ((17, 34), panel.ProbeError("tabs_input_unavailable"), (17, 33)):
            self.boundary.side_effect = [sample]
            if sample == (17, 33):
                p.stop.set()
            p.voice_draft(SimpleNamespace(text="Open the Playback tab"), origin=(17, 33))
            self.assertEqual(p.message.call_args.args[0], "Voice stopped")
            self.assertEqual(p.text.get(), original)
            p.dispatch.assert_not_called()

    def test_unavailable_input_guard_prevents_dispatch(self):
        p = self.p
        self.boundary.side_effect = panel.ProbeError("tabs_input_unavailable")
        p.open_destination()
        self.assertEqual(p.message.call_args.args[0], "Stopped")
        p.dispatch.assert_not_called()

    def test_folder_answer_cannot_bypass_permissions_or_change_the_request(self):
        p = self.p
        p.work.pid, p.target_image, p.folder_options = None, "", Mock()
        p.paired_folders = Mock()
        p.pid_text.set("")
        question = "Show me my latest PDF"
        origin = (17, 33)
        for auto, launch, answer, review, now in (
            (False, False, "downloads", False, origin),
            (True, False, "downloads", False, origin),
            (False, True, "downloads", False, origin),
            (True, True, "downloads", True, origin),
            (True, True, "downloads", False, (18, 33)),
            (True, True, "downloads", False, (17, 34)),
            (True, True, None, False, origin),
            (True, True, "cancel", False, origin),
            (True, True, "open chrome", False, origin),
        ):
            p.text.set(question)
            p.auto_open.set(auto)
            p.allow_start.set(launch)
            self.boundary.return_value = now
            p.folder_reply(question, origin, voice.Draft(answer, "draft", 900, 20, True, review))
            p.dispatch.assert_not_called()
            if answer != "downloads":
                self.assertEqual(p.text.get(), question)
        reply = voice.Draft("downloads", "draft", 900, 20, True)
        p.text.set("Show me my latest project")
        p.folder_reply(question, origin, reply)
        p.text.set(question)
        p.stop.set()
        p.folder_reply(question, origin, reply)
        p.dispatch.assert_not_called()
        p.stop.clear()
        p.work.show_in_explorer.return_value = SimpleNamespace(title="Done", detail="", outcome="verified")
        p.folder_reply(question, origin, reply)
        p.work.show_in_explorer.assert_called_once_with(question + " in Downloads", boundary=origin, stop=p.stop)

    def test_folder_reply_stops_listening_on_physical_input(self):
        p = self.p
        p.voice_focus, p.folder_origin = 33, (17, 33)
        p.voice_updates, p.cancel, p.voice_title = SimpleQueue(), Mock(), Mock()
        p.voice_progress()
        p.cancel.assert_not_called()
        self.boundary.return_value = (18, 33)
        p.voice_progress()
        p.cancel.assert_called_once()

    def test_voice_context_only_for_live_pick(self):
        p = self.p
        p.voice_open, p.voice_focus = True, None
        p.shortcut_toggle = Mock()
        p.voice_back, p.voice_start, p.voice_wake, p.voice_title, p.voice_detail = (Mock() for _ in range(5))
        with patch.object(panel, "listen", return_value=SimpleNamespace(text=p.text.get())) as listen:
            p.start_voice()
            self.assertEqual(listen.call_args.kwargs["browser"], "desktop-tabs")
            p.voice_focus = None
            p.pid_text.set("22")
            p.start_voice()
            self.assertNotEqual(listen.call_args.kwargs["browser"], "desktop-tabs")
        p.work.explore_tabs.assert_not_called()

    def test_clear_phrasing_needs_only_the_tab_grant_for_automatic_navigation(self):
        p = self.p
        phrase = "Open the tab where I can make things bigger"
        self.assertEqual(voice.desktop_tab_commands()[phrase.lower()], phrase)
        p.text.set(phrase)
        self.assertEqual(p.navigation_action(), "Find in tabs")
        p.open_destination(automatic=True)
        self.assertIn("zoom in", p.message.call_args.args[1])
        self.assertNotIn("local AI", p.message.call_args.args[1])
        p.dispatch.assert_not_called()
        p.auto_open.set(True)
        for enabled in (False, True):
            with self.subTest(ai=enabled):
                p.ai.set(enabled)
                self.assertTrue(p.automatic_action())
                p.controls()
                p.open_button.configure.assert_called_with(state="normal")
                p.open_destination(automatic=True)
                p.voice_draft(SimpleNamespace(text=phrase))
                self.assertEqual(p.work.explore_tabs.call_count, 2)
                for call in p.work.explore_tabs.call_args_list:
                    self.assertEqual(call.args, (phrase,))
                    self.assertEqual(call.kwargs["boundary"], (17, 33))
                    self.assertIs(call.kwargs["ai"], enabled)
                p.work.explore_tabs.reset_mock()

    def test_unfamiliar_phrasing_also_needs_ai_permission(self):
        p = self.p
        p.text.set("Open the tab where I can magnify the active illustration")
        p.auto_open.set(True)
        self.assertFalse(p.automatic_action())
        p.controls()
        p.open_button.configure.assert_called_with(state="disabled")
        p.open_destination()
        self.assertEqual(p.message.call_args.args[0], "Local AI is off")
        p.dispatch.assert_not_called()
        p.ai.set(True)
        self.assertTrue(p.automatic_action())
        p.open_destination(automatic=True)
        self.assertIs(p.work.explore_tabs.call_args.kwargs["ai"], True)

    def test_undo_and_replay_remain_reviewed(self):
        p = self.p
        p.auto_open.set(True)
        p.work.can_undo = p.work.can_replay = True
        p.work.tab_replay = "Open the Playback tab"
        p.controls()
        p.undo.configure.assert_called_with(state="normal")
        self.assertFalse(any(c.kwargs.get("state") == "disabled" for c in p.replay.configure.call_args_list))
        p.quick("replay")
        self.assertEqual(p.text.get(), p.work.tab_replay)
        self.assertEqual(p.message.call_args.args[0], "Open tab")
        p.dispatch.assert_not_called()
        with patch.object(p, "preview") as preview:
            p.quick("undo")
            preview.assert_called_once()
            self.assertEqual(p.text.get(), "undo")
            p.pid_text.set("29")
            p.quick("replay")
            preview.assert_called_once()
        p.work.explore_tabs.assert_not_called()

    def test_voice_catalog_is_static_and_scoped(self):
        commands = voice.desktop_tab_commands()
        active = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        self.assertTrue(voice.grammar_frame(active))
        for phrase, command in commands.items():
            self.assertEqual(active[phrase], command)
            goal = tab_explore.request(command)
            self.assertIsNotNone(goal, command)
            self.assertFalse(goal.inferred, command)
        for context in (None, "named", "puzzle", "code.exe", "chrome.exe", "msedge.exe"):
            self.assertFalse(commands.keys() & voice.vocabulary(False, ask=True, browser=context).keys())
        self.assertFalse(commands.keys() & voice.vocabulary(False, browser="desktop-tabs").keys())

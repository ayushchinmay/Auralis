"""An optional model can name a topic. The picked app must still prove a match."""
from contextlib import nullcontext
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import page_goals, page_intent, tree_goals, tree_navigation
from skyfall.ask import Workspace
from skyfall.ollama import ProbeError


class PageIntentTests(TestCase):
    question = "Where do I switch from inches to millimeters?"

    def setUp(self):
        self.model, self.guard, self.stop = Mock(), Mock(), Event()
        self.session = Mock()
        self.session.model_call.side_effect = lambda run, check: run()
        self.session._infer.side_effect = lambda run: run(self.model)
        self.work = Workspace(self.session)
        self.work.pid, self.work.handle, self.work.writable = 17, 29, True
        self.work.check = Mock()
        self.work.check.image_name.return_value = "fixture.exe"
        self.guard_type = self.enterContext(patch.object(page_intent, "DispatchGuard", return_value=nullcontext(self.guard)))
        self.navigate = self.enterContext(patch.object(tree_navigation, "navigate", return_value="opened"))

    def ask(self, question=None, ai=True):
        return self.work.navigate_tree(question or self.question, boundary=(123, 44), stop=self.stop, ai=ai)

    def test_control_question_only_accepts_a_control_from_the_chosen_domain(self):
        text = "Find the control to make the lettering easier to read"
        self.assertEqual(self.ask(text, ai=False).outcome, "abstain")
        self.session.model_call.assert_not_called()
        for choice in ("abstain", "fonts", "output_device", "click"):
            self.model.choose.return_value = choice, 12
            self.assertEqual(self.ask(text).outcome, "abstain")
        self.navigate.assert_not_called()
        self.model.choose.reset_mock()
        self.model.choose.return_value = "font_size", 15
        self.assertTrue(self.ask(text).inferred)
        prompt, options = self.model.choose.call_args.args
        self.assertEqual(options, ["font_size", "line_spacing", "color_theme", "abstain"])
        self.assertNotIn("fixture.exe", prompt)
        goal = page_goals.Search(("font size",), control=True, locate_controls=True)
        self.assertEqual(self.navigate.call_args.args[1], goal)
        self.assertEqual(self.work.tree_replay, goal.command())
        self.assertFalse(self.ask(text).inferred)
        self.assertFalse(self.ask(self.work.tree_replay, ai=False).inferred)
        self.model.choose.assert_called_once()
        self.assertEqual(self.navigate.call_count, 3)
        self.navigate.return_value = "returned_missing"
        self.assertEqual(self.ask(text).outcome, "returned_missing")
        self.assertFalse(self.work.tree_replay or self.work.page_meanings)

    def test_control_follow_up_requires_verified_dialog_and_never_reopens_the_menu(self):
        text = "Now find the control to reduce audio dropouts"
        self.model.choose.return_value = "buffer_size", 15
        self.assertEqual(self.ask(text).outcome, "dialog_missing")
        self.session.model_call.assert_not_called()
        self.work.settings_dialog = object()
        with patch.object(tree_navigation, "dialog_available", return_value=True):
            self.assertTrue(self.ask(text).inferred)
            self.assertEqual(self.work.tree_replay, "Now find buffer size control")
            self.assertFalse(self.ask(self.work.tree_replay, ai=False).inferred)
        self.model.choose.assert_called_once()
        for call in self.navigate.call_args_list:
            self.assertEqual(call.kwargs, {"continuing": True})
            self.assertTrue(call.args[1].control)
            self.assertFalse(call.args[1].read_audio)

    def test_ambiguous_unscoped_or_sensitive_control_questions_stop_before_inference(self):
        for phrase in ("change my password text", "increase the font size then save", "make lettering larger in Chrome",
                       "slow the mouse and mute audio", "improve audio text", "set text to 24", "adjust private fonts",
                       "switch the microphone or headphones", "make the text bigger and delete files"):
            text = "Find the control to " + phrase
            self.assertIsNone(tree_goals.request(text, "fixture.exe"), text)
        for phrase in ("Where can I make the text bigger?", "Open preferences to make the text bigger",
                       "Find the control to make scrolling slower", "How do I switch to light mode?"):
            self.assertFalse(self.ask(phrase, ai=False).inferred)
            self.assertTrue(self.navigate.call_args.args[1].control)
        self.session.model_call.assert_not_called()

    def test_graphics_topics_are_bounded_and_replay_without_inference(self):
        phrase = "Where can I make rendering use more GPU power?"
        self.model.choose.return_value = "hardware_acceleration", 80
        self.assertTrue(self.ask(phrase).inferred)
        prompt, options = self.model.choose.call_args.args
        self.assertEqual(options, ["hardware_acceleration", "frame_rate", "rendering_backend",
                                   "vertical_sync", "abstain"])
        self.assertNotIn("fixture.exe", prompt)
        self.assertEqual(self.navigate.call_args.args[1], page_goals.Search(page_goals._TOPICS["hardware acceleration"]))
        self.assertFalse(self.ask(phrase).inferred)
        self.assertFalse(self.ask(self.work.tree_replay, ai=False).inferred)
        self.model.choose.assert_called_once()
        self.model.choose.return_value = "audio_devices", 30
        self.assertEqual(self.ask("Where can I reduce screen tearing?").outcome, "abstain")
        self.assertEqual(self.navigate.call_count, 3)

    def test_direct_settings_goals_keep_the_live_search_and_menu_scope(self):
        for phrase, topic in (
            ("use my graphics processor to speed up rendering", "hardware acceleration"),
            ("accelerate rendering with the graphics processing unit", "hardware acceleration"),
            ("speed up rendering using my GPU", "hardware acceleration"),
            ("cap my frame rate", "frame rate"), ("limit frames per second", "frame rate"),
            ("switch the renderer", "rendering backend"), ("choose the graphics API", "rendering backend"),
            ("adjust my audio buffer length", "buffer size"), ("increase buffer size", "buffer size"),
            ("change the sampling frequency", "sample rate"), ("set audio sampling rate", "sample rate"),
            ("remap keyboard shortcuts for tools", "hotkeys"), ("assign shortcut keys", "hotkeys"),
        ):
            for prefix, ai in (("How do I ", True), ("Open preferences to ", False)):
                with self.subTest(phrase=phrase, prefix=prefix):
                    reply = self.ask(prefix + phrase, ai=ai)
                    self.assertEqual(reply.outcome, "opened")
                    self.assertFalse(reply.inferred)
                    self.assertEqual(self.navigate.call_args.args[1], page_goals.Search(page_goals._TOPICS[topic]))
                    self.assertEqual(self.navigate.call_args.kwargs.get("via_menu", False), prefix.startswith("Open"))
        self.session.model_call.assert_not_called()
        self.assertFalse(self.work.page_meanings)

    def test_no_direct_navigation_for_extra_clauses_values_or_unrelated_targets(self):
        for phrase in ("cap the frame rate at 60", "set audio sampling rate to 44100", "increase network buffer size",
                       "assign shortcut keys then save", "change my password", "remap keyboard shortcuts in Chrome",
                       "accelerate rendering with a payment card", "limit fps and change the renderer"):
            self.assertNotIsInstance(tree_goals.request("How do I " + phrase, "Mixer.exe"), page_goals.Search)
        for image in ("SystemSettings.exe", "chrome.exe", "cmd.exe"):
            self.assertIsNone(tree_goals.request("How do I cap my frame rate?", image))

    def test_graphics_card_phrases_never_reach_the_model(self):
        for phrase in ("Where can I use my graphics card to speed up rendering?",
                       "How do I use the GPU for rendering?", "Where is graphics acceleration?"):
            self.assertFalse(self.ask(phrase).inferred)
            self.assertEqual(self.navigate.call_args.args[1].labels[0], "hardware acceleration")
        for phrase in ("Where can I use my credit card for rendering?", "Where can I use my graphics card to pay?",
                       "Where can I use my graphics card for rendering then apply?",
                       "Where can I use my GPU for audio recording?", "Where can I use my GPU for rendering in Chrome?"):
            self.assertIsNone(tree_goals.request(phrase, "fixture.exe"), phrase)
        self.session.model_call.assert_not_called()

    def test_one_constrained_call_before_navigation_and_zero_token_replay(self):
        self.model.choose.return_value = "units", 70
        result = self.ask()
        self.assertTrue(result.inferred)
        self.assertEqual(result.outcome, "opened")
        self.session.model_call.assert_called_once()
        self.guard_type.assert_called_once_with((123, 44), self.stop)
        prompt, choices = self.model.choose.call_args.args
        self.assertIn("millimeters", prompt)
        self.assertNotIn("fixture.exe", prompt)
        self.assertEqual(choices, ["units", "dimensions", "grid", "snapping", "abstain"])
        goal = self.navigate.call_args.args[1]
        self.assertIsInstance(goal, page_goals.Search)
        self.assertEqual(goal.labels[0], "units")
        self.assertEqual(self.work.tree_replay, goal.command())
        self.assertTrue(self.work.can_replay)
        self.assertFalse(self.ask(self.work.tree_replay, ai=False).inferred)
        self.assertEqual(self.navigate.call_count, 2)
        self.session.model_call.assert_called_once()
        self.work.close()
        self.assertFalse(self.work.tree_replay or self.work.can_replay)

    def test_followup_question_requires_dialog_and_replays_only_inside_it(self):
        text = "Now where do I switch from inches to millimeters?"
        self.model.choose.return_value = "units", 70
        self.assertEqual(self.ask(text).outcome, "dialog_missing")
        self.work.settings_dialog = object()
        self.assertEqual(self.ask(text, ai=False).outcome, "abstain")
        self.session.model_call.assert_not_called()
        self.navigate.assert_not_called()
        self.assertEqual(self.ask(text).outcome, "dialog_missing")
        self.session.model_call.assert_not_called()
        self.work.settings_dialog = object()
        with patch.object(tree_navigation, "dialog_available", return_value=True):
            self.assertTrue(self.ask(text).inferred)
        self.assertEqual(self.navigate.call_args.kwargs, {"continuing": True})
        self.assertEqual(self.work.tree_replay, "Now find units")
        self.assertFalse(self.ask(text).inferred)
        self.assertFalse(self.ask(self.work.tree_replay, ai=False).inferred)
        self.assertEqual(self.navigate.call_args.kwargs, {"continuing": True})
        self.session.model_call.assert_called_once()
        self.assertTrue(self.ask().inferred)
        self.assertEqual(self.session.model_call.call_count, 2)

    def test_dialog_replaced_during_model_call_aborts_without_navigation(self):
        self.work.settings_dialog = object()

        def replace_dialog(*args):
            self.work.settings_dialog = object()
            return "units", 70

        self.model.choose.side_effect = replace_dialog
        with patch.object(tree_navigation, "dialog_available", return_value=True), self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.ask("Now where do I switch from inches to millimeters?")
        self.navigate.assert_not_called()
        self.assertFalse(self.work.tree_replay or self.work.page_meanings)

    def test_followup_questions_preserve_app_and_command_boundaries(self):
        for image in (None, "chrome.exe", "audacity.exe", "pcbnew.exe", "pwsh.exe"):
            self.assertIsNone(tree_goals.request("Now where is the buffer size?", image))
        for phrase in ("Now where can I change the buffer size and save?",
                       "Now where can I open preferences?", "Now how do I change my password?",
                       "Now where can I select my headphones in Chrome?", "Now how do I restart Windows?"):
            self.assertIsNone(tree_goals.request(phrase, "fixture.exe"), phrase)
        for topic in page_intent._DESCRIPTIONS:
            replay = tree_goals.request("Now find " + topic, "fixture.exe")
            self.assertEqual(replay, page_goals.Search(page_goals._TOPICS[topic]))

    def test_no_inference_permission_no_execution(self):
        for value in (False, 1, None):
            self.assertEqual(self.ask(ai=value).outcome, "abstain")
        self.work.writable = False
        with self.assertRaises(ProbeError):
            self.ask()
        self.guard_type.assert_not_called()
        self.session.model_call.assert_not_called()
        self.navigate.assert_not_called()

    def test_output_question_uses_live_verification_and_no_model(self):
        reply = self.ask("Where do I choose the audio output?", ai=False)
        self.assertEqual(reply.title, "Audio output found")
        self.assertIn("unchanged", reply.detail)
        self.assertEqual(self.navigate.call_args.args[1].labels[0], "audio output")
        self.session.model_call.assert_not_called()
        self.navigate.return_value = "returned_missing"
        result = self.ask(self.work.tree_replay, ai=False)
        self.assertEqual(result.outcome, "returned_missing")
        self.assertFalse(self.work.tree_replay)

    def test_familiar_audio_goals_reuse_verified_topic_navigation_without_inference(self):
        for phrase, topic in (("reduce audio latency", "buffer size"), ("lower my sound latency", "buffer size"),
                              ("choose my headphones", "audio output"), ("select the speakers", "audio output"),
                              ("pick my microphone", "audio input")):
            reply = self.ask("Where can I " + phrase + "?", ai=False)
            self.assertFalse(reply.inferred)
            self.assertEqual(self.navigate.call_args.args[1], page_goals.Search(page_goals._TOPICS[topic]))
        self.session.model_call.assert_not_called()
        for tail in (" and save", " in Chrome", " and lower volume", " to 5 ms"):
            self.assertNotIsInstance(tree_goals.request("Where can I reduce audio latency" + tail, "Mixer.exe"),
                                     page_goals.Search)

    def test_recording_and_playback_latency_are_offline_navigation_only(self):
        for goal in ("reduce latency for audio recordings", "lower my recording latency",
                     "decrease the audio playback latency", "reduce audio latency while recording",
                     "adjust latency during audio playback"):
            for prefix in ("Where can I ", "Open preferences to "):
                reply = self.ask(prefix + goal, ai=True)
                self.assertFalse(reply.inferred)
                self.assertEqual(reply.outcome, "opened")
                self.assertEqual(self.navigate.call_args.args[1].labels, page_goals._TOPICS["buffer size"])
                self.assertEqual(self.navigate.call_args.kwargs.get("via_menu", False), prefix.startswith("Open"))
        self.session.model_call.assert_not_called()
        for body in ("reduce network latency", "reduce latency for MIDI", "reduce latency for audio recordings and save",
                     "adjust playback latency to ten milliseconds", "reduce audio latency in Chrome"):
            self.assertNotIsInstance(tree_goals.request("Where can I " + body, "Mixer.exe"), page_goals.Search)
        self.assertIsNone(tree_goals.request("Reduce recording latency", "Mixer.exe"))
        self.assertEqual(tree_goals.request("Where can I find recording latency settings?", "Mixer.exe").labels[0],
                         "buffer size")
        for text in ("Open network latency settings", "Open latency settings", "Open audio latency settings and save"):
            self.assertIsNone(tree_goals.request(text, "Mixer.exe"))
        for image in ("chrome.exe", "cmd.exe", "SystemSettings.exe"):
            self.assertIsNone(tree_goals.request("Where can I lower recording latency?", image))

    def test_audio_questions_allow_only_checked_topics(self):
        self.model.choose.return_value = "audio_output", 60
        result = self.ask("Where can I switch to my headphones?")
        self.assertTrue(result.inferred)
        self.assertEqual(self.navigate.call_args.args[1].labels[0], "audio output")
        self.model.choose.return_value = "select_microphone", 100
        result = self.ask("Where can I switch my recording microphone?")
        self.assertEqual(result.outcome, "abstain")
        self.navigate.assert_called_once()

    def test_repeat_question_rechecks_ui_without_model_and_drops_on_miss(self):
        self.model.choose.return_value = "units", 70
        self.assertTrue(self.ask().inferred)
        self.assertEqual(len(self.work.page_meanings), 1)
        self.assertNotIn("inches", repr(self.work.page_meanings))
        self.assertEqual(self.ask(ai=False).outcome, "abstain")
        self.navigate.return_value = "present"
        repeat = self.ask("Where do I switch from inches to millimeters")
        self.assertFalse(repeat.inferred)
        self.assertIn("without calling the model", repeat.detail)
        self.assertEqual(self.navigate.call_count, 2)
        self.assertEqual(self.navigate.call_args.args[1].labels[0], "units")
        self.navigate.return_value = "missing"
        self.assertEqual(self.ask().outcome, "missing")
        self.assertFalse(self.work.page_meanings)
        self.session.model_call.assert_called_once()
        self.navigate.return_value = "opened"
        self.assertTrue(self.ask().inferred)
        self.assertEqual(self.session.model_call.call_count, 2)
        self.work.close()
        self.assertFalse(self.work.page_meanings)

    def test_reuse_is_bound_to_request_scope_and_picked_window(self):
        self.model.choose.return_value = "units", 70
        self.ask()
        self.assertTrue(self.ask("Open preferences to switch from inches to millimeters").inferred)
        self.assertTrue(self.ask("Where do I switch from inches to centimeters?").inferred)
        self.work.handle += 1
        self.assertTrue(self.ask().inferred)
        self.work.check = Mock()
        self.work.check.image_name.return_value = "fixture.exe"
        self.assertTrue(self.ask().inferred)
        self.assertEqual(self.session.model_call.call_count, 5)
        self.navigate.side_effect = ProbeError("tabs_stale")
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.ask()
        current = tree_goals.request(self.question, "fixture.exe")
        self.assertIsNone(self.work.known_page(current, False))
        self.assertEqual(self.session.model_call.call_count, 5)

    def test_only_eight_verified_meanings_survive_and_cancel_cannot_restore_one(self):
        self.model.choose.return_value = "units", 70
        for word in ("inches", "feet", "miles", "meters", "mm", "centimeters", "metric", "rulers", "spacing"):
            self.assertTrue(self.ask("Where do I switch from " + word + " to millimeters?").inferred)
        self.assertEqual(len(self.work.page_meanings), 8)
        self.assertIsNone(self.work.known_page(tree_goals.request(self.question, "fixture.exe"), False))
        self.stop.set()
        self.ask("Where do I switch from spacing to millimeters?")
        self.assertEqual(len(self.work.page_meanings), 7)

    def test_abstain_and_cross_domain_choice_cannot_navigate(self):
        for answer in ("abstain", "colors", "select 1", "units then open", None):
            self.model.choose.return_value = answer, 10
            self.assertEqual(self.ask().outcome, "abstain")
            self.assertFalse(self.work.tree_replay)
        self.navigate.assert_not_called()

    def test_changed_lease_and_input_during_inference_stop_before_navigation(self):
        def replace_lease(*_):
            self.work.check = Mock()
            return "units", 42

        self.model.choose.side_effect = replace_lease
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.ask()
        self.work.check.image_name.return_value = "fixture.exe"
        self.guard.check.side_effect = ProbeError("tabs_cancelled")
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.ask()
        self.navigate.assert_not_called()

    def test_multiple_or_sensitive_topics_never_enter_model(self):
        for question in ("Where do I change my password with hotkeys?",
                         "Where can I use shortcut keys then open a terminal?",
                         "Where can I change colors and fonts?",
                         "Where can I adjust the audio buffer for drawing grid spacing?",
                         "How do I switch from inches to millimeters in Windows?",
                         "Where can I choose a font for my passwords?",
                         "Where can I switch to my microphone in Zoom?",
                         "Show me where to enable the MIDI script",
                         "Where can I use the shortcut keys to delete a file?"):
            self.assertIsNone(tree_goals.request(question, "fixture.exe"), question)
        self.session.model_call.assert_not_called()

    def test_failed_grounding_cannot_arm_replay(self):
        self.model.choose.return_value = "units", 50
        for status in ("missing", "ambiguous", "changed", "interrupted", "uncertain", "limit"):
            self.work.tree_replay = "old"
            self.navigate.return_value = status
            self.assertEqual(self.ask().outcome, status)
            self.assertFalse(self.work.tree_replay)

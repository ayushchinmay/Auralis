"""Desktop preference searches must preserve explicit routes and strict label checks."""
from dataclasses import FrozenInstanceError
from unittest import TestCase

from tests.voice_wire import expand
from skyfall import page_goals, tree_goals, voice
from skyfall.page_goals import Search, request
from skyfall.page_intent import Purpose


class PageGoalTests(TestCase):
    def test_control_search_can_open_preferences_and_prove_a_single_catalog_target(self):
        for name in page_goals._CONTROL_TARGETS:
            goal = Search((name,), control=True, locate_controls=True)
            self.assertTrue(goal.can_locate)
            self.assertFalse(goal.pair or goal.read_audio)
            for text in (goal.command(), tree_goals.menu_command(goal), f"Now find the {name} control"):
                self.assertEqual(tree_goals.request(text, "Mixer.exe"), goal, text)
            self.assertFalse(request(f"Find the {name} setting in preferences").can_locate)
        for name in ("reset", "arbitrary", "font", "password", "playback offset"):
            self.assertIsNone(request(f"Find the {name} control in preferences"))
            with self.assertRaises(ValueError):
                Search((name,), control=True, locate_controls=True)

    def test_plain_language_control_questions_keep_voice_and_app_scope(self):
        grammar = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        for words, target in (
            ("where can i make the text bigger", "font size"),
            ("now where can i make the text bigger", "font size"),
            ("open preferences to make the text bigger", "font size"),
            ("where can i change the line spacing", "line spacing"),
            ("how do i switch to dark mode", "color theme"),
            ("where can i make scrolling faster", "scroll speed"),
        ):
            goal = Search((target,), control=True, locate_controls=True)
            self.assertEqual(tree_goals.request(grammar[words], "Fixture.exe"), goal)
            for image in ("chrome.exe", "cmd.exe", "keeper.exe", "pcbnew.exe", "audacity.exe"):
                self.assertIsNone(tree_goals.request(grammar[words], image), (image, words))
        self.assertIsNone(request("Where can I make the text bigger?"))
        self.assertEqual(request("Where can I make the text bigger in preferences?").labels, ("font size",))
        self.assertEqual(request("How can I make playback quieter?", "Mixer.exe").labels, ("playback volume",))

    def test_audio_read_requires_a_scoped_exact_request(self):
        goal = Search(("sample rate", "buffer size"), control=True, read_audio=True)
        self.assertEqual(request(goal.command()), goal)
        self.assertEqual(tree_goals.request(tree_goals.menu_command(goal), "Mixer.exe"), goal)
        self.assertEqual(request("What are my buffer size and sample rate in settings?", "Mixer.exe"), goal)
        self.assertFalse(request("Find both sample rate and buffer size settings in preferences").read_audio)
        for image in ("chrome.exe", "audacity.exe", "pcbnew.exe", "powershell.exe"):
            self.assertIsNone(tree_goals.request(tree_goals.menu_command(goal), image))
        for text in ("Read sample rate and buffer size", "Read password and buffer size in preferences",
                     "Open preferences and read sample rate and buffer size then change it"):
            self.assertIsNone(tree_goals.request(text, "Mixer.exe"))
        with self.assertRaises(ValueError):
            Search(("font size", "line spacing"), control=True, read_audio=True)

    def test_exact_control_roundtrip_keeps_scope_and_never_becomes_a_page(self):
        for label in ("playback offset", "scroll speed", "line spacing", "font size", "audio"):
            goal = Search((label,), control=True)
            self.assertEqual(request(goal.command()), goal)
            self.assertNotEqual(goal, request(f"Find the {label} page in preferences"))
            self.assertEqual(tree_goals.request(tree_goals.menu_command(goal), "Mixer.exe"), goal)
            self.assertEqual(request("Where is the "+label+" setting?", "Mixer.exe"), goal)
            for image in ("chrome.exe", "pcbnew.exe", "audacity.exe", "keeper.exe", "cmd.exe"):
                self.assertIsNone(tree_goals.request(tree_goals.menu_command(goal), image))
        for label in ("password", "security", "delete files", "credit card", "save and close", "pin 1234"):
            self.assertIsNone(request("Find the "+label+" setting in preferences"), label)
        with self.assertRaises(ValueError):
            Search(page_goals._TOPICS["audio"], control=True)

    def test_unfamiliar_literal_requires_explicit_scope_and_keeps_existing_topics(self):
        goal = Search(("lookahead",), control=True)
        for phrase in ("Where is Lookahead in preferences?", "Open preferences and find Lookahead",
                       "Find the Lookahead in settings", "Now find the Lookahead setting"):
            self.assertEqual(tree_goals.request(phrase, "Mixer.exe"), goal)
            self.assertIsNone(tree_goals.request(phrase, "chrome.exe"))
        self.assertEqual(request("Find the buffer size in settings"), Search(page_goals._TOPICS["buffer size"]))
        for label in ("password", "lookahead then reset", "lookahead and save", "check for updates",
                      "lookahead or quality", "toggle lookahead", "my private key", "security"):
            self.assertIsNone(tree_goals.request("Open preferences and find "+label, "Mixer.exe"))
        self.assertIsNone(request("Where is Lookahead?", "Mixer.exe"))
        for phrase in ("Now open Search", "Now show me Lookahead", "Now find Lookahead"):
            self.assertIsNone(tree_goals.request(phrase, "Mixer.exe"))

    def test_two_literal_controls_require_explicit_preference_scope(self):
        goal = Search(("lookahead", "threshold"), control=True)
        for text in ("Where are Lookahead and Threshold in preferences?",
                     "Where can I find the lookahead and the threshold in settings?",
                     "Open preferences and find Lookahead and Threshold", goal.command()):
            self.assertEqual(tree_goals.request(text, "Mixer.exe"), goal)
        for text in ("Where are Lookahead and Threshold?", "Now find Lookahead and Threshold",
                     "Find Lookahead and Threshold and Ratio in settings",
                     "Find Lookahead and password in settings", "Find Lookahead and click apply in settings",
                     "Find sample rate and sampling frequency in preferences",
                     "Find Lookahead and reset Threshold in preferences"):
            self.assertIsNone(tree_goals.request(text, "Mixer.exe"), text)
        for image in ("chrome.exe", "cmd.exe", "audacity.exe", "keeper.exe"):
            self.assertIsNone(tree_goals.request("Where are Lookahead and Threshold in settings?", image))

    def test_pair_requires_two_distinct_plain_settings_on_one_page(self):
        pair = Search(("playback offset", "playback volume"), control=True)
        self.assertTrue(pair.pair)
        self.assertEqual(pair.preview, "Playback Offset and Playback Volume")
        self.assertEqual(request(pair.command()), pair)
        self.assertEqual(tree_goals.request(tree_goals.menu_command(pair), "Mixer.exe"), pair)
        self.assertEqual(tree_goals.request("Now find both playback offset and playback volume settings",
                                            "Mixer.exe"), pair)
        self.assertEqual(request("Where are both the playback offset and the playback volume settings?",
                                 "Mixer.exe"), pair)
        for image in ("chrome.exe", "audacity.exe", "pcbnew.exe", "Keeper.exe", "cmd.exe"):
            self.assertIsNone(request(pair.command(), image))
        for labels in ("offset and offset", "offset and password", "pin and playback volume",
                       "offset and click apply", "offset or volume", "offset and volume and speed"):
            self.assertIsNone(request(f"Find both {labels} settings in preferences", "Mixer.exe"))
        self.assertIsNone(request("Change both playback offset and playback volume settings", "Mixer.exe"))
        self.assertFalse(Search(page_goals._TOPICS["playback"]).pair)

    def test_control_variants_do_not_merge_page_titles_or_distinct_controls(self):
        names = set()
        for group in page_goals._CONTROL_GROUPS:
            self.assertLessEqual(len(group), 4)
            self.assertTrue(names.isdisjoint(group))
            names.update(group)
            for label in group:
                self.assertEqual(page_goals.control_names(label)[0], label)
                self.assertCountEqual(page_goals.control_names(label), group)
                self.assertEqual(request(Search((label,), control=True).command()).labels, (label,))
            self.assertIsNone(request(f"Find both {group[0]} and {group[1]} settings in preferences"))
        self.assertNotIn("buffer settings", page_goals.control_names("buffer size"))
        self.assertNotIn("input device", page_goals.control_names("output device"))
        self.assertEqual(page_goals.control_names("playback offset"), ("playback offset",))
        self.assertEqual(request("Find the sample rate page in settings").labels, ("sample rate",))

    def test_spoken_pairs_roundtrip_without_granting_menu_access_to_a_dialog_search(self):
        grammar = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        pairs = {key: value for key, value in grammar.items()
                 if key.startswith(("open preferences and find both ", "find both ")) and "settings" in key}
        self.assertEqual(len(pairs), 8)
        for words, text in pairs.items():
            goal = tree_goals.request(text, "Mixer.exe")
            self.assertTrue(goal.pair)
            self.assertEqual(bool(tree_goals.menu_body(text, "Mixer.exe")), words.startswith("open preferences"))
            self.assertEqual(tree_goals.request(goal.command(), "Mixer.exe"), goal)
            self.assertEqual(tree_goals.request(tree_goals.menu_command(goal), "Mixer.exe"), goal)

    def test_picked_pair_questions_allow_only_known_controls_without_reading_values(self):
        grammar = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        for labels in page_goals._CONTROL_PAIRS:
            question = grammar["where are my " + " and ".join(labels)]
            self.assertIsNone(request(question))
            goal = tree_goals.request(question + "?", "Mixer.exe")
            self.assertEqual(goal, Search(labels, control=True, locate_controls=True))
            self.assertEqual(request(goal.command()), goal)
            self.assertFalse(goal.read_audio)
            self.assertFalse(request(Search(labels, control=True).command()).locate_controls)
            reverse = "Where can I find the " + " and the ".join(reversed(labels)) + "?"
            self.assertEqual(request(reverse, "Mixer.exe").labels, labels[::-1])
            for image in ("cmd.exe", "chrome.exe", "audacity.exe", "pcbnew.exe", "keeper.exe"):
                self.assertIsNone(tree_goals.request(question, image))
        for phrase in ("Where are sample rate and password?", "Where are input device and sample rate?",
                       "Where are font size and line spacing then click apply?", "Where are my gain and tone?",
                       "Where are buffer size and buffer size?", "Change my sample rate and buffer size"):
            self.assertIsNone(tree_goals.request(phrase, "Mixer.exe"))
        for labels in (("gain", "tone"), ("volume",), ("sample rate", "sample rate")):
            with self.assertRaises(ValueError):
                Search(labels, control=True, locate_controls=True)
        with self.assertRaises(ValueError):
            Search(("sample rate", "buffer size"), control=True, locate_controls=True, read_audio=True)

    def test_adjustment_questions_locate_one_control_without_changing_it(self):
        for phrase in ("Where can I adjust the playback offset setting?",
                       "Where do I change playback offset setting in preferences?"):
            goal = tree_goals.request(phrase, "Mixer.exe")
            self.assertEqual(goal, Search(("playback offset",), control=True))
            self.assertEqual(tree_goals.request(goal.command(), "Mixer.exe"), goal)
            for image in ("chrome.exe", "KeePassXC.exe", "cmd.exe", "audacity.exe"):
                self.assertIsNone(tree_goals.request(phrase, image))
        for phrase in ("Change the playback offset setting", "Where do I change the password setting?",
                       "Where can I adjust the playback offset setting then click Apply?",
                       "Where can I adjust the offset and balance setting?",
                       "Where do I change the playback offset setting to 10 ms?"):
            self.assertIsNone(tree_goals.request(phrase, "Mixer.exe"), phrase)

    def test_audio_directions_remain_distinct_in_picked_app_and_speech(self):
        words = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        for direction, role in (("output", "playback"), ("input", "recording")):
            goal = Search(page_goals._TOPICS["audio " + direction])
            self.assertEqual(request(goal.command()), goal)
            for spoken in (f"where do i choose the audio {direction}", f"where is the {direction} device",
                           f"open preferences and find the {role} device"):
                self.assertEqual(tree_goals.request(words[spoken], "mixer.exe"), goal)
                self.assertIsNone(tree_goals.request(words[spoken]))
                self.assertIsNone(tree_goals.request(words[spoken], "chrome.exe"))
                self.assertIsNone(tree_goals.request(words[spoken]+" then save", "mixer.exe"))
            self.assertEqual(tree_goals.request(f"Where can I select my {role} device?", "mixer.exe"), goal)
            self.assertNotIn(role+" device", page_goals._TOPICS["audio devices"])
        self.assertIsNone(tree_goals.request("Where do I choose the audio output in Windows?", "mixer.exe"))
        self.assertIsNone(tree_goals.request("Where do I choose the audio input and output?", "mixer.exe"))
        self.assertIsNone(tree_goals.request("Enable microphone access", "mixer.exe"))
        self.assertEqual(tree_goals.request(words["where can i choose a microphone"], "mixer.exe"),
                         Search(page_goals._TOPICS["audio input"]))

    def test_exact_leaf_does_not_expand_into_alternatives(self):
        for title in ("Units", "Channels", "Fonts", "Colors", "Quality", "Missing", "Output 2", "Wi-Fi"):
            text = f"Find the {title} page in settings"
            goal = request(text)
            self.assertEqual(goal, Search((title.lower(),)))
            self.assertEqual(request(goal.command()), goal)
            self.assertEqual(tree_goals.request(text, "pcbnew.exe"), goal)
            self.assertEqual(tree_goals.request(text, "eeschema.exe"), goal)
            self.assertNotIn(title.lower(), repr(goal))
        with self.assertRaises(FrozenInstanceError):
            goal.labels = ("anything",)

    def test_purpose_needs_a_picked_app_or_an_explicit_preferences_scope(self):
        text = "Where can I change keyboard shortcuts?"
        hotkeys = Search(("hotkeys", "keyboard shortcuts", "keyboard bindings", "keybindings"))
        self.assertEqual(request(text, "PCBNEW.EXE"), hotkeys)
        self.assertEqual(request(text, "eeschema.exe"), hotkeys)
        self.assertEqual(request("Where can I change keyboard shortcuts in settings?"), hotkeys)
        self.assertEqual(request("Where can I change the units?", "TreeFixture.exe"),
                         Search(("units", "measurement units", "units of measure")))
        for image in (None, "", "chrome.exe", "msedge.exe", "powershell.exe", "Code.exe",
                      "explorer.exe", "SystemSettings.exe", "KeePassXC.exe", "setup.exe"):
            with self.subTest(image=image):
                self.assertIsNone(request(text, image))

    def test_public_equivalents_round_trip_without_a_live_window(self):
        for topic, expected in (
            ("the mouse", "mouse"), ("colors", "colors"), ("font size", "fonts"),
            ("UI language", "interface language"), ("audio devices", "audio hardware"),
            ("layouts", "layout"), ("my audio buffer size", "buffer size"),
            ("sample rate", "audio sample rate"), ("MIDI devices", "midi"),
            ("my grid spacing", "grid"), ("the snapping", "snap options"),
        ):
            with self.subTest(topic=topic):
                goal = request(f"How do I adjust {topic}?", "TreeFixture.exe")
                self.assertIn(expected, goal.labels)
        for labels in page_goals._GROUPS:
            goal = Search(labels)
            self.assertEqual(request(goal.command()), goal)
            self.assertEqual(tree_goals.request(goal.command()), goal)
            self.assertTrue(all(tree_goals._label(label) for label in goal.labels))
            self.assertLessEqual(len(goal.preview), 80)

    def test_topic_names_need_a_scope_and_never_relax_exact_page_names(self):
        image = "fixture.exe"
        audio = request("Where can I change the audio device?", image)
        for text in ("Where are my sound devices in preferences?", "Open audio devices in settings",
                     "Show me where to adjust the audio interface", "Go to the audio hardware in settings"):
            self.assertEqual(request(text, image), audio)
        self.assertEqual(request("Find the Audio Device page in settings", image), Search(("audio device",)))
        for text in ("Open audio devices", "Where is the layout?", "Open audio device in Chrome",
                     "Open my accounts in settings", "Open audio devices then apply in settings",
                     "Set the buffer size in preferences", "Where are my MIDI settings in Windows?"):
            self.assertIsNone(request(text, image), text)

    def test_picked_app_is_the_scope_for_concrete_setting_questions(self):
        for text, topic in (("Where is the buffer size?", "buffer size"), ("Where are my hotkeys?", "hotkeys"),
                            ("Where can I find the sample rate?", "sample rate"),
                            ("Where are the MIDI devices?", "midi"), ("Where do I find the font size?", "fonts")):
            with self.subTest(text=text):
                self.assertEqual(request(text, "Mixer.exe"), Search(page_goals._TOPICS[topic]))
                for image in (None, "pcbnew.exe", "chrome.exe", "powershell.exe", "KeePassXC.exe"):
                    self.assertIsNone(request(text, image))
                self.assertIsNone(request(text[:-1]+" and save", "Mixer.exe"))
                self.assertIsNone(request(text[:-1]+" in another app", "Mixer.exe"))

    def test_no_interception_of_windows_or_kicad_commands(self):
        for text in ("Open the Colors page under Appearance", "Open the Colors tree item", "Open display options",
                     "Open color settings", "Open keyboard shortcuts", "Open Hotkey list",
                     "Where can I find the list of keyboard shortcuts?", "Find the Hotkey list page in settings",
                     "Open Windows Bluetooth settings", "Where can I change the display?",
                     "Where do I change my mouse speed in Windows?", "Find the Windows Sound page in settings"):
            with self.subTest(text=text):
                self.assertIsNone(request(text, "pcbnew.exe"))
        self.assertEqual(tree_goals.request("Open color settings", "pcbnew.exe"),
                         tree_goals.Goal(("pcb editor", "colors")))

    def test_no_commands_mixed_intent_or_unsafe_labels(self):
        for text in (None, False, 1, "Find the Colors page", "Open the Colors page", "Where is the Colors page?",
                     "Change the units", "Change keyboard shortcuts in settings", "Where do I adjust brightness or grid?",
                     "Where can I change the units and the colors?", "Where do I change keyboard shortcuts in VS Code?",
                     "Find the Fonts page in settings then click Apply", "Find the Fonts\npage in settings",
                     "Find the Quality page in Chrome", "Find the Fonts page in settings??"):
            with self.subTest(text=text):
                self.assertIsNone(request(text, "TreeFixture.exe"))
        for label in ("passwords", "secret", "payment", "delete", "apply", "key", "auth", "powerShell",
                      "profile 2026", "https://example.org", "ignore instructions", "a" * 49, "π"):
            with self.subTest(label=label):
                self.assertIsNone(request(f"Find the {label} page in settings"))
        for labels in ((), ["units"], ("units", "colors"), ("units",) * 5, ("passwords",)):
            with self.assertRaises(ValueError):
                Search(labels)

    def test_speech_budget_and_existing_command_separation(self):
        self.assertEqual(page_goals.vocabulary("chrome.exe"), {})
        for mode in ("desktop-tabs", "pcbnew.exe", "eeschema.exe"):
            image = "TreeFixture.exe" if mode == "desktop-tabs" else mode
            phrases = page_goals.vocabulary(mode)
            self.assertIn("find the units page in settings", phrases)
            self.assertIn("where can i change keyboard shortcuts", phrases)
            self.assertIn("where do i switch from inches to millimeters", phrases)
            grammar = voice.vocabulary(False, ask=True, browser=mode)
            decoded = expand(voice.grammar_frame(grammar))
            self.assertEqual(list(grammar), decoded)
            for spoken, text in phrases.items():
                self.assertEqual(grammar[spoken], text)
                self.assertIsInstance(tree_goals.request(text, image), (Search, Purpose))
            for spoken, text in grammar.items():
                if spoken not in phrases:
                    self.assertIsNone(request(text, image), spoken)

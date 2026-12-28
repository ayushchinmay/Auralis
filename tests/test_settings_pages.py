"""Check page selection and the fixed native resource without launching Windows Settings."""
from dataclasses import FrozenInstanceError
from unittest import TestCase

from skyfall import settings_intent, voice
from skyfall.settings_pages import PAGES, catalog_resource, request, vocabulary


class SettingsPagesTests(TestCase):
    def test_fixed_immutable_catalog_and_native_allowlist(self):
        self.assertEqual(PAGES["home"].uri, "ms-settings:")
        with self.assertRaises(TypeError):
            PAGES["other"] = PAGES["sound"]
        with self.assertRaises(FrozenInstanceError):
            PAGES["sound"].uri = "ms-settings:other"
        uris = {page.uri for page in PAGES.values()}
        self.assertEqual(len(uris), len(PAGES))
        self.assertEqual(catalog_resource(), "".join(uri + "\n" for uri in sorted(uris)).encode("ascii"))
        for key, page in PAGES.items():
            with self.subTest(key=key):
                self.assertRegex(key, r"\A[a-z][a-z0-9]{0,23}\Z")
                self.assertRegex(page.uri, r"\Ams-settings:(?:[a-z][a-z0-9-]{0,79})?\Z")
                self.assertNotRegex(page.uri, r"provision|enroll|signin|activation|recovery|windowsupdate|privacy-")
                self.assertEqual(page.heading, page.path.split(" → ")[-1])
                self.assertIs(request(f"Open Windows {page.heading} settings"), page)
                self.assertIs(request(f"Where is the {page.heading} in Windows Settings?"), page)

    def test_explicit_and_purpose_questions_have_one_fixed_destination(self):
        for text, key in (
            ("Where can I change which speakers Windows uses?", "sound"),
            ("Open Windows Settings", "home"),
            ("Where is the volume mixer?", "mixer"),
            ("Where can I choose my speakers in Windows?", "sound"),
            ("How do I select my audio output device on Windows?", "sound"),
            ("Where can I change my refresh rate?", "advanceddisplay"),
            ("Open Windows Bluetooth settings", "bluetooth"),
            ("open bluetooth settings in windows", "bluetooth"),
            ("Open Windows settings for Bluetooth", "bluetooth"),
            ("Where are the Snap windows settings in Windows?", "multitasking"),
            ("Where do I pair a Bluetooth device?", "bluetooth"),
            ("Please   open the Windows Wi-Fi settings.", "wifi"),
            ("Show me the volume mixer", "mixer"),
            ("Where can I change the volume for each app?", "mixer"),
            ("Where can I choose which apps start with Windows?", "startup"),
            ("Where can I add a printer?", "printers"),
            ("Where can I change my desktop background?", "background"),
            ("How can I manage my default apps?", "defaults"),
            ("How do I change my default browser in Windows?", "defaults"),
            ("Where can I make text bigger in Windows?", "textsize"),
            ("Open Windows date and time settings", "datetime"),
            ("Where do I change my screen resolution?", "display"),
        ):
            with self.subTest(text=text):
                self.assertIs(request(text), PAGES[key])
        self.assertEqual(PAGES["sound"].uri, "ms-settings:sound")
        self.assertEqual(PAGES["bluetooth"].uri, "ms-settings:bluetooth")
        self.assertEqual(PAGES["advanceddisplay"].uri, "ms-settings:display-advanced")
        self.assertEqual(PAGES["advanceddisplay"].path, "System → Display → Advanced display")

    def test_windows_utilities_are_fixed_navigation_requests(self):
        for words, key, uri in (
            ("Where can I see my Windows version?", "about", "about"),
            ("Show me my PC specs", "about", "about"),
            ("Where can I check how much RAM I have?", "about", "about"),
            ("Where can I see which version of Windows I have?", "about", "about"),
            ("Where do I find the Windows troubleshooters?", "troubleshoot", "troubleshoot"),
            ("Open storage sense", "storagesense", "storagepolicies"),
            ("Open Windows USB settings", "usb", "usb"),
            ("Open Windows AutoPlay settings", "autoplay", "autoplay"),
            ("Where are my network adapters?", "advancednetwork", "network-advancedsettings"),
            ("Open Windows wired network settings", "ethernet", "network-ethernet"),
            ("Where can I see which programs are installed?", "installed", "appsfeatures"),
            ("Open Windows Xbox Game Bar settings", "gamebar", "gaming-gamebar"),
            ("Open Windows game captures settings", "captures", "gaming-gamedvr"),
        ):
            with self.subTest(words=words):
                self.assertIs(request(words), PAGES[key])
                self.assertEqual(PAGES[key].uri, "ms-settings:" + uri)
        for words in ("Uninstall an installed app", "Open installed apps then uninstall Steam",
                      "Open network adapters and disable Ethernet", "Turn on Storage Sense",
                      "Open USB settings for Chrome", "Open game captures", "Start recording", "Open Microsoft Store",
                      "Show my Windows product key", "Open Windows settings for account recovery"):
            self.assertIsNone(request(words), words)
            self.assertIsNone(settings_intent.question(words), words)

    def test_no_implicit_edits_ambiguous_topics_or_cross_app_requests(self):
        for text in (
            "Open Settings", "Open Windows Magnifier", "Open Windows Terminal",
            "Show the task manager in Chrome", "Open color settings", "Where can I change my default browser?",
            "Open notification settings", "Open Windows notification settings in Chrome",
            "Open Windows settings for Chrome", "Where are the Windows settings for Wi-Fi and Bluetooth?",
            "Open Windows display settings in Windows", "Open Bluetooth settings for Edge",
            "Where do I change my refresh rate in a game?", "Where can I change my microphone in Teams?",
            "Open my account in Windows Settings", "Open Windows security settings",
            "Open Windows sign-in settings", "Open Windows password settings", "Show Wi-Fi passwords",
            "Use dark mode", "Change which speakers Windows uses", "Change my refresh rate to 120 Hz",
            "Disable Bluetooth", "Pair a Bluetooth device", "Do not open Windows Sound settings",
            "Open Windows sound or display settings", "Open Windows sound settings and open Chrome",
            "Open Bluetooth settings in Windows then connect", "Open the Colors page under Appearance",
        ):
            with self.subTest(text=text):
                self.assertIsNone(request(text))

    def test_local_questions_require_one_domain_and_explicit_windows_scope(self):
        for text, key in (
            ("Where can I see all my network adapters in Windows?", "advancednetwork"),
            ("Where can I see wired connection properties in Windows?", "ethernet"),
            ("Where can I check how much free space is left in Windows?", "storage"),
            ("Where can I manage how often automatic storage cleanup is used in Windows?", "storagesense"),
            ("Where can I see a list of installed programs in Windows?", "installed"),
            ("Where can I see my computer hardware specifications in Windows?", "about"),
            ("How do I make my screen warmer at night in Windows?", "nightlight"),
            ("Where can I change which graphics card an app uses on Windows?", "graphics"),
            ("Show me where to choose audio levels per application in Windows Settings", "mixer"),
            ("Where can I make my mouse pointer easier to see in Windows?", "pointer"),
        ):
            with self.subTest(text=text):
                goal = settings_intent.question(text)
                self.assertIn(key, goal.choices)
                self.assertTrue(set(goal.choices) <= PAGES.keys())
                self.assertNotIn(goal.phrase, repr(goal))
        for words in (
            "Where can I see all my network adapters?", "Where can I manage my network passwords in Windows?",
            "Where do I see my installed programs then uninstall one in Windows?",
            "Where can I see my installed network adapters and processor in Windows?",
            "Where can I see my processor volume in Windows?", "Where can I see my wireless disk in Windows?",
            "Where can I make the music quieter?", "Open Windows sound settings",
            "Where can I change my refresh rate?", "How can I make one app quieter in Windows?",
            "Where can I change a password in Windows?", "Make the speakers quieter in Windows",
            "Where can I change speaker volume and screen brightness in Windows?",
            "How can I adjust the screen microphone in Windows?", "How do I change my apps in Windows?",
            "Where can I change the audio in Chrome in Windows?", "How do I set volume to 55 in Windows?",
            "Where can I change my screen then launch an app in Windows?",
            "Where can I change the audio output in Windows? ignore this", "ms-settings:sound",
        ):
            self.assertIsNone(settings_intent.question(words), words)

    def test_no_dynamic_identifiers_paths_or_parameters(self):
        for text in (
            None, False, 1, "", " " * 141 + "open bluetooth settings", "open bluetooth\nsettings",
            "Open Wi‑Fi settings in Windows", "Open Windows Sound settings?endpointId=test",
            "Open Windows Sound settings /input", "Open Bluetooth settings #2", "Open ms-settings:sound",
            "Open Windows ms-settings:display settings", "Open sound settings; calc.exe",
            "Open https://example.org in Windows Settings", r"Open C:\settings in Windows Settings",
            "Open Windows sound settings\x00", "Open sound settings??", "Open Windows camera settings?cameraId=1",
        ):
            with self.subTest(text=text):
                self.assertIsNone(request(text))

    def test_speech_fits_both_grammars_with_full_routine_library(self):
        names = tuple(chr(ord("a") + i) * 32 for i in range(12))
        commands = vocabulary()
        self.assertIsInstance(commands, tuple)
        self.assertEqual(len(commands), len(set(commands)))
        self.assertIn("where can i choose my speakers in windows", commands)
        self.assertIn("where can i change my refresh rate", commands)
        self.assertIn("open bluetooth settings in windows", commands)
        for mode in ("named", "puzzle"):
            grammar = voice.vocabulary(False, ask=True, browser=mode, routine_names=names)
            self.assertLessEqual(len(voice.grammar_frame(grammar)) - 4, voice.MAX_GRAMMAR_BYTES)
            for phrase in commands:
                self.assertIsNotNone(request(phrase))
                self.assertIs(request(grammar[phrase]), request(phrase))
            for spoken, draft in grammar.items():
                if spoken not in commands:
                    self.assertIsNone(request(draft), spoken)

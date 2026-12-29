"""Test the controller without a desktop, user profile, inference or microphone."""
from io import BytesIO
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import audit, tree_goals, tree_navigation, voice
from skyfall.ask import Workspace
from skyfall.interruption import DispatchGuard
from skyfall.ollama import ProbeError
from skyfall.preference_window import PreferencesGuard


class TreeNavigationTests(TestCase):
    def setUp(self):
        self.stop = Event()
        self.goal = tree_goals.request("Open settings tree Preferences > Display > Units")
        self.child = SimpleNamespace(stdin=BytesIO())

    def exchange(self, replies, *, goal=None, limit=5, progress=None, allow_tabs=True, category=None):
        def verify():
            if self.stop.is_set():
                raise ProbeError("tabs_cancelled")

        lines = iter(replies)
        return tree_navigation.exchange(self.child, lambda **kw: next(lines), goal or self.goal,
                                        limit, verify, self.stop, progress, allow_tabs=allow_tabs, category=category)

    def commands(self):
        return self.child.stdin.getvalue().splitlines()

    def test_control_search_only_approves_category_and_tab_visits(self):
        goal = tree_goals.request("Find playback offset setting in preferences")
        self.assertEqual(self.exchange(["visit 1", "inspect 2", "reached"], goal=goal), "opened")
        self.assertEqual(self.commands(), [b"control 5 cGxheWJhY2sgb2Zmc2V0", b"go", b"go"])
        for action in ("select 1", "expand 1", "invoke 1", "opened", "present 1"):
            self.child.stdin = BytesIO()
            with self.assertRaisesRegex(ProbeError, "tabs_unverified"):
                self.exchange([action], goal=goal)
            self.assertNotIn(b"go", self.commands())
        with self.assertRaisesRegex(ProbeError, "tabs_invalid_request"):
            self.exchange([], goal=goal, allow_tabs=False)

    def test_control_alternatives_keep_two_independent_groups_and_one_budget(self):
        from base64 import b64decode
        from skyfall.page_goals import control_names
        goal = tree_goals.request("Find both sample rate and buffer size settings in preferences")
        self.assertEqual(self.exchange(["visit 1", "inspect 2", "reached"], goal=goal, limit=4), "opened")
        header, *actions = self.commands()
        self.assertLessEqual(len(header), 340)
        mode, budget, *groups = header.split()
        self.assertEqual((mode, budget, actions), (b"pair", b"4", [b"go", b"go"]))
        self.assertEqual([tuple(b64decode(part, validate=True).decode("ascii") for part in group.split(b":"))
                          for group in groups], [control_names(label) for label in goal.labels])
        self.child.stdin = BytesIO()
        exact = tree_goals.request("Find the sample rate page in settings")
        self.assertEqual(self.exchange(["present"], goal=exact), "present")
        self.assertNotIn(b":", self.commands()[0])

    def test_audio_readings_are_explicit_bounded_and_separate_from_label_search(self):
        goal = tree_goals.request("Read sample rate and buffer size in preferences")
        pair = tree_goals.request("Find both sample rate and buffer size settings in preferences")
        self.assertNotEqual(tree_navigation._hint_key(goal), tree_navigation._hint_key(pair))
        hint = tree_navigation.CategoryHint()
        result = self.exchange(["visit 1", "inspect 2", "reached 1 1 audio 44100 128"],
                               goal=goal, category=hint, limit=4)
        self.assertEqual(result, tree_navigation.AudioReading("opened", 44100, 128))
        self.assertNotIn("44100", repr(result))
        self.assertEqual((hint.verified, hint.verified_tab), (1, 1))
        self.assertTrue(self.commands()[0].startswith(b"audio-0 4 "))
        self.assertEqual(self.exchange(["present audio 48000 256"], goal=goal).samples, 256)
        for reply in ("present", "present audio 7999 128", "present audio 768001 128",
                      "present audio 48000 0", "present audio 48000 65537", "reached audio 48000 256",
                      "present audio 48000 256 extra", "present audio 48.0 256", "select 1"):
            with self.assertRaisesRegex(ProbeError, "tabs_unverified"):
                self.exchange([reply], goal=goal)
        with self.assertRaisesRegex(ProbeError, "tabs_unverified"):
            self.exchange(["present audio 48000 256"], goal=pair)

    def test_pair_keeps_one_move_budget_and_independent_hint(self):
        goal = tree_goals.request("Find both playback offset and playback volume settings in preferences")
        single = tree_goals.request("Find the playback offset setting in preferences")
        self.assertNotEqual(tree_navigation._hint_key(goal), tree_navigation._hint_key(single))
        hint = tree_navigation.CategoryHint()
        self.assertEqual(self.exchange(["visit 1", "inspect 2", "reached 1 1"], goal=goal,
                                       category=hint, limit=4), "opened")
        self.assertEqual(self.commands(), [b"pair-0 4 cGxheWJhY2sgb2Zmc2V0 cGxheWJhY2sgdm9sdW1l", b"go", b"go"])
        self.assertEqual((hint.verified, hint.verified_tab), (1,1))
        for reply in ("expand 1", "select 1", "invoke 1", "opened", "reached", "present 7"):
            self.child.stdin = BytesIO()
            with self.assertRaisesRegex(ProbeError, "tabs_unverified"):
                self.exchange([reply], goal=goal, category=hint)
            self.assertNotIn(b"go", self.commands())
        with self.assertRaisesRegex(ProbeError, "tabs_invalid_request"):
            self.exchange([], goal=goal, allow_tabs=False)
        with self.assertRaisesRegex(ProbeError, "tabs_unverified"):
            self.exchange(["visit 1", "inspect 2"], goal=goal, limit=3)

    def test_fresh_acknowledgment_per_action(self):
        progress = []
        state = self.exchange(["expand 2", "select 3", "opened"], progress=lambda *row: progress.append(row))
        self.assertEqual("opened", state)
        self.assertEqual(progress, [(2, 3, "Expanding category"), (3, 3, "Selecting page")])
        self.assertEqual(self.commands(), [b"tree 5 cHJlZmVyZW5jZXM= ZGlzcGxheQ== dW5pdHM=", b"go", b"go"])

    def test_already_selected_and_missing_do_not_dispatch(self):
        for state in ("present", "missing", "ambiguous", "unavailable", "changed", "uncertain"):
            self.assertEqual(self.exchange([state]), state)
        self.assertNotIn(b"go", self.commands())

    def test_no_ack_for_invalid_reordered_or_excess_actions(self):
        for replies, sent in ((["expand 2", "expand 2"], 1), (["expand 2", "expand 1"], 1),
                              (["select 3", "select 3"], 1), (["select 3", "present"], 1),
                              (["select 1"], 0), (["expand 3"], 0), (["select 5"], 0),
                              (["invoke 3"], 0), (["opened"], 0), (["limit"], 0)):
            with self.subTest(replies=replies):
                self.child.stdin = BytesIO()
                with self.assertRaises(ProbeError):
                    self.exchange(replies)
                self.assertEqual(self.commands().count(b"go"), sent)
        self.child.stdin = BytesIO()
        with self.assertRaises(ProbeError):
            self.exchange(["expand 1", "select 3"], limit=1)
        self.assertEqual(self.commands().count(b"go"), 1)

    def test_interruption_before_action(self):
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.exchange(["select 3"], progress=lambda *args: self.stop.set())
        self.assertNotIn(b"go", self.commands())

    def test_discovery_requires_consecutive_acknowledgments_and_reserves_selection(self):
        goal = tree_goals.request("Find the Units page in settings")
        self.assertEqual(self.exchange(["expand 1", "expand 2", "select 3", "opened"], goal=goal, limit=3),
                         "opened")
        self.assertEqual(self.commands(), [b"discover 3 dW5pdHM=", b"go", b"go", b"go"])
        self.child.stdin = BytesIO()
        self.assertEqual(self.exchange(["limit"], limit=1, goal=goal), "limit")
        self.assertNotIn(b"go", self.commands())
        for replies, sent in ((["expand 2"], 0), (["expand 1", "select 1"], 1),
                              (["expand 1", "expand 2"], 1), (["select 1", "select 2"], 1),
                              (["expand 1", "opened"], 1), (["opened"], 0), (["limit"], 0)):
            with self.subTest(replies=replies):
                self.child.stdin = BytesIO()
                with self.assertRaises(ProbeError):
                    self.exchange(replies, limit=2, goal=goal)
                self.assertEqual(self.commands().count(b"go"), sent)

    def test_discovery_never_sends_user_question_or_model_output(self):
        text = "Where do I switch from inches to millimeters?"
        intent = tree_goals.request(text, "app.exe")
        self.assertIsNotNone(intent)
        with self.assertRaisesRegex(ProbeError, "tabs_invalid_request"):
            self.exchange(["select 1", "opened"], goal=intent)
        self.assertEqual(self.commands(), [])
        goal = tree_goals.request("Where can I change keyboard shortcuts?", "app.exe")
        self.assertEqual(self.exchange(["select 1", "opened"], goal=goal), "opened")
        self.assertEqual(len(self.commands()[0].split()), 6)

    def test_settings_tab_search_requires_verified_arrival_or_return(self):
        query = tree_goals.request("Where can I adjust the buffer size?", "fixture.exe")
        for replies, expected in (
            (["visit 1", "reached"], "opened"),
            (["visit 1", "select 2", "opened"], "opened"),
            (["visit 1", "return 2", "returned_ambiguous"], "returned_ambiguous"),
            (["visit 1", "visit 2", "return 3", "returned_missing"], "returned_missing"),
            (["visit 1", "visit 2", "return 3", "returned_limit"], "returned_limit"),
        ):
            with self.subTest(replies=replies):
                self.child.stdin = BytesIO()
                self.assertEqual(self.exchange(replies, goal=query, limit=3), expected)
                self.assertEqual(self.commands()[1:], [b"go"] * (len(replies) - 1))

    def test_keep_tree_and_tab_protocols_separate_and_reserve_a_move(self):
        query = tree_goals.request("Find the Units page in settings")
        for replies, sent in (
            (["visit 1", "opened"], 1), (["visit 1", "missing"], 1),
            (["visit 1", "visit 2"], 1), (["visit 1", "expand 2"], 1),
            (["expand 1", "visit 2"], 1), (["visit 1", "present"], 1),
            (["select 1", "reached"], 1), (["visit 1", "select 2", "reached"], 2),
            (["visit 1", "return 2", "select 3"], 2), (["visit 1", "return 2", "reached"], 2),
            (["visit 1", "return 2", "opened"], 2), (["return 1"], 0),
            (["reached"], 0), (["returned_missing"], 0), (["returned_limit"], 0),
        ):
            with self.subTest(replies=replies):
                self.child.stdin = BytesIO()
                with self.assertRaises(ProbeError):
                    self.exchange(replies, goal=query, limit=2)
                self.assertEqual(self.commands().count(b"go"), sent)
        for goal, allow in ((self.goal, True), (query, False)):
            self.child.stdin = BytesIO()
            with self.assertRaises(ProbeError):
                self.exchange(["visit 1"], goal=goal, allow_tabs=allow)
            self.assertNotIn(b"go", self.commands())

    def test_input_blocks_the_return_trip_too(self):
        query = tree_goals.request("Where can I adjust the buffer size?", "fixture.exe")
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.exchange(["visit 1", "return 2"], goal=query,
                          progress=lambda i, total, title: self.stop.set() if i == 2 else None)
        self.assertEqual(self.commands().count(b"go"), 1)

    def test_nested_search_accounts_for_both_returns(self):
        topic = tree_goals.request("Where do I choose the audio output?", "mixer.exe")
        for replies, limit, expected in (
            (["inspect 1", "reached"], 2, "opened"),
            (["inspect 1", "back 2", "returned_missing"], 2, "returned_missing"),
            (["visit 1", "inspect 2", "reached"], 4, "opened"),
            (["visit 1", "inspect 2", "inspect 3", "back 4", "return 5", "returned_ambiguous"],
             5, "returned_ambiguous"),
            (["visit 1", "return 2", "returned_limit"], 3, "returned_limit"),
            (["inspect 1", "back 2", "visit 3", "reached"], 4, "opened"),
            (["visit 1", "inspect 2", "back 3", "visit 4", "select 5", "opened"], 5, "opened"),
        ):
            with self.subTest(replies=replies):
                self.child.stdin = BytesIO()
                self.assertEqual(self.exchange(replies, goal=topic, limit=limit), expected)
                self.assertEqual(self.commands()[1:], [b"go"] * (len(replies) - 1))

    def test_nested_probe_cannot_exhaust_the_return_budget_or_skip_a_level(self):
        topic = tree_goals.request("Where is the input device?", "mixer.exe")
        for replies, limit, sent in (
            (["inspect 1"], 1, 0), (["back 1"], 3, 0), (["visit 1", "back 2"], 3, 1),
            (["visit 1", "inspect 2"], 3, 1), (["visit 1", "inspect 2", "inspect 3"], 4, 2),
            (["visit 1", "inspect 2", "return 3"], 4, 2), (["visit 1", "inspect 2", "visit 3"], 4, 2),
            (["visit 1", "inspect 2", "back 3", "reached"], 4, 3),
            (["inspect 1", "select 2"], 3, 1), (["inspect 1", "back 2", "inspect 3"], 5, 2),
            (["expand 1", "inspect 2"], 4, 1), (["inspect 1", "returned_missing"], 4, 1),
            (["inspect 1", "present"], 2, 1), (["inspect 1", "missing"], 3, 1),
        ):
            with self.subTest(replies=replies):
                self.child.stdin = BytesIO()
                with self.assertRaises(ProbeError):
                    self.exchange(replies, limit=limit, goal=topic)
                self.assertEqual(self.commands().count(b"go"), sent)
        for goal, allow in ((topic, False), (self.goal, True),
                            (tree_goals.request("Find the Output Device page in settings"), True)):
            self.child.stdin = BytesIO()
            with self.assertRaises(ProbeError):
                self.exchange(["inspect 1"], goal=goal, allow_tabs=allow)
            self.assertNotIn(b"go", self.commands())

    def test_interruption_stops_inner_tab_and_each_restore(self):
        topic = tree_goals.request("Where is the output device?", "fixture.exe")
        for depth in (2, 3, 4):
            self.stop.clear()
            self.child.stdin = BytesIO()
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                self.exchange(["visit 1", "inspect 2", "back 3", "return 4"], goal=topic,
                              progress=lambda i, *_: self.stop.set() if i == depth else None)
            self.assertEqual(self.commands().count(b"go"), depth - 1)

    def test_category_rank_is_scoped_to_topic_discovery_and_never_approves_a_move(self):
        topic = tree_goals.request("Where is the buffer size?", "fixture.exe")
        hint = tree_navigation.CategoryHint(6)
        self.assertEqual(self.exchange(["visit 1", "reached 9"], goal=topic, category=hint), "opened")
        self.assertEqual(hint.verified, 9)
        self.assertEqual(self.commands()[0].split()[0], b"discover-6")
        self.assertEqual(self.commands()[1:], [b"go"])
        for bad in ("present 0", "opened 1", "reached 1", "present 16", "present Audio", "visit 1 2"):
            with self.subTest(bad=bad), self.assertRaises(ProbeError):
                self.exchange([bad], goal=topic, category=hint)
            self.assertEqual(hint.verified, 0)
        for goal in (self.goal, tree_goals.request("Find the Units page in settings")):
            with self.assertRaises(ProbeError):
                self.exchange(["present 6"], goal=goal, category=hint)
        for value in (-1, True, "1", 16):
            with self.assertRaises(ProbeError):
                self.exchange(["present"], goal=topic, category=tree_navigation.CategoryHint(value))
        with self.assertRaises(ProbeError):
            self.exchange(["present 6"], goal=topic)

    def test_control_hints_can_only_reorder_search(self):
        goal = tree_goals.request("Find the playback offset setting in preferences")
        hint = tree_navigation.CategoryHint(1, preferred_tab=3)
        self.assertEqual(self.exchange(["inspect 1", "reached 1 1"], goal=goal, limit=2, category=hint), "opened")
        self.assertEqual(self.commands()[0].split()[0], b"control-1-3")
        self.assertEqual((hint.verified, hint.verified_tab), (1, 1))
        for line in ("select 1", "expand 1", "present 16", "present 1 6", "reached 1 3"):
            self.child.stdin = BytesIO()
            with self.assertRaises(ProbeError):
                self.exchange([line], goal=goal, category=hint)
            self.assertNotIn(b"go", self.commands())
            self.assertEqual((hint.verified, hint.verified_tab), (0, 0))
        with self.assertRaises(ProbeError):
            self.exchange([], goal=goal, category=tree_navigation.CategoryHint(16))

    def test_neutral_control_can_reuse_a_verified_public_category(self):
        goal = tree_goals.request("Find the lookahead setting in preferences")
        hint = tree_navigation.CategoryHint(7, preferred_tab=1)
        self.assertEqual(self.exchange(["visit 1", "inspect 2", "reached 7 1"], goal=goal,
                                       limit=4, category=hint), "opened")
        self.assertEqual(self.commands()[0].split()[0], b"control-7-1")
        self.assertEqual((hint.verified, hint.verified_tab), (7, 1))

    def test_neutral_pair_hint_is_order_independent_and_cannot_authorize_reading(self):
        goal = tree_goals.request("Where are lookahead and threshold in preferences?")
        reverse = tree_goals.request("Find threshold and lookahead in settings")
        self.assertEqual(tree_navigation._hint_key(goal), tree_navigation._hint_key(reverse))
        hint = tree_navigation.CategoryHint(7, preferred_tab=1)
        self.assertEqual(self.exchange(["visit 1", "inspect 2", "reached 7 1"], goal=goal,
                                       limit=4, category=hint), "opened")
        self.assertEqual(self.commands()[0].split()[0], b"pair-7-1")
        self.assertEqual((hint.verified, hint.verified_tab), (7, 1))
        for line in ("present 16", "present 7 6", "present 7 1 audio 48000 256", "select 1"):
            self.child.stdin = BytesIO()
            with self.assertRaises(ProbeError):
                self.exchange([line], goal=reverse, category=hint)
            self.assertNotIn(b"go", self.commands())
        with self.assertRaises(ProbeError):
            self.exchange([], goal=goal, category=tree_navigation.CategoryHint(16))

    def test_pair_borrows_only_agreeing_single_category_ranks(self):
        from skyfall.page_goals import Search

        def key(*labels):
            return tree_navigation._hint_key(Search(labels, control=True))

        def hint(*labels, read=False):
            goal = Search(labels, control=True, read_audio=read)
            return tree_navigation._route_hint(cache, goal, tree_navigation._hint_key(goal))

        cache = {key("lookahead"): (7, 2)}
        self.assertEqual(hint("threshold", "lookahead"), (7, 0))
        self.assertEqual(hint("lookahead", "buffer size"), (0, 0))
        cache[key("threshold")] = (4, 1)
        self.assertEqual(hint("lookahead", "threshold"), (0, 0))
        cache[key("threshold")] = (7, 1)
        self.assertEqual(hint("lookahead", "threshold"), (7, 0))
        cache[key("threshold", "lookahead")] = (8, 3)
        self.assertEqual(hint("lookahead", "threshold"), (8, 3))
        self.assertEqual(cache, {key("lookahead"): (7, 2), key("threshold"): (7, 1)})
        cache = {key("sampling frequency"): (3, 1)}
        self.assertEqual(hint("sample rate", "buffer size"), (3, 0))
        self.assertEqual(hint("sample rate", "buffer size", read=True), (0, 0))

    def test_overlap_reorders_only_verified_categories_in_same_domain(self):
        from skyfall.page_goals import Search

        def key(*labels, read=False):
            return tree_navigation._hint_key(Search(labels, control=True, read_audio=read))

        def route(*labels):
            goal = Search(labels, control=True)
            return tree_navigation._route_hint(cache, goal, key(*labels))

        pair = key("sample rate", "buffer size")
        cache = {pair: (4, 3), "audio": (1, 2),
                 key("sample rate", "buffer size", read=True): (1, 3)}
        self.assertEqual(route("sampling frequency"), (4, 0))
        self.assertEqual(route("buffer length", "playback volume"), (4, 0))
        self.assertEqual(route("playback volume"), (0, 0))
        self.assertIn(pair, cache)
        cache[key("sample rate", "input device")] = (3, 1)
        self.assertEqual(route("sample rate"), (0, 0))
        self.assertEqual(route("buffer size", "sample rate"), (4, 3))
        self.assertNotIn(pair, cache)
        cache = {key("lookahead", "threshold"): (7, 1)}
        self.assertEqual(route("threshold"), (7, 0))
        self.assertEqual(route("lookahead", "buffer size"), (0, 0))
        self.assertNotIn("lookahead", repr(cache))

    def test_only_equivalent_control_searches_share_a_route_priority(self):
        from skyfall.page_goals import Search, _CONTROL_GROUPS

        def key(*labels):
            return tree_navigation._hint_key(Search(labels, control=True))

        for group in _CONTROL_GROUPS:
            self.assertEqual({key(label) for label in group}, {key(group[0])})
        self.assertEqual(len({key(group[0]) for group in _CONTROL_GROUPS}), len(_CONTROL_GROUPS))
        pair = key("sample rate", "buffer size")
        self.assertEqual(pair, key("audio buffer length", "sampling frequency"))
        self.assertEqual(pair, tree_navigation._hint_key(tree_goals.request(
            "Where are my buffer size and sample rate?", "Mixer.exe")))
        self.assertNotEqual(pair, key("buffer size"))
        self.assertNotEqual(pair, key("sample rate", "playback volume"))
        self.assertNotEqual(pair, tree_navigation._hint_key(tree_goals.request(
            "Read sample rate and buffer size in preferences")))
        self.assertNotEqual(key("playback volume"), key("playback offset"))

    def test_control_hints_are_bounded_and_distinct_from_topics(self):
        cache = {}
        hint = tree_navigation.CategoryHint(verified=1, verified_tab=2)
        for i in range(40):
            goal = tree_goals.request(f"Find the playback offset {i} setting in preferences")
            tree_navigation._remember(cache, tree_navigation._hint_key(goal), hint)
        self.assertEqual(len(cache), 32)
        self.assertNotIn("playback", repr(cache))
        goal = tree_goals.request("Find the audio output setting in preferences")
        self.assertNotEqual(tree_navigation._hint_key(goal), "audio output")

    def test_tab_hint_is_a_public_rank_scoped_to_its_category(self):
        topic = tree_goals.request("Where do I choose the audio output?", "mixer.exe")
        hint = tree_navigation.CategoryHint(preferred=4, preferred_tab=3)
        self.assertEqual(self.exchange(["inspect 1", "reached 4 1"], goal=topic,
                                       limit=2, category=hint), "opened")
        self.assertEqual((hint.verified, hint.verified_tab), (4, 1))
        self.assertEqual(self.commands()[0].split()[0], b"discover-4-3")
        self.assertEqual(self.commands()[1:], [b"go"])
        for bad in ("present 0 1", "present 16 1", "present 4 0", "present 4 6", "reached 4 Playback",
                    "opened 4 1", "present 4 1 1", "present 4 1\n"):
            with self.subTest(reply=bad), self.assertRaises(ProbeError):
                self.exchange([bad], goal=topic, category=hint)
            self.assertEqual((hint.verified, hint.verified_tab), (0, 0))
        for category, tab in ((0, 1), (1, -1), (1, 6), (2, True), (1, "2")):
            with self.assertRaises(ProbeError):
                self.exchange(["present 4"], goal=topic,
                              category=tree_navigation.CategoryHint(preferred=category, preferred_tab=tab))
        with self.assertRaises(ProbeError):
            self.exchange(["select 1", "opened 4 1"], goal=topic, category=hint)
        with self.assertRaises(ProbeError):
            self.exchange(["present 4 1"], goal=topic)

    def test_kicad_only_shortcuts_and_voice_size(self):
        for image, parent in (("pcbnew.exe","pcb editor"), ("eeschema.exe","schematic editor")):
            phrases = voice.vocabulary(False, ask=True, browser=image)
            self.assertTrue(voice.grammar_frame(phrases))
            for phrase, page in (("where are the color settings","colors"),
                                 ("open color settings","colors"), ("open display options","display options")):
                self.assertEqual(tree_goals.request(phrases[phrase], image).labels, (parent, page))
                self.assertIsNone(tree_goals.request(phrase, "other.exe"))
        for image in ("desktop-tabs", "chrome.exe", "named", "code.exe"):
            phrases = voice.vocabulary(False, ask=True, browser=image)
            self.assertTrue(voice.grammar_frame(phrases))
            self.assertNotIn("where are the color settings", phrases)
            self.assertEqual("open the colors page under display" in phrases, image == "desktop-tabs")

    def test_unused_helper_retires_on_failure_without_closing_its_replacement(self):
        work = Mock(handle=41, pid=55, writable=True)
        work.check.image_name.return_value = "fixture.exe"
        work.session.config = {"safety": {"max_batch": 5}}
        idle, replacement = Mock(), Mock()
        work.tree_standby = idle
        with (patch.object(tree_navigation, "os", SimpleNamespace(name="nt")),
              patch.object(tree_navigation, "_navigate", side_effect=ProbeError("tabs_stale")) as run):
            with self.assertRaisesRegex(ProbeError, "tabs_stale"):
                tree_navigation.navigate(work, self.goal, (7, 8), self.stop, None)
            idle.close.assert_called_once()
            self.assertIsNone(work.tree_standby)
            work.tree_standby = idle
            def transfer(*args, **kwargs):
                work.tree_standby = replacement
                return "opened"
            run.side_effect = transfer
            self.assertEqual(tree_navigation.navigate(work, self.goal, (7, 8), self.stop, None), "opened")
            self.assertIs(work.tree_standby, replacement)
            replacement.close.assert_not_called()

    def test_window_grant_and_sensitive_app_filter(self):
        work = Mock(handle=41, pid=55, writable=True)
        work.check.image_name.return_value = "explorer.exe"
        with (patch.object(tree_navigation,"os",SimpleNamespace(name="nt")),
              patch.object(tree_navigation, "compiled_helper") as helper):
            for attr, value in (("pid", None), ("handle", 0), ("writable", False), ("pid", 55)):
                with patch.object(work, attr, value), self.assertRaises(ProbeError):
                    tree_navigation.navigate(work, self.goal, (7,8), self.stop, None)
            helper.assert_not_called()

    def test_audit_is_outcome_only(self):
        session = Mock()
        work = Workspace(session)
        work.check = Mock()
        work.check.image_name.return_value = "app.exe"
        with patch.object(tree_navigation, "navigate", return_value="opened"):
            result = work.navigate_tree(self.goal.command(), boundary=(1,2), stop=self.stop)
        self.assertEqual(result.outcome, "opened")
        row = dict(event="tree_navigation", status="opened")
        session.run.emit.assert_called_once_with(row)
        self.assertEqual(audit.public_row(dict(row, labels=self.goal.labels, pid=44)),
                         dict(event="tree_navigation", status="verified"))
        session.model_call.assert_not_called()

    def guard(self, observed, valid=True):
        desktop = Mock()
        desktop.owner.return_value = None
        with patch("skyfall.preference_window._class", return_value="wxWindowNR"):
            guard = PreferencesGuard((77, 2), self.stop, desktop, 1, 2)
        guard.signal = Mock()
        guard.sample = Mock(return_value=observed)
        guard.valid = Mock(return_value=valid)
        return guard

    def test_only_one_verified_modal_transfer_after_explicit_menu_request(self):
        guard = self.guard((77, 3))
        guard.opening = True
        guard.dispatched = Event()
        guard.dispatched.set()
        guard.check()
        self.assertFalse(guard.opening)
        self.assertEqual((guard.destination, guard.boundary), (3, (77, 3)))
        guard.sample.return_value = (77, 4)
        with self.assertRaises(ProbeError):
            guard.check()
        self.assertTrue(self.stop.is_set())
        guard.signal.set.assert_called_once()

    def test_unexpected_modal_or_changed_timestamp_cancels(self):
        for observed, opening, valid in (((77,3), False, True), ((77,3), True, False),
                                         ((78,3), True, True), ((78,2), True, True)):
            self.stop.clear()
            guard = self.guard(observed, valid)
            guard.opening = opening
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                guard.check()
            self.assertTrue(self.stop.is_set())
            self.assertEqual(guard.destination, 2)
        self.assertFalse(DispatchGuard((77,2), target_focus=2)._allows_focus(3))

    def test_kicad_focus_requires_the_current_helpers_dispatch_event(self):
        guard = self.guard((77, 3))
        guard.opening = True
        guard.dispatched = Event()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            guard.check()
        guard.valid.assert_not_called()
        self.assertEqual(guard.destination, 2)

    def test_kicad_requires_both_a_dispatch_and_the_same_native_dialog_receipt(self):
        for reply, sent, success in ((b"opened 3\r\n", True, True), (b"opened 3", False, False),
                                     (b"opened", True, False), (b"opened 4", True, False),
                                     (b"opened 3\nopened 3", True, False)):
            with self.subTest(reply=reply, sent=sent):
                self.stop.clear()
                guard = self.guard((77, 2))
                notice = Mock(key="a"*32)
                notice.is_set.return_value = False

                def dispatch(args, *, env, **kwargs):
                    self.assertEqual(env["OCU_KICAD_DISPATCH"], notice.key)
                    self.assertNotIn("OCU_POINTER_STREAM", env)
                    self.assertEqual(args[3:5], ["pcbnew", "preferences"])
                    notice.is_set.return_value = sent
                    if sent:
                        guard.sample.return_value = (77, 3)
                    return SimpleNamespace(returncode=0, stdout=reply)

                with (patch("skyfall.preference_window.compiled_helper"),
                      patch("skyfall.preference_window.DispatchNotice", return_value=notice),
                      patch("skyfall.preference_window.nav_process.run", side_effect=dispatch) as helper):
                    outcome = guard.enter_preferences(Mock(), "pcbnew", 4, guard.check)
                self.assertEqual(outcome, (None, 2) if success else ("uncertain", 0))
                helper.assert_called_once()
                notice.close.assert_called_once()
                self.assertIsNone(guard.dispatched)
                self.assertFalse(guard.opening)

    def test_limit_before_menu_launch(self):
        guard = self.guard((77,2))
        with patch("skyfall.preference_window.compiled_helper") as helper:
            self.assertEqual(guard.enter_preferences(Mock(), "pcbnew", 2, Mock()), ("limit", 0))
            helper.assert_not_called()

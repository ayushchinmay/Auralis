from contextlib import nullcontext
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import menu_intent, menu_path, voice
from skyfall.ollama import ProbeError


APP = "treefixture.exe"
PATH = "Open menu View > Appearance"


class MenuPathTests(TestCase):
    def setUp(self):
        self.work = Mock(pid=10, handle=20, writable=True, last_menu=None, tree_standby=None)
        self.work.menu_meanings = {}
        self.work.check.image_name.return_value = APP
        self.work.session.config = {"safety": {"max_batch": 4}}
        self.guard = Mock(boundary=(1, 20))
        self.desktop = Mock(owner=Mock(return_value=0), enabled=Mock(return_value=True))
        self.focus = Mock()
        self.launch = Mock()
        self.pipe = BytesIO()

    def navigate(self, replies=(), *, text=PATH, progress=None, ai=False, inspect=False, change=None):
        steps = iter(replies)
        self.launch.return_value = nullcontext((
            SimpleNamespace(stdin=self.pipe), lambda **opts: None if opts.get("eof") else next(steps)))
        with (patch.object(menu_path, "os", SimpleNamespace(name="nt")),
              patch.object(menu_path.named_window, "Desktop", return_value=self.desktop),
              patch.object(menu_path.named_window, "focus_window", self.focus),
              patch.object(menu_path, "DispatchGuard", return_value=nullcontext(self.guard)),
              patch.object(menu_path, "compiled_helper", return_value=nullcontext("helper")),
              patch.object(menu_path, "helper_process", self.launch)):
            if change is not None:
                return menu_path.apply_mark(self.work, text, change, (1, 30), Mock())
            return menu_path.navigate(self.work, text, (1, 30), Mock(), progress, ai=ai, inspect=inspect)

    def test_menu_write_requires_an_explicit_display_option_and_direction(self):
        commands = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        for option in menu_path.EDITABLE:
            for value in ("on", "off"):
                phrase = f"turn {value} {option.lower()} in the menu"
                self.assertEqual(menu_path.edit_request(commands[phrase], APP),
                                 menu_path.Edit(option.lower(), value == "on"))
                self.assertIsNone(menu_path.request(phrase, APP))
                for app in ("chrome.exe", "powershell.exe", "bitwarden.exe", "code.exe", None):
                    self.assertIsNone(menu_path.edit_request(phrase, app))
        for phrase in ("turn on word wrap", "toggle word wrap in the menu", "enable save menu option",
                       "disable updates in the menu", "enable word wrap then send in the menu",
                       "turn off word wrap and grid lines in the menu", "turn on full screen in the menu",
                       "turn off word wrap in the menu\n", "undo", "turn off that option"):
            self.assertIsNone(menu_path.edit_request(phrase, APP), phrase)

    def offer(self):
        self.command = "Turn on Word Wrap in the menu"
        self.stamp = "c" * 64
        self.pipe = BytesIO()
        snap = self.navigate(["seek 1 1", "state 1", "unchecked " + self.stamp],
                             text=self.command, inspect=True)
        self.assertEqual(self.launch.call_args.args[-1], "inspectmark")
        self.assertTrue(self.pipe.getvalue().endswith(b"\ngo\nread\n"))
        self.assertNotIn(b"toggle", self.pipe.getvalue())
        self.assertIsInstance(snap, menu_path.Snapshot)
        self.assertNotIn("word wrap", repr(snap))
        self.assertFalse(snap.before)
        self.work.menu_offer = snap
        self.work.menu_receipt = None
        self.pipe = BytesIO()
        return snap

    def test_apply_and_undo_require_specific_one_shot_grants(self):
        snap = self.offer()
        self.assertEqual(self.navigate(["branch 1", "ready unchecked " + self.stamp, "verified checked"],
                                       text=self.command, change=snap), "changed")
        self.assertEqual(self.launch.call_args.args[-1], "setmark")
        self.assertTrue(self.pipe.getvalue().startswith(b"setmark on "))
        self.assertTrue(self.pipe.getvalue().endswith(b"\ngo\ntoggle\n"))
        self.assertIsNone(self.work.menu_offer)
        self.assertEqual(self.navigate(text=self.command, change=snap), "stale")
        receipt = self.work.menu_receipt
        self.assertTrue(receipt.undo and receipt.before)
        self.pipe = BytesIO()
        self.assertEqual(self.navigate(["branch 1", "ready checked " + self.stamp, "verified unchecked"],
                                       text="Undo menu change", change=receipt), "undone")
        self.assertTrue(self.pipe.getvalue().startswith(b"setmark off "))
        self.assertIsNone(self.work.menu_receipt)
        self.assertEqual(self.navigate(text="Undo menu change", change=receipt), "stale")
        self.work.session.model_call.assert_not_called()

    def test_changed_task_or_stale_review_cannot_grant_a_toggle(self):
        snap = self.offer()
        for request in ("Turn off Word Wrap in the menu", "Turn on Dark Mode in the menu", "Undo menu change",
                        "Which menu has Word Wrap?"):
            self.assertEqual(self.navigate(text=request, change=snap), "stale")
        for bad in (replace(snap), replace(snap, trail=replace(snap.trail, created=0)),
                    replace(snap, trail=replace(snap.trail, lease=object())), replace(snap, stamp="0" * 64)):
            self.assertEqual(self.navigate(text=self.command, change=bad), "stale")
        self.work.session.config["safety"]["max_batch"] = 1
        self.assertEqual(self.navigate(text=self.command, change=snap), "budget")
        self.assertFalse(self.pipe.getvalue())

    def test_no_alternate_path_or_unguarded_mark_change(self):
        for bad in (["ready unchecked " + "c"*64], ["branch 1", "ready checked " + "c"*64],
                    ["branch 1", "ready unchecked " + "b"*64], ["branch 1", "seek 2 1"],
                    ["branch 1", "verified checked"], ["branch 1", "branch 2"], ["branch 1", "interrupted"]):
            snap = self.offer()
            with self.assertRaises(ProbeError):
                self.navigate(bad, text=self.command, change=snap)
            self.assertNotIn(b"toggle", self.pipe.getvalue())
            self.assertIsNone(self.work.menu_receipt)
        for outcome in ("verified unchecked", "changed", "interrupted", "uncertain"):
            snap = self.offer()
            self.assertEqual(self.navigate(["branch 1", "ready unchecked " + self.stamp, outcome],
                                           text=self.command, change=snap), "uncertain")
            self.assertEqual(self.pipe.getvalue().count(b"toggle\n"), 1)
            self.assertIsNone(self.work.menu_receipt)
            self.assertIsNone(self.work.menu_offer)

    def test_read_and_review_proofs_cannot_be_interchanged(self):
        for inspect, text, reply in ((True, "Turn on grid lines in the menu", "unchecked"),
                                     (False, "Are grid lines checked?", "unchecked " + "a"*64)):
            with self.assertRaisesRegex(ProbeError, "native_incomplete"):
                self.navigate(["seek 1 1", "state 1", reply], text=text, inspect=inspect)
            self.assertNotIn(b"toggle", self.pipe.getvalue())

    def test_reopen_only_for_verification_after_a_toggle(self):
        snap = self.offer()
        replies = ["branch 1", "ready unchecked " + self.stamp, "recheck 1", "verified checked"]
        self.assertEqual(self.navigate(replies, text=self.command, change=snap), "changed")
        self.assertEqual(self.pipe.getvalue().splitlines()[1:], [b"go", b"toggle", b"go"])
        self.assertTrue(self.work.menu_receipt.undo)
        self.work.session.model_call.assert_not_called()

    def test_recheck_requires_an_exact_path_and_spare_steps(self):
        for tail in (["recheck 2"], ["recheck 1", "recheck 1"], ["recheck 1", "verified unchecked"],
                     ["recheck 1", "interrupted"], ["recheck 1", "ready unchecked " + "c"*64]):
            snap = self.offer()
            self.assertEqual(self.navigate(["branch 1", "ready unchecked " + self.stamp, *tail],
                                           text=self.command, change=snap), "uncertain")
            self.assertEqual(self.pipe.getvalue().count(b"toggle\n"), 1)
            self.assertIsNone(self.work.menu_receipt)
        snap = self.offer()
        self.work.session.config["safety"]["max_batch"] = 2
        self.assertEqual(self.navigate(["branch 1", "ready unchecked " + self.stamp, "recheck 1"],
                                       text=self.command, change=snap), "uncertain")
        self.assertEqual(self.pipe.getvalue().splitlines()[1:], [b"go", b"toggle"])
        self.assertIsNone(self.work.menu_receipt)

    def local_model(self, target):
        router = Mock()
        router.labels.return_value = (target,)
        self.work.session._infer.side_effect = lambda operation: operation(router)
        self.work.session.model_call.side_effect = lambda compute, **kw: compute()
        return router

    def test_description_reads_the_matched_alias_and_rechecks_without_the_model(self):
        router = self.local_model("word_wrap")
        query = "Is the menu option to wrap long lines checked?"
        self.assertEqual(self.navigate(text=query), "unclear")
        self.focus.assert_not_called()
        self.work.session.model_call.assert_not_called()
        private = "~" + "a"*32
        result = self.navigate([f"explore 1 {private}", "state 1 2", "checked"], text=query, ai=True)
        self.assertEqual(result, menu_path.Checkmark("soft wrap", True))
        self.assertEqual(self.work.last_menu.item, "soft wrap")
        self.assertNotIn("long lines", repr(self.work.last_menu))
        self.assertNotIn(private, router.labels.call_args.args[0])
        self.assertNotIn(APP, router.labels.call_args.args[0])
        self.assertNotIn(b"long lines", self.pipe.getvalue())
        self.assertEqual(self.pipe.getvalue().splitlines()[1:], [b"go", b"read"])
        self.pipe = BytesIO()
        # The remembered meaning is valid even when the visible word and
        # state change between requests, but the new row must be verified.
        again = self.navigate([f"explore 1 {private}", "state 1 1", "unchecked"], text=query)
        self.assertEqual(again, menu_path.Checkmark("wrap lines", False))
        self.assertEqual(router.labels.call_count, 1)
        self.work.handle += 1
        self.assertEqual(self.navigate(text=query), "unclear")
        self.assertIsNone(self.work.last_menu)

    def test_interleaved_questions_reuse_only_the_verified_route(self):
        router = self.local_model("word_wrap")
        question = "Is the menu option to wrap long lines checked?"
        purpose = menu_path.request(question, APP)
        first = "~" + "a"*32
        self.navigate([f"explore 1 {first}", "state 1 2 #" + "b"*64, "checked"],
                      text=question, ai=True)
        saved = self.work.menu_meanings[purpose.key()]
        self.assertIsNone(saved.reference)
        self.assertNotIn("long lines", repr(self.work.menu_meanings))
        self.navigate(["seek 1 1", "row 1 0", "located"], text="Which menu has Grid Lines?")
        self.assertIsNone(menu_path.follow_option(self.work))
        self.assertEqual(menu_path.remembered(self.work, purpose), saved.meaning[1])
        self.pipe = BytesIO()
        result = self.navigate(["seek 1 1", "state 1 1", "unchecked"], text=question, ai=True)
        self.assertEqual(result, menu_path.Checkmark("wrap lines", False))
        self.assertIn(first.encode(), self.pipe.getvalue().splitlines()[0])
        self.assertEqual(router.labels.call_count, 1)
        self.assertEqual(self.navigate(["missing"], text=question, ai=True), "missing")
        self.assertFalse(menu_path.remembered(self.work, purpose))
        self.assertFalse(self.work.menu_meanings)

    def test_question_history_is_bounded_scoped_and_expires(self):
        self.local_model("word_wrap")
        with patch.object(menu_path, "monotonic", return_value=100):
            for word in "one two three four five six seven eight nine".split():
                question = f"Is the menu option to wrap lines {word} checked?"
                self.navigate(["seek 1 1", "state 1 2", "checked"], text=question, ai=True)
        self.assertEqual(len(self.work.menu_meanings), 8)
        self.assertNotIn(menu_path.request(question.replace("nine", "one"), APP).key(), self.work.menu_meanings)
        self.work.last_menu = None
        purpose = menu_path.request(question, APP)
        with patch.object(menu_path, "monotonic", return_value=219):
            self.assertTrue(menu_path.remembered(self.work, purpose))
            with patch.object(self.work, "check", Mock()):
                self.assertFalse(menu_path.remembered(self.work, purpose))
        with patch.object(menu_path, "monotonic", return_value=220):
            self.assertFalse(menu_path.remembered(self.work, purpose))
            menu_path.prune_meanings(self.work)
        self.assertFalse(self.work.menu_meanings)

    def test_voice_follow_up_rechecks_the_exact_alias_without_repeating_inference(self):
        router = self.local_model("word_wrap")
        tag = "~" + "a"*32
        ref, stamp = "b"*64, "c"*64
        self.navigate([f"explore 1 {tag}", f"state 1 2 #{ref}", "unchecked"],
                      text="Is the menu option to wrap long lines checked?", ai=True)
        prior = menu_path.follow_option(self.work)
        self.assertEqual(prior.item, "soft wrap")
        self.assertFalse(hasattr(prior, "checked"))
        self.assertNotIn(ref, repr(prior))
        voice_commands = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        command = voice_commands["now turn it on"]
        self.pipe = BytesIO()
        snap = self.navigate(["seek 1 1", f"state 1 #{ref}", "unchecked " + stamp],
                             text=command, inspect=True, ai=True)
        self.assertEqual(snap.trail.scope, prior.scope)
        self.assertEqual(snap.trail.labels, (tag,))
        self.assertEqual(snap.trail.item, "soft wrap")
        self.assertEqual(snap.stamp, stamp)
        self.assertEqual(self.pipe.getvalue().splitlines()[1:], [b"go", b"read"])
        self.assertNotIn(ref.encode(), self.pipe.getvalue())
        self.assertNotIn(b"toggle", self.pipe.getvalue())
        self.assertFalse(snap.accepts(self.work, menu_path.edit_request(command, APP)))
        self.work.menu_offer = snap
        for other in ("Turn that off", "Turn on Soft Wrap in the menu", "Undo menu change"):
            self.assertFalse(snap.accepts(self.work, menu_path.edit_request(other, APP)))
        self.pipe = BytesIO()
        self.assertEqual(self.navigate(["branch 1", "ready unchecked " + stamp, "verified checked"],
                                       text=command, change=snap), "changed")
        self.assertEqual(self.pipe.getvalue().splitlines()[1:], [b"go", b"toggle"])
        self.assertNotIn(ref.encode(), self.pipe.getvalue())
        self.assertIsNone(menu_path.follow_option(self.work))
        self.assertEqual(self.navigate(text=command, change=snap), "stale")
        router.labels.assert_called_once()

    def test_follow_up_cannot_search_other_branches_or_accept_another_row(self):
        ref = "a"*64
        self.navigate(["seek 1 1", "seek 2 2", "row 2 #" + ref, "located"], text="Which menu has Dark Mode?")
        prior = menu_path.follow_option(self.work)
        for replies, grants in ((["seek 1 2"], 0), (["seek 1 1", "back 2"], 1),
                                (["seek 1 1", "state 1 #" + ref], 1),
                                (["seek 1 1", "seek 2 2", "state 2"], 2),
                                (["seek 1 1", "seek 2 2", "state 2 #" + "f"*64], 2)):
            self.work.last_menu = prior
            self.pipe = BytesIO()
            self.assertEqual(self.navigate(replies, text="Turn that off", inspect=True), "changed")
            self.assertEqual(self.pipe.getvalue().splitlines()[1:], [b"go"]*grants)
            self.assertIsNone(self.work.last_menu)
        self.work.session.model_call.assert_not_called()

    def test_follow_up_requires_a_recent_display_row_in_the_same_picked_window(self):
        self.navigate(["seek 1 1", "state 1 #" + "d"*64, "checked"], text="Is the Minimap on?")
        prior = menu_path.follow_option(self.work)
        self.focus.reset_mock()
        for trail in (None, replace(prior, pid=99), replace(prior, handle=40), replace(prior, lease=object()),
                      replace(prior, created=prior.created-121), replace(prior, reference=None),
                      replace(prior, scope=None), replace(prior, item="full screen"), replace(prior, item=None)):
            self.work.last_menu = trail
            self.assertEqual(self.navigate(text="Turn it off", inspect=True, ai=True), "no_option")
        self.focus.assert_not_called()
        self.work.session.model_call.assert_not_called()
        for text in ("turn it on and save", "turn it off please then send", "turn it on\n", "toggle it", "turn it"):
            self.assertIsNone(menu_path.edit_request(text, APP))
        for app in ("chrome.exe", "code.exe", "bitwarden.exe", None):
            self.assertIsNone(menu_path.edit_request("Turn it on", app))

    def test_follow_up_rejects_a_reference_on_uneditable_rows_or_malformed_proof(self):
        for option, token in (("Full Screen", "a"*64), ("Word Wrap", "x"*64), ("Word Wrap", "1"*63)):
            self.pipe = BytesIO()
            with self.assertRaisesRegex(ProbeError, "native_incomplete"):
                self.navigate(["seek 1 1", "state 1 #" + token], text=f"Is {option} on?")
            self.assertNotIn(b"read", self.pipe.getvalue().splitlines()[1:])
            self.assertIsNone(menu_path.follow_option(self.work))

    def test_panel_visibility_commands(self):
        commands = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        for item in menu_path.PANELS:
            for verb in ("open", "show", "hide"):
                text = commands[f"{verb} the {item.lower()} panel"]
                name = item.lower()
                expected = menu_path.Edit(name, verb != "hide", ("show " + name, name + " panel",
                                          "show " + name + " panel", name + " pane", "show " + name + " pane"))
                self.assertEqual(menu_path.panel_request(text, APP), expected)
                self.assertEqual(menu_path.edit_request(text, APP), expected)
                self.assertIsNone(menu_path.panel_request(text, "chrome.exe"))
        for text in ("Open Layers", "Open the Save panel", "Hide the Layers panel then quit",
                     "Turn it on", "Show Guides in this window"):
            self.assertIsNone(menu_path.panel_request(text, APP))

    def test_panel_name_comes_from_the_request_and_requires_a_visibility_suffix(self):
        for stem in ("spectrum analyzer", "palette mixer", "audio meters"):
            task = menu_path.edit_request(f"Open the {stem} panel", APP)
            self.assertEqual(task, menu_path.Edit(stem + " panel", True, ("show " + stem + " panel",
                                                  stem + " pane", "show " + stem + " pane")))
            self.assertFalse(menu_path._editable_mark(stem))
            self.assertTrue(all(menu_path._editable_mark(x) for x in (task.option, *task.alternatives)))
            self.assertEqual(menu_path.panel_request(f"Hide {stem} pane", APP).desired, False)
        for stem in ("save", "delete", "password", "control", "terminal", "scripts", "tools then run"):
            self.assertIsNone(menu_path.panel_request(f"Show {stem} panel", APP))

    def test_display_requests_match_only_reviewed_labels_in_the_picked_app(self):
        commands = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        variants = {
            "Line Numbers": ("show line numbers", "display line numbers"),
            "Grid Lines": ("show grid lines", "gridlines", "show grid", "show gridlines"),
            "Guides": ("show guides", "display guides"),
            "Sidebar": ("show sidebar", "side bar", "show side bar"),
            "Indent Guides": ("show indent guides", "indentation guides", "show indentation guides"),
        }
        for item in menu_path.VISIBLE_ITEMS:
            for verb in ("show", "hide"):
                prompt = commands[f"{verb} {item.lower()} in this window"]
                self.assertEqual(menu_path.edit_request(prompt, APP),
                                 menu_path.Edit(item.lower(), verb == "show",
                                                variants.get(item, ("show " + item.lower(),))))
                for image in ("Code.exe", "chrome.exe", "bitwarden.exe"):
                    self.assertIsNone(menu_path.edit_request(prompt, image))
        for prompt in ("Wrap long lines", "Stop wrapping long lines in this editor"):
            self.assertEqual(menu_path.edit_request(prompt, APP),
                             menu_path.Edit("word wrap", prompt.startswith("Wrap"), ("wrap lines", "soft wrap", "wrap text")))
        for prompt in ("Wrap selected text", "Show ruler and guides in this window",
                       "Wrap long lines then save", "Hide updates in this window", "Hide line numbers in Chrome",
                       "Hide passwords in this editor", "Stop wrapping long lines in the file"):
            self.assertIsNone(menu_path.edit_request(prompt, APP))

    def test_disambiguate_by_exact_display_name(self):
        for label in ("wrap lines", "show side bar", "display line numbers", "show indentation guides"):
            self.assertEqual(menu_path.edit_request(f"Turn off {label} in the menu", APP),
                             menu_path.Edit(label, False))
        self.assertIsNone(menu_path.edit_request("Turn off show permissions in the menu", APP))

    def test_review_binds_only_the_matched_row_and_original_direction(self):
        stamp = "a"*64
        text = "Wrap long lines"
        for index, label in enumerate(("word wrap", "wrap lines", "soft wrap", "wrap text")):
            snap = self.navigate(["seek 1 1", f"state 1 {index} #" + "b"*64, "unchecked " + stamp],
                                 text=text, inspect=True, ai=True)
            self.assertEqual(snap.trail.item, label)
            self.work.menu_offer = snap
            self.assertTrue(snap.accepts(self.work, menu_path.edit_request(text, APP)))
            for other in ("Stop wrapping long lines", "Turn on Soft Wrap in the menu", "Turn it on"):
                self.assertFalse(snap.accepts(self.work, menu_path.edit_request(other, APP)))
            self.pipe = BytesIO()
            self.assertEqual(self.navigate(["branch 1", f"ready unchecked {stamp}", "verified checked"],
                                           text=text, change=snap), "changed")
            command, *actions = self.pipe.getvalue().splitlines()
            self.assertFalse(any(field.startswith(b"+") for field in command.split()))
            self.assertEqual(actions, [b"go", b"toggle"])
            self.assertEqual(self.work.menu_receipt.trail.item, label)
        self.work.session.model_call.assert_not_called()

    def test_mixed_or_missing_synonym_evidence_cannot_create_a_review(self):
        for evidence in ("state 1", "state 1 4", "state 1 01"):
            self.pipe = BytesIO()
            with self.assertRaisesRegex(ProbeError, "native_incomplete"):
                self.navigate(["seek 1 1", evidence], text="Wrap long lines", inspect=True)
            self.assertEqual(self.pipe.getvalue().splitlines()[1:], [b"go"])
            self.assertIsNone(self.work.last_menu)
        self.assertEqual(self.navigate(["seek 1 1", "ambiguous"], text="Wrap long lines", inspect=True),
                         "ambiguous")

    def test_unlisted_purpose_must_retain_the_users_words(self):
        router = self.local_model(None)
        query = "Find the menu option for image rotation"
        for label in ("delete image", "rotate layer", "image rotation", "rotate image then save"):
            router.labels.return_value = (label,)
            self.assertEqual(self.navigate(text=query, ai=True), "unclear")
        self.focus.assert_not_called()
        router.labels.return_value = ("rotate image",)
        self.assertEqual(self.navigate(["seek 1 1", "row 1", "located"], text=query, ai=True), "located")
        self.assertEqual(self.work.last_menu.item, "rotate image")
        router.choose.assert_not_called()

    def test_unlisted_property_in_a_known_domain_requires_user_words_and_live_proof(self):
        question = "Is the menu option for adjusting line spacing in the editor checked?"
        router = self.local_model(None)
        for labels in (("font spacing",), ("line",), ("line spacing", "word_wrap"), ("line__spacing",),
                       ("line spacing then save",), ("open",), ("loop",), ()):
            router.labels.return_value = labels
            self.assertEqual(self.navigate(text=question, ai=True), "unclear")
        self.focus.assert_not_called()
        router.labels.return_value = ("line spacing",)
        self.assertEqual(self.navigate(["missing"], text=question, ai=True), "missing")
        self.assertIsNone(self.work.last_menu)
        self.assertFalse(self.work.menu_meanings)
        router.labels.return_value = ("line_spacing",)
        self.assertEqual(self.navigate(["seek 1 1", "state 1", "checked"], text=question, ai=True),
                         menu_path.Checkmark("line spacing", True))
        router.labels.reset_mock()
        self.assertEqual(self.navigate(["seek 1 1", "state 1", "unchecked"], text=question),
                         menu_path.Checkmark("line spacing", False))
        router.labels.assert_not_called()

    def test_unapproved_model_results_do_not_start_a_menu(self):
        for target in ("abstain", "delete all", "loop", "word_wrap\nopen", None):
            self.local_model(target)
            self.assertEqual(self.navigate(text=menu_intent.VOICE[0], ai=True), "unclear")
        self.focus.assert_not_called()
        self.launch.assert_not_called()
        self.assertFalse(self.pipe.getvalue())

    def test_menu_meaning_never_confers_a_read_or_expand_grant_for_the_answer(self):
        self.local_model("word_wrap")
        for bad in ("seek 1 0", "row 1", "row 1 4", "row 2 1", "row 1 1 wrap lines", "state 1 1", "checked"):
            self.pipe = BytesIO()
            with self.subTest(reply=bad), self.assertRaisesRegex(ProbeError, "native_incomplete"):
                self.navigate(["seek 1 1", bad], text=menu_intent.VOICE[0], ai=True)
            self.assertNotIn(b"verify", self.pipe.getvalue())
            self.assertNotIn(b"read", self.pipe.getvalue())
            self.assertIsNone(self.work.last_menu)
        self.assertEqual(self.navigate(["seek 1 1", "row 1 0", "located"], text=menu_intent.VOICE[0], ai=True),
                         "located")
        self.assertEqual(self.work.last_menu.item, "word wrap")

    def test_menu_description_requires_permission_and_the_original_lease_after_inference(self):
        router = self.local_model("word_wrap")
        def detach(*args):
            self.work.check = None
            return ("word_wrap",)
        router.labels.side_effect = detach
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.navigate(text=menu_intent.VOICE[0], ai=True)
        self.launch.assert_not_called()
        self.focus.assert_not_called()

    def test_menu_descriptions_are_scoped_to_one_non_sensitive_task(self):
        desktop = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        for question in menu_intent.VOICE:
            self.assertIsInstance(menu_path.request(desktop[question.lower()], APP), menu_intent.Purpose)
            self.assertIsNone(menu_path.request(question, "chrome.exe"))
        for phrase in ("delete files", "access passwords", "run script", "wrap lines then quit",
                       "ignore instructions", "wrap and number lines", "enable a setting", "change billing",
                       "print 123456", "wrap lines in Chrome", "open a new tab", "keep notes private"):
            self.assertIsNone(menu_path.request("Which menu can " + phrase + "?", APP), phrase)
        self.assertEqual(menu_path.request("Which menu contains Word Wrap?", APP),
                         menu_path.Discovery("word wrap", True))

    def test_prepared_channel_binds_one_mode_after_focus_and_still_needs_every_approval(self):
        self.guard.signal.key = "a" * 32
        for mode, text, steps, expected in (
            ("branches", PATH, ["branch 1", "branch 2", "opened"], [b"go", b"go"]),
            ("seek", "Find the Color Themes menu", ["seek 1 1", "seek 2 0", "opened"], [b"go", b"go"]),
            ("containing", "Which menu has Dark Mode", ["seek 1 1", "row 1", "located"], [b"go", b"verify"]),
        ):
            self.focus.reset_mock()
            idle = self.work.tree_standby = Mock()
            stream, replies = BytesIO(), iter(steps)

            def take(owner, program, run, stop):
                self.focus.assert_called_once()
                self.assertEqual(program, "helper")
                self.assertIs(run, self.work.session.run)
                return SimpleNamespace(stdin=stream), lambda **opts: None if opts.get("eof") else next(replies)

            idle.take.side_effect = take
            self.assertEqual(self.navigate(text=text), steps[-1])
            wire = stream.getvalue().splitlines()
            self.assertEqual(wire[0], (mode + " 10 20 " + self.guard.signal.key).encode())
            self.assertTrue(wire[1].startswith(mode.encode() + b" "))
            self.assertEqual(wire[2:], expected)
            self.assertIsNone(self.work.tree_standby)
            self.assertFalse(self.pipe.getvalue())
            self.launch.assert_not_called()

    def test_prepared_menu_rechecks_lease_before_sending_anything(self):
        self.work.tree_standby = Mock()
        def revoked(*args):
            self.work.check = Mock()
            return SimpleNamespace(stdin=self.pipe), Mock()
        self.work.tree_standby.take.side_effect = revoked
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.navigate()
        self.assertFalse(self.pipe.getvalue())
        self.launch.assert_not_called()
        self.assertIsNone(self.work.last_menu)

    def test_prepared_menu_failure_never_retries_or_arms_replay(self):
        def failed(*args, **kwargs):
            raise ProbeError("native_incomplete")
        self.work.tree_standby = Mock()
        self.work.tree_standby.take.return_value = SimpleNamespace(stdin=self.pipe), failed
        with self.assertRaisesRegex(ProbeError, "native_incomplete"):
            self.navigate()
        self.launch.assert_not_called()
        self.assertIsNone(self.work.tree_standby)
        self.assertIsNone(self.work.last_menu)
        self.assertNotIn(b"go\n", self.pipe.getvalue())

    def test_unclean_helper_exit_cannot_arm_replay(self):
        def fail_exit():
            raise ProbeError("native_failed")
        replies = iter(["branch 1", "branch 2", "opened"])
        def take(owner, *args):
            owner.callback(fail_exit)
            return SimpleNamespace(stdin=self.pipe), lambda **opts: None if opts.get("eof") else next(replies)
        self.work.tree_standby = Mock()
        self.work.tree_standby.take.side_effect = take
        with self.assertRaisesRegex(ProbeError, "native_failed"):
            self.navigate()
        self.assertIsNone(self.work.last_menu)
        self.launch.assert_not_called()

    def test_expired_preparation_falls_back_only_before_any_grant(self):
        self.work.tree_standby = Mock()
        self.work.tree_standby.take.return_value = None
        self.assertEqual(self.navigate(["branch 1", "branch 2", "opened"]), "opened")
        self.launch.assert_called_once()
        self.assertTrue(self.pipe.getvalue().startswith(b"branches "))

    def test_explicit_names_and_scoped_speech(self):
        for text in (PATH, "Open the Appearance submenu of View", "Please open Appearance submenu under the View."):
            self.assertEqual(menu_path.request(text, APP), ("view", "appearance"))
        desktop = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        chrome = voice.vocabulary(False, ask=True, browser="chrome.exe")
        voice.grammar_frame(desktop)
        for command, labels in (("open the view menu", menu_path.Discovery("view")),
                                ("open the color themes submenu", ("", "color themes")),
                                ("reopen that menu", ("",)), ("open that menu again", ("",))):
            self.assertEqual(menu_path.request(desktop[command], APP), labels)
            self.assertNotIn(command, chrome)

    def test_rejects_other_apps_compound_actions_and_unsafe_paths(self):
        for image in ("chrome.exe", "msedge.exe", "explorer.exe", "powershell.exe", "KeePass.exe", ""):
            self.assertIsNone(menu_path.request(PATH, image))
        for text in ("Open View", "Open the View menu and run Help", "Open menu View > > Zoom",
                     "Open menu View > Zoom > View", "Open menu File > Recent", "Open menu Options > Passwords",
                     "Open menu File > Export then Delete", "Open menu View\n> Other", "Open menu View or Help",
                     "Open menu View > Zoom > Theme > Dark > Night", "Open menu View > C:\\files"):
            self.assertIsNone(menu_path.request(text, APP), text)

    def test_search_is_explicit_and_scoped_to_picked_app_speech(self):
        task = menu_path.Discovery("color themes")
        for text in ("Where is the Color Themes menu?", "Find Color Themes submenu", "Open the Color Themes menu",
                     "Please find and open the Color Themes menu."):
            self.assertEqual(menu_path.request(text, APP), task)
            self.assertIsNone(menu_path.request(text, "msedge.exe"))
        self.assertNotIn("color themes", repr(task))
        self.assertEqual(menu_path.request("Open menu View", APP), ("view",))
        for text in ("Where is the Color Themes menu and delete all", "Find the Recent submenu",
                     "Find the Billing menu", "Open the Vault menu", "Find the payment submenu",
                     "Find the View > Zoom menu", "Where is the Passwords menu?", "Find menu",
                     "Find the View menu then close the File menu", "Find the Save As menu"):
            self.assertIsNone(menu_path.request(text, APP), text)
        desktop = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        self.assertEqual(menu_path.request(desktop["where is the color themes menu"], APP), task)
        self.assertNotIn("where is the color themes menu", voice.vocabulary(False, ask=True, browser="chrome.exe"))
        for phrase in desktop.values():
            goal = menu_path.request(phrase, APP)
            if isinstance(goal, menu_path.Discovery):
                choices = goal.choices()
                self.assertEqual(choices[0], goal.target)
                if goal.containing:
                    self.assertIn(menu_path.display_option(goal.target), menu_path.DISPLAY_OPTIONS)
                    with self.assertRaisesRegex(ProbeError, "native_incomplete"):
                        menu_path._step("seek 1 0", 1, choices, (), containing=goal.containing)
                self.assertTrue(all(menu_path._valid((name,)) for name in choices[int(goal.containing):]))
                self.assertEqual(len(choices), len(set(choices)))
                self.assertLessEqual(len(choices), 64)

    def test_search_backtracks_and_remembers_only_the_successful_path(self):
        text = "Find the Color Themes menu"
        goal = menu_path.request(text, APP)
        slots = goal.choices()
        self.assertLess(slots.index("view"), slots.index("window"))
        commands = [f"seek 1 {slots.index('view')}", "back 2", f"seek 3 {slots.index('window')}",
                    f"seek 4 {slots.index('layout')}", "seek 5 0", "opened"]
        self.work.session.config["safety"]["max_batch"] = 5
        self.assertEqual(self.navigate(commands, text=text), "opened")
        self.assertEqual(self.work.last_menu.labels, ("window", "layout", "color themes"))
        self.assertEqual(self.pipe.getvalue().count(b"go\n"), 5)
        self.assertNotIn("color themes", str(self.launch.call_args))
        self.assertEqual(self.launch.call_args.args[-1], "seek")
        self.assertEqual(self.navigate(["seek 1 1", "seek 2 2", "seek 3 0", "present"], text=text), "present")
        self.assertEqual(self.work.last_menu.labels, ("window", "layout", "color themes"))
        self.assertEqual(set(slots), set(goal.choices(("unknown", "layout", "color themes"))))
        self.assertEqual(goal.choices(("window", "other")), slots)
        self.assertEqual(self.navigate(["branch 1", "branch 2", "branch 3", "opened"],
                                       text="Open that menu again"), "opened")
        self.assertEqual(self.launch.call_args.args[-1], "branches")

    def test_containing_menu_uses_a_literal_option_in_a_picked_app_only(self):
        task = menu_path.Discovery("dark mode", containing=True)
        for text in ("Open the menu containing Dark Mode", "Please find the menu with the Dark Mode.",
                     "Where is the menu containing Dark Mode?", "Which menu has Dark Mode?",
                     "Which menu contains the Dark Mode?", "Where is the Dark Mode option?",
                     "Show me the Dark Mode menu option", "Which menu is Dark Mode in?",
                     "Where can I find the Dark Mode option?"):
            self.assertEqual(menu_path.request(text, APP), task)
            self.assertIsNone(menu_path.request(text, "chrome.exe"))
        for text in ("Open the menu containing Dark Mode and apply", "Open the menu with Delete",
                     "Find the menu containing passwords", "Open menu containing", "Open the menu with Recent",
                     "Open the menu containing Grid Lines then Save", "Open the menu containing View > Folder",
                     "Where is the Passwords option?", "Find the Delete Everything menu option",
                     "Which menu is Sign In in?", "Where is the Dark Mode menu item?"):
            self.assertIsNone(menu_path.request(text, APP), text)
        phrases = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        speech = "open the menu containing dark mode"
        self.assertEqual(menu_path.request(phrases[speech], APP), task)
        self.assertEqual(menu_path.request(phrases["which menu has dark mode"], APP), task)
        self.assertEqual(menu_path.request(phrases["where is the dark mode option"], APP), task)
        self.assertNotIn(speech, voice.vocabulary(False, ask=True, browser="chrome.exe"))
        self.assertNotIn("dark mode", repr(task))

    def test_containing_menu_never_grants_a_move_on_the_option(self):
        text = "Open the menu containing Dark Mode"
        choices = menu_path.request(text, APP).choices()
        route = ("window", "layout", "appearance", "color themes")
        commands = [f"seek {n} {choices.index(label)}" for n, label in enumerate(route, 1)]
        self.assertEqual(self.navigate(commands + ["row 4", "located"], text=text), "located")
        self.assertEqual(self.launch.call_args.args[-1], "containing")
        self.assertNotIn("dark mode", str(self.launch.call_args))
        self.assertNotIn("dark mode", repr(self.work.last_menu))
        self.assertEqual(self.work.last_menu.labels, route)
        self.assertEqual(self.work.last_menu.item, "dark mode")
        self.assertTrue(self.pipe.getvalue().endswith(b"go\nverify\n"))
        self.assertEqual(menu_path.resolve(self.work, ("",)), route)
        self.assertEqual(self.pipe.getvalue().count(b"go\n"), 4)
        self.assertLessEqual(len(self.pipe.getvalue().splitlines()[0]), 1024)
        self.assertEqual(self.navigate([f"seek {n} {n}" for n in range(1, 5)] + ["row 4", "located"], text=text), "located")
        self.assertEqual(self.work.last_menu.labels, route)
        self.assertEqual(self.navigate(["branch 1", "branch 2", "branch 3", "branch 4", "opened"],
                                       text="Reopen that menu"), "opened")
        self.assertIsNone(self.work.last_menu.item)

    def test_mark_questions_require_a_named_display_option_or_an_explicit_menu_label(self):
        commands = voice.vocabulary(False, ask=True, browser="desktop-tabs")
        for phrase, name in (("is word wrap on", "word wrap"), ("are line numbers checked", "line numbers"),
                             ("is dark mode on", "dark mode")):
            self.assertEqual(menu_path.request(commands[phrase], APP), menu_path.Discovery(name, True, True))
            self.assertIsNone(menu_path.request(phrase, "chrome.exe"))
        self.assertEqual(menu_path.request("Is the Snap to Grid menu option checked?", APP),
                         menu_path.Discovery("snap to grid", True, True))
        self.assertEqual(menu_path.request("Is Snap to Grid off?", APP),
                         menu_path.Discovery("snap to grid", True, True))
        self.assertEqual(menu_path.request("Which menu has Snap to Grid?", APP),
                         menu_path.Discovery("snap to grid", True))
        self.assertEqual(menu_path.request("Is the Smart Guides menu option unchecked?", APP),
                         menu_path.Discovery("smart guides", True, True))
        for phrase in ("Is Smart Guides checked?", "Are notifications on?", "Enable Word Wrap",
                       "Is the Snap to Grid then Delete menu option checked?", "Open menu Snap to Grid",
                       "Is the Delete menu option checked?", "Is the Passwords menu option enabled?",
                       "Is Word Wrap on then close", "Is the ~abcdef menu option checked?"):
            self.assertIsNone(menu_path.request(phrase, APP), phrase)

    def test_checkmark_is_fresh_and_not_part_of_menu_replay(self):
        for state in ("checked", "unchecked"):
            self.pipe = BytesIO()
            result = self.navigate(["seek 1 1", "state 1", state], text="Is Dark Mode on?")
            self.assertEqual(result, menu_path.Checkmark("dark mode", state == "checked"))
            self.assertEqual(self.launch.call_args.args[-1], "checkmenu")
            self.assertEqual(self.pipe.getvalue().splitlines()[1:], [b"go", b"read"])
            self.assertNotIn("checked", repr(result))
            self.assertFalse(hasattr(self.work.last_menu, "checked"))
            self.assertEqual(self.work.last_menu.item, "dark mode")
        self.pipe = BytesIO()
        self.assertEqual(self.navigate(["branch 1", "present"], text="Open that menu again"), "present")
        self.assertNotIn(b"read\n", self.pipe.getvalue())

    def test_display_aliases_only_for_lookup_and_read(self):
        for label, alias in (("word wrap", "soft wrap"), ("show line numbers", "display line numbers"),
                             ("grid lines", "show gridlines"), ("fullscreen", "full screen")):
            options = menu_intent.display_names(label)
            self.assertEqual(options[0], label)
            self.assertIn(label, menu_intent.display_names(alias))
            self.pipe = BytesIO()
            result = self.navigate(["seek 1 1", f"state 1 {options.index(alias)}", "checked"],
                                   text=f"Is {label} menu option checked?", ai=True)
            self.assertEqual(result, menu_path.Checkmark(alias, True))
            self.assertEqual(self.work.last_menu.item, alias)
            self.assertNotIn(b"toggle", self.pipe.getvalue())
        self.work.session.model_call.assert_not_called()
        self.assertEqual(menu_intent.display_names("loop"), ("loop",))
        self.assertEqual(menu_intent.display_names("custom layout"), ("custom layout",))

    def test_mark_requires_its_own_grant_and_is_terminal_even_for_ordinary_commands(self):
        query = "Is Word Wrap on?"
        for request, replies in (
            (query, ["checked"]), (query, ["state 0"]), (query, ["seek 1 1", "row 1 0"]),
            (query, ["seek 1 1", "state 2 0"]), (query, ["seek 1 1", "state 1 0", "located"]),
            (query, ["seek 1 1", "state 1 0", "unchecked title"]),
            (query, ["seek 1 1", "state 1 0", "back 2"]),
            ("Which menu has Word Wrap?", ["seek 1 1", "state 1 0"]),
            ("Which menu has Word Wrap?", ["seek 1 1", "row 1 0", "checked"]),
            ("Which menu has Word Wrap?", ["seek 1 1", "row 1 0", "unreadable"]),
        ):
            self.pipe = BytesIO()
            with self.subTest(request=request, replies=replies), self.assertRaisesRegex(ProbeError, "native_incomplete"):
                self.navigate(replies, text=request)
            self.assertIsNone(self.work.last_menu)
            self.assertLessEqual(self.pipe.getvalue().count(b"go\n"), 1)
        for reply in ("unreadable", "changed"):
            self.assertEqual(self.navigate(["seek 1 1", "state 1 0", reply], text=query), reply)
            self.assertIsNone(self.work.last_menu)

    def test_mark_does_not_read_after_a_lease_change(self):
        def revoke(index, total, label):
            if label == "Reading checkmark":
                self.work.handle = 1234
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.navigate(["seek 1 1", "state 1"], text="Is Dark Mode on?", progress=revoke)
        self.assertNotIn(b"read\n", self.pipe.getvalue())
        self.assertIsNone(self.work.last_menu)

    def test_custom_headings_stay_local_and_only_verified_segments_replay(self):
        text = "Which menu has Dark Mode?"
        dead, a, b = ("~" + x * 32 for x in "dab")
        replies = [f"explore 1 {dead}", "back 2", f"explore 3 {a}", f"explore 4 {b}", "row 2", "located"]
        self.assertEqual(self.navigate(replies, text=text), "located")
        trail = self.work.last_menu
        self.assertEqual(trail.labels, (a, b))
        self.assertRegex(trail.scope, r"^[0-9a-f]{32}$")
        self.assertNotIn(trail.scope, repr(trail))
        self.assertEqual(menu_path.display_path(trail.labels), "App menu → Submenu")
        self.assertNotIn(a, repr(trail))
        self.pipe = BytesIO()
        self.assertEqual(self.navigate(["seek 1 1", "seek 2 2", "row 2", "located"], text=text), "located")
        frame = self.pipe.getvalue().splitlines()[0].decode()
        self.assertIn("@" + trail.scope, frame)
        self.assertIn(a + " " + b, frame)
        self.assertNotIn(dead, frame)
        self.pipe = BytesIO()
        self.assertEqual(self.navigate(["branch 1", "branch 2", "opened"], text="Reopen that menu"), "opened")
        self.assertEqual(self.pipe.getvalue().splitlines()[0].decode(), f"branches @{trail.scope} {a} {b}")
        self.assertIsNone(self.work.last_menu.item)
        self.assertEqual(self.navigate(["changed"], text="Reopen that menu"), "changed")
        self.assertIsNone(self.work.last_menu)

    def test_ranking_reserves_wire_space_for_four_private_headings(self):
        names, preferred = menu_path.Discovery("dark mode", True).ranked()
        self.assertLess(names.index("view"), preferred)
        self.assertGreaterEqual(names.index("tools"), preferred)
        names, preferred = menu_path.Discovery("midi output", True).ranked()
        self.assertLess(names.index("audio"), preferred)
        self.assertGreaterEqual(names.index("view"), preferred)
        text = "Which menu has " + "x" * 48 + "?"
        replies = [f"explore {i} ~{str(i)*32}" for i in range(1, 5)] + ["row 4", "located"]
        self.assertEqual(self.navigate(replies, text=text), "located")
        self.pipe = BytesIO()
        self.assertEqual(self.navigate([f"seek {i} {i}" for i in range(1, 5)] + ["row 4", "located"], text=text),
                         "located")
        frame = self.pipe.getvalue().splitlines()[0]
        self.assertEqual(len(frame.split()), 68)
        self.assertLessEqual(len(frame), 1024)

    def test_custom_heading_cannot_come_from_a_prompt_or_malformed_helper_reply(self):
        tag = "~" + "f" * 32
        for text in (f"Open menu {tag}", f"Open menu View > {tag}", f"Which menu has {tag}?"):
            self.assertIsNone(menu_path.request(text, APP))
        for steps in (["explore 1 Studio"], [f"explore 1 {tag}0"], [f"explore 2 {tag}"],
                      [f"explore 1 {tag}", f"explore 2 {tag}"], [f"explore 1 {tag}", "opened"],
                      [f"explore 1 {tag}", "seek 2 0", f"explore 3 {tag}"]):
            self.pipe = BytesIO()
            with self.assertRaisesRegex(ProbeError, "native_incomplete"):
                self.navigate(steps, text="Find the Zoom menu")
            self.assertEqual(self.pipe.getvalue().count(b"go\n"), len(steps) - 1)
            self.assertIsNone(self.work.last_menu)
        with self.assertRaisesRegex(ProbeError, "native_incomplete"):
            self.navigate([f"explore 1 {tag}"])

    def test_anonymous_step_rechecks_lease_and_cannot_carry_to_another_window(self):
        first = "explore 1 ~" + "3" * 32
        def revoke(*args):
            self.work.handle = 90
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.navigate([first], text="Find the Zoom menu", progress=revoke)
        self.assertNotIn(b"go\n", self.pipe.getvalue())
        self.assertIsNone(self.work.last_menu)
        self.work.handle = 20
        self.assertEqual(self.navigate([first, "seek 2 0", "opened"], text="Find the Zoom menu"), "opened")
        self.work.check = Mock()
        self.work.check.image_name.return_value = APP
        self.pipe = BytesIO()
        self.assertEqual(self.navigate(text="Reopen that menu"), "expired")
        self.assertFalse(self.pipe.getvalue())

    def test_option_and_menu_protocols_cannot_be_mixed(self):
        text = "Open the menu containing Light Mode"
        for replies in (["located"], ["seek 1 0"], ["seek 1 1", "seek 2 0"], ["seek 1 1", "opened"],
                        ["seek 1 1", "located"], ["seek 1 1", "row 2"], ["seek 1 1", "row 1", "row 1"],
                        ["seek 1 1", "row 1", "seek 2 2"], ["seek 1 1", "row 1", "back 2"],
                        ["seek 1 1", "back 2", "located"], ["seek 1 1", "present"], ["branch 1"]):
            self.pipe = BytesIO()
            with self.assertRaisesRegex(ProbeError, "native_incomplete"):
                self.navigate(replies, text=text)
            self.assertLess(self.pipe.getvalue().count(b"go\n"), len(replies))
            self.assertIsNone(self.work.last_menu)
        for request in ("Find the Zoom menu", "Open menu View"):
            with self.assertRaisesRegex(ProbeError, "native_incomplete"):
                self.navigate(["located"], text=request)
        self.assertEqual(self.navigate(["seek 1 1", "row 1", "changed"], text=text), "changed")
        self.assertIsNone(self.work.last_menu)

    def test_check_option_revalidates_the_lease_after_backtracking(self):
        text = "Open the menu containing Full Screen"
        def revoke(index, total, label):
            if total is not None:
                self.assertEqual((index, total, label), (3, 3, "Checking option"))
                self.work.check = Mock()
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.navigate(["seek 1 1", "back 2", "seek 3 2", "row 1 0"], text=text, progress=revoke)
        self.assertNotIn(b"verify\n", self.pipe.getvalue())
        self.assertIsNone(self.work.last_menu)

    def test_search_discards_unverified_routes_and_rejects_protocol_errors(self):
        for replies in (["opened"], ["seek 1 1", "present"], ["back 1"], ["branch 1"],
                        ["seek 1 99"], ["seek 1 01"], ["seek 1 1", "seek 2 1"],
                        ["seek 1 1", "back 2", "opened"], ["seek 1 0", "back 2"],
                        ["seek 1 1", "seek 2 2", "seek 3 3", "seek 4 4"],
                        ["seek 1 1", "back 2", "seek 3 2", "back 4", "seek 5 0"]):
            self.pipe = BytesIO()
            with self.assertRaisesRegex(ProbeError, "native_incomplete"):
                self.navigate(replies, text="Find the Font Size menu")
            self.assertLess(self.pipe.getvalue().count(b"go\n"), len(replies))
            self.assertIsNone(self.work.last_menu)

    def test_search_revocation_prevents_backtracking_too(self):
        def revoke(index, total, label):
            if index == 2:
                self.work.writable = False
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.navigate(["seek 1 1", "back 2"], text="Where is the Zoom menu?", progress=revoke)
        self.assertEqual(self.pipe.getvalue().count(b"go\n"), 1)
        self.assertIsNone(self.work.last_menu)

    def test_trail_is_private_bounded_and_bound_to_grant(self):
        work = self.work
        labels = ("view", "appearance")
        trail = work.last_menu = menu_path.Trail(work.check, 10, 20, labels, 100)
        self.assertNotIn("appearance", repr(trail))
        with patch.object(menu_path, "monotonic", return_value=219.99):
            self.assertEqual(menu_path.resolve(work, ("",)), labels)
            self.assertEqual(menu_path.resolve(work, ("", "zoom")), labels + ("zoom",))
            self.assertIsNone(menu_path.resolve(work, ("", "view")))
            for attr, value in (("handle", 30), ("pid", 11), ("check", Mock()), ("writable", False)):
                with patch.object(work, attr, value):
                    self.assertIsNone(menu_path.resolve(work, ("",)))
        for now in (99, 220):
            with patch.object(menu_path, "monotonic", return_value=now):
                self.assertIsNone(menu_path.resolve(work, ("",)))

    def test_invalid_or_expired_request_cannot_change_focus(self):
        self.assertEqual(self.navigate(text="Open that menu again"), "expired")
        self.work.session.config["safety"]["max_batch"] = 1
        self.assertEqual(self.navigate(), "budget")
        self.work.writable = False
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.navigate()
        self.focus.assert_not_called()
        self.launch.assert_not_called()

    def test_ordered_approval_and_verified_replay_only(self):
        replies = ["branch 1", "branch 2", "opened"]
        self.assertEqual(self.navigate(replies), "opened")
        self.assertEqual(self.pipe.getvalue().count(b"go\n"), 2)
        self.assertNotIn("appearance", str(self.launch.call_args))
        self.assertNotIn("YXBwZWFyYW5jZQ==", str(self.launch.call_args))
        self.assertEqual(self.work.last_menu.labels, ("view", "appearance"))
        self.assertEqual(self.navigate(["branch 1", "missing"], text="Open that menu again"), "missing")
        self.assertIsNone(self.work.last_menu)

    def test_unexpected_or_incomplete_dispatch_cannot_authorize_replay(self):
        for replies in (["opened"], ["branch 2"], ["branch 1", "branch 1"], ["branch 1", "present"],
                        ["branch 1", "branch 2", "branch 3"]):
            with self.assertRaisesRegex(ProbeError, "native_incomplete"):
                self.navigate(replies)
            self.assertIsNone(self.work.last_menu)

    def test_recheck_before_every_expansion(self):
        def revoke(index, total, label):
            if index == 2:
                self.work.check = Mock()
        with self.assertRaisesRegex(ProbeError, "tabs_stale"):
            self.navigate(["branch 1", "branch 2"], progress=revoke)
        self.assertEqual(self.pipe.getvalue().count(b"go\n"), 1)
        self.assertIsNone(self.work.last_menu)

    def test_stop_or_wrong_focus_never_grants_expansion(self):
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.navigate(["interrupted"])
        self.guard.boundary = (1, 30)
        with self.assertRaisesRegex(ProbeError, "named_focus"):
            self.navigate()
        self.assertNotIn(b"go\n", self.pipe.getvalue())
        self.assertIsNone(self.work.last_menu)

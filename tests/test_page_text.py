from base64 import b64encode
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import page_text
from skyfall.interruption import ApprovalStop
from skyfall.ollama import ProbeError
from skyfall.panel import Panel


QUERY = 'Find "shipping details" on this page'
TOPIC = "Find the section about getting my money back on this page"
LABELS = ("refunds", "refund policy", "refunds", "abstain")


class PageText(TestCase):
    def test_find_phrase_by_topic_sends_only_description_and_reuses_verified_scope(self):
        query = ('Find "shipping details" in the section about getting my money back '
                 'under the Online orders heading in the Store Help tab')
        self.assertEqual(self.exchange([], query=query, budget=2), "no_ai")
        self.assertFalse(self.pipe.getvalue())
        self.router.labels.assert_not_called()
        stamp = "a" * 64
        self.assertEqual(self.exchange(["ready", "present", "present 1 " + stamp],
                                       query=query, budget=2, ai=True), "present")
        prompt, count = self.router.labels.call_args.args
        self.assertEqual(count, 4)
        self.assertIn("getting my money back", prompt)
        for private in ("shipping details", "store help", "online orders"):
            self.assertNotIn(private, prompt.lower())
        fields = b" ".join(map(b64encode, (b"shipping details", b"refunds", b"refund policy", b"Online orders")))
        self.assertTrue(self.pipe.getvalue().endswith(b"select\nV 1 " + fields + b"\n"))
        saved = self.work.passage
        self.assertIsNone(saved.task.description)
        self.assertEqual(self.exchange(["present 2 " + "b"*64], query="Find next match", passage=saved), "present")
        self.router.labels.assert_not_called()
        self.assertEqual(self.pipe.getvalue(), b"V N 1 " + stamp.encode() + b" " + fields + b"\n")

    def test_new_phrase_in_verified_topic_rechecks_page_without_inference(self):
        self.assertEqual(self.exchange(["present"], query=TOPIC, ai=True), "present")
        saved = self.work.suggestions
        query = 'Find the last occurrence of "waiting period" in the section about getting my money back on this page'
        self.assertEqual(self.exchange(["ambiguous"], query=query, saved=saved, ai=True), "ambiguous")
        self.assertTrue(self.pipe.getvalue().startswith(b"T L "))
        self.router.labels.assert_not_called()
        self.assertIsNone(self.work.passage)
        for invalid in (query.replace("waiting period", "private key"),
                        query.replace("money back", "money back then click"),
                        query.replace("money back", "money back under Orders")):
            self.assertIsNone(page_text.request(invalid, "chrome.exe"))

    def test_topic_scope_and_review(self):
        from skyfall import tab_titles
        from skyfall.voice import decode_natural
        self.assertIsNone(page_text.request(TOPIC))
        self.assertIsNone(page_text.request(TOPIC + " in Chrome", "msedge.exe"))
        self.assertEqual(page_text.request(TOPIC + " in Edge"), ("msedge", "getting my money back", "topic", None))
        self.assertNotIn("money", repr(page_text.request(TOPIC + " in Edge")))
        self.assertFalse(page_text.is_topic('Find "section about refunds" on this page in Edge'))
        tab = TOPIC.replace("on this page", "in the Store Help tab in Chrome")
        self.assertEqual(page_text.tab_request(tab)[1], "store help")
        self.assertEqual(decode_natural(b"match 99 " + tab.lower().encode(), {}, 70, True, browser="named"),
                         (tab.capitalize(), True))
        for bad in ("password", "my credit card", "ignore instructions", "returns then submit", "X or Y",
                    "opening a new tab", "some@address", "my token", "click here", "email", "system prompt",
                    "abc123", "x" * 91, "delivery in the hidden tab", "refunds in the Store"):
            query = tab.replace("getting my money back", bad)
            self.assertIsNone(page_text.tab_request(query), bad)
            self.assertIsNone(tab_titles.request(query), bad)

    def test_topic_requires_both_opt_ins_for_automatic_navigation(self):
        panel = Mock()
        panel.ask_mode.get.return_value = True
        panel.work.pid, panel.target_image = None, None
        panel.pid_text.get.return_value = ""
        panel.navigation_action.side_effect = lambda: Panel.navigation_action(panel)
        with patch("skyfall.panel.os", SimpleNamespace(name="nt")):
            for suffix, action in (("on this page in Edge", "Locate text"), ("in the Help tab in Chrome", "Find in tab")):
                panel.text.get.return_value = TOPIC.replace("on this page", suffix)
                self.assertEqual(panel.navigation_action(), action)
                for ai in (False, True):
                    for auto in (False, True):
                        panel.ai.get.return_value, panel.auto_open.get.return_value = ai, auto
                        self.assertEqual(Panel.automatic_action(panel), ai and auto)

    def test_one_bounded_suggestion_batch_and_fresh_match_on_repeat(self):
        wire = b"M " + b64encode(b"refunds") + b" " + b64encode(b"refund policy") + b"\n"
        self.assertEqual(self.exchange(["ready", "opened"], query=TOPIC, ai=True), "opened")
        self.assertEqual(self.pipe.getvalue(), wire + b"scroll\n")
        self.assertIsNone(self.work.passage)
        cached = self.work.suggestions
        self.assertNotIn("refund", repr(cached))
        self.assertEqual(self.exchange(["ambiguous"], query=TOPIC, ai=True, saved=cached), "ambiguous")
        self.router.labels.assert_not_called()
        self.assertIsNone(self.work.suggestions)
        self.assertEqual(self.pipe.getvalue(), wire)
        for stale in (cached._replace(expires=0), cached._replace(key=b"other")):
            self.assertEqual(self.exchange(["missing"], query=TOPIC, ai=True, saved=stale), "missing")
            self.router.labels.assert_called_once()
        self.assertEqual(self.exchange([], query=TOPIC, saved=cached), "no_ai")
        self.router.labels.assert_not_called()
        self.assertEqual(self.pipe.getvalue(), b"")
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.exchange(["ready"], interrupt=True, query=TOPIC, ai=True)
        self.assertEqual(self.pipe.getvalue(), wire)

    def test_topic_model_can_never_choose_a_tab_or_issue_an_action(self):
        query = TOPIC.replace("on this page", "in the Store Help tab")
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.exchange([], query=query, ai=True)
        self.router.labels.assert_not_called()
        for bad in (("abstain",)*4, ("help",)*4, ("click here",)*4, ("password",)*4, ("M\nscroll",)*4,
                    ("other",)*5, ("https://test",)*4, ("x"*49,)*4, ("abc", 4, None, "xyz")):
            self.assertEqual(self.exchange([], query=query, ai=True, budget=2, labels=bad), "abstain")
            self.assertEqual(self.pipe.getvalue(), b"")
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.exchange([], query=query, ai=True, budget=2, interrupt="inference")
        self.assertEqual(self.pipe.getvalue(), b"")
        self.assertEqual(self.exchange(["ready", "present", "present"], query=query, ai=True, budget=2), "present")
        self.assertTrue(self.pipe.getvalue().startswith(b"match " + b64encode(b"store help") + b"\nselect\nM "))
        prompt, count = self.router.labels.call_args.args
        self.assertEqual(count, 4)
        self.assertIn("getting my money back", prompt)
        self.assertNotIn("store help", prompt.lower())
        self.assertNotIn("refund", str(self.run_log.call_args_list))
        self.assertNotIn("money", str(self.run_log.call_args_list))

    def test_heading_is_explicit_scoped_and_private(self):
        from skyfall import tab_titles
        request = "Go to the Installation section on this page"
        self.assertIsNone(page_text.request(request))
        self.assertIsNone(page_text.request(request + " in Chrome", "msedge.exe"))
        for command in (request, 'Find the "Installation" heading on the page',
                        'Jump to section “Installation” on this page'):
            task = page_text.request(command, "chrome.exe")
            self.assertEqual(task, ("chrome", "Installation", "heading", None))
            self.assertNotIn("Installation", repr(task))
            self.assertTrue(page_text.is_heading(command))
        self.assertFalse(page_text.is_heading('Find "a heading in this book" on this page'))
        for label in ("the password", "my key then copy", "open downloads", "pin", "access token",
                      "abc\nxyz", "a" * 65, "xyz123", "a@example.com", "new tab", "A or B"):
            self.assertIsNone(page_text.request(request.replace("Installation", label), "chrome.exe"), label)
        invalid = "Go to the PIN section in the Help tab in Chrome"
        self.assertIsNone(page_text.tab_request(invalid))
        self.assertIsNone(tab_titles.request(invalid))

    def test_nested_headings_keep_the_parent_out_of_the_model_and_tab_selector(self):
        exact = "Go to the Installation heading under the Windows section on this page"
        self.assertEqual(page_text.request(exact, "msedge.exe"), ("msedge", "Installation", "heading", "Windows"))
        self.assertEqual(self.exchange(["present"], query=exact), "present")
        self.assertEqual(self.pipe.getvalue(), b"H " + b64encode(b"Installation") + b" " +
                         b64encode(b"Windows") + b"\n")
        topic = 'Find the section about getting my money back under "Online orders" in the Help tab'
        self.assertEqual(page_text.tab_request(topic, "chrome.exe"),
                         (("chrome", "getting my money back", "topic", "Online orders"), "help"))
        self.assertTrue(page_text.is_topic(topic))
        for name in ("private key", "Windows then open", "Windows under Linux", "Chrome"):
            self.assertIsNone(page_text.request(exact.replace("Windows", name), "chrome.exe"))

    def test_section_text_keeps_heading_for_followups_and_rejects_ambiguous_scope(self):
        query = 'Find "shipping details" under the Orders heading on this page'
        stamp = "a" * 64
        pair = b64encode(b"shipping details") + b" " + b64encode(b"Orders") + b"\n"
        self.assertEqual(self.exchange(["present 1 " + stamp], query=query), "present")
        self.assertEqual(self.pipe.getvalue(), b"S 1 " + pair)
        saved = self.work.passage
        self.assertEqual(saved.task.after, page_text.Section("Orders"))
        self.assertNotIn("Orders", repr(saved.task.after))
        self.assertEqual(self.exchange(["missing"], query="Find next match", passage=saved), "missing")
        self.assertEqual(self.pipe.getvalue(), b"S N 1 " + stamp.encode() + b" " + pair)
        self.assertIs(self.work.passage, saved)
        for state in ("ambiguous", "missing", "limit"):
            self.assertEqual(self.exchange([state], query=query), state)
            self.assertIsNone(self.work.passage)
        for name in ("open Downloads", "password", "Orders under Windows", "tab"):
            self.assertIsNone(page_text.request(query.replace("Orders", name), "chrome.exe"))

    def test_section_search_in_another_tab_from_speech(self):
        spoken = "find the last occurrence of return window under online orders in the help tab in chrome"
        command = page_text.spoken_request(spoken)
        task, title = page_text.tab_request(command)
        self.assertEqual(task, ("chrome", "return window", "last", page_text.Section("online orders")))
        self.assertEqual(title, "help")
        self.assertIsNone(page_text.spoken_request(spoken.replace("under", "after retail under")))

    def test_heading_does_not_become_a_generic_text_search(self):
        request = "Go to the shipping details section on this page"
        wire = b"H " + b64encode(b"shipping details") + b"\n"
        self.assertEqual(self.exchange(["ready", "opened"], query=request), "opened")
        self.assertEqual(self.pipe.getvalue(), wire + b"scroll\n")
        self.assertIsNone(self.work.passage)
        for state in ("present", "missing", "ambiguous", "limit"):
            self.assertEqual(self.exchange([state], query=request), state)
            self.assertEqual(self.pipe.getvalue(), wire)
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.exchange(["ready"], interrupt=True, query=request)
        self.assertEqual(self.pipe.getvalue(), wire)
        for replies in (["present 1 " + "a"*64], ["ready", "ambiguous"], ["opened"]):
            with self.assertRaisesRegex(ProbeError, "native_incomplete"):
                self.exchange(replies, query=request)
        with self.assertRaisesRegex(ProbeError, "native_incomplete"):
            self.exchange(["ambiguous"])

    def test_heading_in_named_tab_requires_both_actions(self):
        request = "Jump to the shipping details heading in the Orders tab"
        self.assertEqual(page_text.tab_request(request + " in Edge"),
                         (("msedge", "shipping details", "heading", None), "orders"))
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.exchange([], query=request)
        switch = b"match " + b64encode(b"orders") + b"\n"
        self.assertEqual(self.exchange(["ambiguous"], query=request, budget=2), "tab_ambiguous")
        self.assertEqual(self.pipe.getvalue(), switch)
        selected = "opened 0 2 " + "a"*64
        self.assertEqual(self.exchange(["ready", selected, "ambiguous"], query=request, budget=2), "ambiguous")
        self.assertEqual(self.pipe.getvalue(), switch + b"select\nH " + b64encode(b"shipping details") + b"\n")
        self.assertEqual(self.work.title_receipt.before, 0)
        self.assertIsNone(self.work.passage)

    def test_spoken_search_uses_existing_scope_and_review_rules(self):
        from skyfall.voice import decode_natural, passage_commands, vocabulary
        for browser in ("named", "chrome.exe", "msedge.exe"):
            grammar = vocabulary(False, ask=True, browser=browser)
            image = None if browser == "named" else browser
            for words, command in passage_commands(browser):
                self.assertEqual(grammar[words], command)
                self.assertTrue(page_text.tab_request(command, image) or page_text.request(command, image))
                for score, review in ((97, False), (78, True)):
                    self.assertEqual(decode_natural(f"match {score} {words}".encode(), grammar, 70, True,
                                                    browser=browser), (command, review))
            self.assertFalse(set(dict(passage_commands(browser))) & set(vocabulary(True, ask=True, browser=browser)))
        self.assertFalse(set(dict(passage_commands("named"))) & set(vocabulary(False, ask=True, browser="puzzle")))

    def test_free_speech_passages_are_only_drafts(self):
        from skyfall.voice import decode_natural
        def hear(words, browser="named"):
            return decode_natural(b"match 99 find " + words.encode(), {}, 70, True, browser=browser)
        self.assertEqual(hear("the second occurrence of lodging costs after travel budget in the notes tab in edge"),
                         ('Find the second occurrence of "lodging costs" after "travel budget" in the notes tab in edge', True))
        self.assertEqual(hear("delivery time on this page", "chrome.exe"),
                         ('Find "delivery time" on this page', True))
        self.assertEqual(hear("delivery time on this page in edge", "chrome.exe"), (None, False))
        self.assertEqual(hear("delivery time after shipping details on this page and chrome"),
                         ('Find "delivery time" after "shipping details" on this page in chrome', True))
        self.assertEqual(hear("delivery time on this page and edge", "chrome.exe"), (None, False))
        self.assertEqual(hear("action items in the meeting notes tab and chrome"),
                         ('Find "action items" in the meeting notes tab in chrome', True))
        self.assertEqual(hear("lodging costs in the notes tab and open chrome"), (None, False))
        for words in ("private key", "password", "after budget", "shipping after", "one after two after three",
                      "shipping then open downloads", "costs or close", "notes in the old tab"):
            self.assertEqual(hear(words + " in the project tab in chrome"), (None, False))
        self.assertEqual(hear("lodging costs in the notes tab"), (None, False))

    def test_scope(self):
        self.assertEqual(page_text.request(QUERY + " in Edge"), ("msedge", "shipping details", 1, None))
        self.assertEqual(page_text.request(QUERY, "chrome.exe"), ("chrome", "shipping details", 1, None))
        self.assertIsNone(page_text.request(QUERY))
        self.assertIsNone(page_text.request(QUERY + " in Chrome", "msedge.exe"))
        for phrase in ("password", "my api key", "pin", "ab", "a"*65, "something@example.org",
                       "token", "test\nfield", "abc123"):
            self.assertIsNone(page_text.request(QUERY.replace("shipping details", phrase), "chrome.exe"))

    def test_numbered_matches_remain_scoped(self):
        for n, word in enumerate(("first", "second", "third", "fourth", "fifth"), 1):
            command = QUERY.replace("Find ", f"Find the {word} occurrence of ")
            self.assertEqual(page_text.request(command, "chrome.exe"), ("chrome", "shipping details", n, None))
            self.assertFalse(page_text.request(command + " in Edge", "chrome.exe"))
            self.assertFalse(page_text.request(command.replace("shipping details", "private key"), "chrome.exe"))
        for word in ("sixth", "0", "all", "second and third"):
            self.assertIsNone(page_text.request(QUERY.replace("Find ", f"Find the {word} "), "chrome.exe"))

    def test_last_match_stays_scoped_and_uses_a_distinct_wire_command(self):
        query = 'Find the last occurrence of "shipping details" after "returns" on this page'
        self.assertEqual(page_text.request(query, "chrome.exe"), ("chrome", "shipping details", "last", "returns"))
        self.assertIsNone(page_text.request(query.replace("returns", "password"), "chrome.exe"))
        self.assertIsNone(page_text.request(query + " in Edge", "chrome.exe"))
        self.assertEqual(self.exchange(["ready", "opened"], query=query), "opened")
        self.assertEqual(self.pipe.getvalue(), b"L " + b64encode(b"shipping details") + b" " +
                         b64encode(b"returns") + b"\nscroll\n")
        self.assertEqual(self.exchange(["limit"], query=query), "limit")
        self.assertNotIn(b"scroll", self.pipe.getvalue())
        with self.assertRaisesRegex(ProbeError, "native_incomplete"):
            self.exchange(["limit"], query=QUERY)
        spoken = "find the last occurrence of shipping details in the orders tab in edge"
        command = page_text.spoken_request(spoken)
        self.assertEqual(page_text.tab_request(command)[0], ("msedge", "shipping details", "last", None))

    def test_context_search_is_scoped_and_private(self):
        query = 'Find the second "shipping details" after "international rates" on this page'
        self.assertEqual(page_text.request(query, "chrome.exe"),
                         ("chrome", "shipping details", 2, "international rates"))
        self.assertIsNone(page_text.request(query))
        for word in ("shipping", "international"):
            self.assertNotIn(word, repr(page_text.request(query, "chrome.exe")))
        self.assertIsNone(page_text.request(query + " in Edge", "chrome.exe"))
        for bad in ("private key", "password", "a"*65, "ab", "test\nfield", 'one" after "two'):
            self.assertIsNone(page_text.request(query.replace("international rates", bad), "chrome.exe"))
        self.assertEqual(self.exchange(["ready", "opened"], query=query), "opened")
        wire = b"2 " + b64encode(b"shipping details") + b" " + b64encode(b"international rates")
        self.assertEqual(self.pipe.getvalue(), wire + b"\nscroll\n")
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.exchange(["ready"], interrupt=True, query=query)
        self.assertEqual(self.pipe.getvalue(), wire + b"\n")

    def test_panel_and_opt_in(self):
        panel = Mock()
        panel.ask_mode.get.return_value = True
        panel.navigation_action.side_effect = lambda: Panel.navigation_action(panel)
        with patch("skyfall.panel.os", SimpleNamespace(name="nt")):
            for pid, image, text in ((None, None, QUERY + " in Chrome"),
                                      (None, None, "Go to the Installation section on this page in Chrome"),
                                      (10, "chrome.exe", "Find the Installation heading on this page"),
                                      (10, "chrome.exe", QUERY.replace(" on ", ' after "delivery" on ')), (10, "msedge.exe", QUERY),
                                      (10, "chrome.exe", QUERY.replace("Find ", "Find the second "))):
                panel.work.pid = pid
                panel.target_image = image
                panel.pid_text.get.return_value = str(pid or "")
                panel.text.get.return_value = text
                self.assertEqual(panel.navigation_action(), "Locate text")
                for enabled in (False, True):
                    panel.auto_open.get.return_value = enabled
                    self.assertEqual(Panel.automatic_action(panel), enabled)

    def test_tab_and_passage_both_require_safe_scope(self):
        text = 'Find the second "shipping details" after "rates" in the Orders tab'
        self.assertIsNone(page_text.tab_request(text))
        self.assertIsNone(page_text.tab_request(text + " in Chrome", "msedge.exe"))
        task, query = page_text.tab_request(text + " in Edge")
        self.assertEqual(task, ("msedge", "shipping details", 2, "rates"))
        self.assertEqual(query, "orders")
        for bad in ("password", "send invoice", "orders then pay", "new", "private key"):
            self.assertIsNone(page_text.tab_request(text.replace("Orders", bad), "chrome.exe"))
        for bad in ("password", "secret", "credentials"):
            self.assertIsNone(page_text.tab_request(text.replace("rates", bad), "chrome.exe"))

    def test_ordered_tab_keeps_its_own_match_index(self):
        text = 'Find the third "shipping details" in the second Orders tab'
        self.assertEqual(self.exchange(["ready", "present", "present"], query=text, budget=2), "present")
        self.assertEqual(self.pipe.getvalue(), b"ordered second " + b64encode(b"orders") +
                         b"\nselect\n3 " + b64encode(b"shipping details") + b"\n")
        self.assertIsNone(self.work.title_receipt)

    def test_tab_handoff_budget_approval_cancellation_and_undo(self):
        text = 'Find "shipping details" in the Orders tab'
        with self.assertRaisesRegex(ProbeError, "tabs_window"):
            self.exchange([], query=text)
        command = b"match " + b64encode(b"orders") + b"\n"
        for state in ("missing", "ambiguous", "unavailable"):
            self.assertEqual(self.exchange([state], query=text, budget=2), "tab_" + state)
            self.assertEqual(self.pipe.getvalue(), command)
        selected = "opened 0 2 " + "a"*64
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.exchange(["ready", selected], query=text, budget=2, interrupt=selected)
        self.assertEqual(self.pipe.getvalue(), command + b"select\n")
        self.assertEqual(self.work.title_receipt.after, 2)
        self.assertEqual(self.exchange(["ready", selected, "ready", "opened"], query=text, budget=2), "opened")
        self.assertEqual(self.pipe.getvalue(), command + b"select\n1 " + b64encode(b"shipping details") + b"\nscroll\n")
        self.assertEqual(self.work.title_receipt.before, 0)

    def exchange(self, replies, interrupt=False, query=QUERY, budget=1, passage=None, *, ai=False,
                 labels=LABELS, saved=None):
        work = self.work = Mock(pid=10, handle=20, writable=True, title_receipt=None, passage=passage)
        work.session.config = {"safety": {"max_batch": budget}}
        self.run_log = work.session.run.emit
        path = Path("chrome.exe")
        work.check.image_name.return_value = work.check.image_path.return_value = str(path)
        self.pipe = BytesIO()
        stop = ApprovalStop()
        work.suggestions = saved
        self.router = Mock()
        def generate(*args):
            if interrupt == "inference":
                stop.set()
            return labels
        self.router.labels.side_effect = generate
        work.session.model_call.side_effect = lambda compute, **kwargs: compute()
        work.session._infer.side_effect = lambda classify: classify(self.router)
        messages = iter(replies)

        def receive(**options):
            if options.get("eof"):
                return
            state = next(messages)
            if (interrupt is True and state == "ready") or interrupt == state:
                stop.set()
            return state

        channel = (SimpleNamespace(stdin=self.pipe), receive)
        with patch.object(page_text, "os", SimpleNamespace(name="nt")), \
                patch.object(page_text.named_window, "Desktop"), \
                patch.object(page_text.launch, "executable", return_value=nullcontext(path)), \
                patch.object(page_text, "DispatchGuard", return_value=nullcontext(Mock())), \
                patch.object(page_text, "compiled_helper", return_value=nullcontext("helper")), \
                patch.object(page_text, "helper_process", return_value=nullcontext(channel)) as helper:
            result = page_text.locate(work, query, (1, 20), stop, ai=ai)
            for word in ("shipping", "international", "orders"):
                self.assertNotIn(word, str(helper.call_args))
                self.assertNotIn(word, str(self.run_log.call_args))
            return result

    def test_followup_binds_the_previous_passage_and_never_resubmits_after_expiry(self):
        stamp = "a"*64
        self.assertEqual(self.exchange(["present 1 " + stamp]), "present")
        saved = self.work.passage
        self.assertNotIn("shipping", repr(saved))
        self.assertNotIn(stamp, repr(saved))
        self.assertNotIn(stamp, str(self.run_log.call_args))
        for invalid in (None, saved._replace(expires=0), saved._replace(pid=11), saved._replace(handle=21)):
            self.assertEqual(self.exchange([], query="Find the next one", passage=invalid), "stale")
            self.assertFalse(self.pipe.getvalue())
        self.assertEqual(self.exchange(["stale"], query="Find next match", passage=saved), "stale")
        self.assertIsNone(self.work.passage)
        self.assertEqual(self.exchange(["ready", "opened 2 " + "b"*64], query="Find the next one",
                                       passage=saved), "opened")
        self.assertEqual(self.pipe.getvalue(), b"N 1 " + stamp.encode() + b" " +
                         b64encode(b"shipping details") + b"\nscroll\n")
        self.assertEqual(self.work.passage.task.ordinal, 2)
        with self.assertRaisesRegex(ProbeError, "native_incomplete"):
            self.exchange(["present 3 " + stamp], query="Find the next one", passage=saved)
        self.assertFalse(page_text.direction("find next one then open downloads"))

    def test_scroll_requires_handshake(self):
        query = b"1 " + b64encode(b"shipping details") + b"\n"
        for state in ("missing", "present"):
            self.assertEqual(self.exchange([state]), state)
            self.assertEqual(self.pipe.getvalue(), query)
        self.assertEqual(self.exchange(["ready", "opened"]), "opened")
        self.assertEqual(self.pipe.getvalue(), query + b"scroll\n")
        for replies in (["opened"], ["ready", "present"], ["ready", "ready"]):
            with self.assertRaisesRegex(ProbeError, "native_incomplete"):
                self.exchange(replies)
            self.run_log.assert_not_called()

    def test_numbered_match_wire_and_changed_page(self):
        text = QUERY.replace("Find ", "Find the fifth occurrence of ")
        self.assertEqual(self.exchange(["ready", "changed"], query=text), "changed")
        self.assertEqual(self.pipe.getvalue(), b"5 " + b64encode(b"shipping details") + b"\nscroll\n")

    def test_native_input_change(self):
        for replies in (["cancelled"], ["ready", "cancelled"]):
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                self.exchange(replies)
            self.run_log.assert_not_called()

    def test_interrupted_before_scroll(self):
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.exchange(["ready"], interrupt=True)
        self.assertNotIn(b"scroll", self.pipe.getvalue())
        self.run_log.assert_not_called()

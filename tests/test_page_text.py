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


class PageText(TestCase):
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
        for word in ("sixth", "last", "0", "all", "second and third"):
            self.assertIsNone(page_text.request(QUERY.replace("Find ", f"Find the {word} "), "chrome.exe"))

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

    def exchange(self, replies, interrupt=False, query=QUERY):
        work = Mock(pid=10, handle=20, writable=True)
        work.session.config = {"safety": {"max_batch": 1}}
        self.run_log = work.session.run.emit
        path = Path("chrome.exe")
        work.check.image_name.return_value = work.check.image_path.return_value = str(path)
        self.pipe = BytesIO()
        stop = ApprovalStop()
        messages = iter(replies)

        def receive(**options):
            if options.get("eof"):
                return
            state = next(messages)
            if interrupt and state == "ready":
                stop.set()
            return state

        channel = (SimpleNamespace(stdin=self.pipe), receive)
        with patch.object(page_text, "os", SimpleNamespace(name="nt")), \
                patch.object(page_text.named_window, "Desktop"), \
                patch.object(page_text.launch, "executable", return_value=nullcontext(path)), \
                patch.object(page_text, "DispatchGuard", return_value=nullcontext(Mock())), \
                patch.object(page_text, "compiled_helper", return_value=nullcontext("helper")), \
                patch.object(page_text, "helper_process", return_value=nullcontext(channel)) as helper:
            result = page_text.locate(work, query, (1, 20), stop)
            for word in ("shipping", "international"):
                self.assertNotIn(word, str(helper.call_args.args))
                self.assertNotIn(word, str(self.run_log.call_args))
            return result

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

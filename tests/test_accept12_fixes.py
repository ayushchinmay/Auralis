"""Regression tests for open-window answers, hover pointer context, URL redirects,
multi-line action parsing, append-vs-replace checks, and visual-click safety gates."""
import json
import unittest
from unittest.mock import Mock

from skyfall.core_loop import parse_action, run_general
from skyfall.ollama import ModelStop
from skyfall.outcomes import host_matches_url
from skyfall.reasoning import answer_screen


class Accept12FixTests(unittest.TestCase):
    def test_host_matches_url_handles_brand_redirect_and_rejects_spoofs(self):
        self.assertTrue(host_matches_url("https://www.bbc.com/news", "https://www.bbc.co.uk"))
        self.assertTrue(host_matches_url("bbc.com", "https://bbc.co.uk"))
        self.assertTrue(host_matches_url("https://example.org/page", "https://www.example.org/"))
        self.assertFalse(host_matches_url("https://bbc.evil.com", "https://www.bbc.co.uk"))
        self.assertFalse(host_matches_url("https://notbbc.com", "https://bbc.co.uk"))
        self.assertFalse(host_matches_url("javascript:alert(1)", "https://bbc.co.uk"))
        self.assertFalse(host_matches_url("", "https://bbc.co.uk"))

    def test_parse_action_uses_first_nonempty_line(self):
        raw = '\nkeys ctrl+a\nkeys backspace\ntype #1 "HELLO WORLD"\n'
        action = parse_action(raw, [{"id": 1, "role": "document", "label": "Text editor"}])
        self.assertIsNotNone(action)
        self.assertEqual((action.kind, action.text), ("keys", "ctrl+a"))

    def test_answer_screen_lists_os_windows_without_screen_capture(self):
        host = Mock()
        host.request.return_value = {"status": "ok", "windows": ["Calculator", "Notepad"]}
        agent = Mock(desktop=host)
        agent.chat.return_value = json.dumps("windows")
        screen = {"status": "ok", "hwnd": 1, "revision": "r1", "elements": [], "browser": True}
        with ModelStop() as stop:
            ans = answer_screen(agent, screen, "What windows do I have open?", stop, mode="answer")
        self.assertEqual(ans, "Open windows:\n- Calculator\n- Notepad")
        host.request.assert_called_once_with("windows")

    def test_answer_screen_passes_pointer_over_to_model(self):
        host = Mock()
        def req(op, **kw):
            if op == "pointerControl":
                return {"status": "ok", "role": "button", "label": "Equals"}
            if op == "observe":
                return {"status": "ok", "image": "img"}
            if op == "observing":
                return {"status": "ok", "current": True}
            return {"status": "blocked"}
        host.request.side_effect = req
        agent = Mock(desktop=host)
        agent.chat.side_effect = [json.dumps("screen"), "Equals evaluates the expression."]
        screen = {
            "status": "ok", "hwnd": 10, "revision": "r1", "browser": False,
            "protectedContent": False,
            "elements": [{"id": 1, "role": "button", "label": "Equals", "x": 10, "y": 20}],
        }
        with ModelStop() as stop:
            ans = answer_screen(agent, screen, "What does this button do?", stop, mode="answer")
        self.assertEqual(ans, "Equals evaluates the expression.")
        payload = json.loads(agent.chat.call_args_list[1].args[1])
        self.assertEqual(payload["pointer_over"], {"role": "button", "label": "Equals"})

    def test_editor_append_never_reports_false_done(self):
        host = Mock()
        doc = {"id": 1, "role": "document", "label": "Text editor", "runtime": "rt1",
               "value": "hello world", "focused": True, "x": 10, "y": 10, "width": 200, "height": 200}
        after = dict(doc, value="hello worldHELLO WORLD")
        host.snapshot.return_value = {"status": "ok", "hwnd": 5, "revision": "r1", "window": "Notepad",
                                      "browser": False, "elements": [doc]}
        def req(op, **kw):
            if op == "catalog":
                return {"names": ["Notepad"]}
            if op == "typeAny":
                host.snapshot.return_value = {"status": "ok", "hwnd": 5, "revision": "r2", "window": "Notepad",
                                              "browser": False, "elements": [after]}
                return {"status": "ok", "verified": True, "replaced": False, "beforeEmpty": False,
                        "beforeLength": 11, "value": "hello worldHELLO WORLD", "runtime": "rt1", "label": "Text editor"}
            return {"status": "ok"}
        host.request.side_effect = req
        agent = Mock(desktop=host, pointer=None)
        agent.chat.side_effect = [
            json.dumps("D"),
            json.dumps("current"),
            json.dumps({"app": "", "effect": "editor", "target": "", "state": ""}),
            'type #1 "HELLO WORLD"',
            json.dumps(False),
        ]
        with ModelStop() as stop:
            ok, reply, _ = run_general(agent, "Now make it all capitals", stop, max_turns=4)
        self.assertFalse(ok)
        self.assertIn("appended", reply.lower())

    def test_look_blocks_consequential_target_before_capture(self):
        host = Mock()
        host.snapshot.return_value = {"status": "ok", "hwnd": 5, "revision": "r1", "window": "App",
                                      "browser": True, "elements": []}
        host.request.return_value = {"names": []}
        agent = Mock(desktop=host, pointer=None)
        agent.chat.side_effect = [
            json.dumps("D"),
            json.dumps("current"),
            json.dumps({"app": "", "effect": "other", "target": "", "state": ""}),
            'look "Delete"',
        ]
        with ModelStop() as stop:
            ok, reply, _ = run_general(agent, "Remove this item", stop, max_turns=3)
        self.assertFalse(ok)
        self.assertIn("sensitive", reply.lower())
        ops = [c.args[0] for c in host.request.call_args_list]
        self.assertNotIn("capture", ops)
        self.assertNotIn("clickPoint", ops)

    def test_goto_not_blocked_by_advisory_question_effect(self):
        host = Mock()
        before = {"status": "ok", "hwnd": 5, "revision": "r1", "window": "Chrome", "browser": True, "elements": []}
        after = {"status": "ok", "hwnd": 5, "revision": "r2", "window": "BBC - Chrome", "browser": True,
                 "elements": [{"id": 1, "role": "edit", "label": "Address", "value": "https://www.bbc.com/",
                               "content": False, "x": 10, "y": 10},
                              {"id": 2, "role": "text", "label": "Home", "content": True, "x": 10, "y": 80},
                              {"id": 3, "role": "hyperlink", "label": "News", "content": True, "x": 10, "y": 90}]}
        host.snapshot.return_value = before
        def req(op, **kw):
            if op == "catalog":
                return {"names": []}
            if op == "goto":
                host.snapshot.return_value = after
            return {"status": "dispatched"}
        host.request.side_effect = req
        agent = Mock(desktop=host, pointer=None)
        agent.chat.side_effect = [
            json.dumps("D"),
            json.dumps("utility"),
            json.dumps({"app": "", "effect": "question", "target": "", "state": ""}),
            'goto "https://www.bbc.co.uk"',
            'done "Opened BBC"',
        ]
        with ModelStop() as stop:
            ok, reply, _ = run_general(agent, "Go to bbc.co.uk", stop, max_turns=4)
        self.assertTrue(ok, reply)
        self.assertIn("bbc.com", reply)

    def test_press_id_enter_maps_to_keys_enter_when_no_enter_button(self):
        action = parse_action('press #109 "Enter"', [{"id": 109, "role": "edit", "label": "Taxes"}])
        self.assertEqual((action.kind, action.text), ("keys", "enter"))
        btn = parse_action('press #2 "Enter"', [{"id": 2, "role": "button", "label": "Enter"}])
        self.assertEqual((btn.kind, btn.index), ("press", 2))

    def test_fuzzy_wake_phrase_and_polite_stop(self):
        from skyfall.activation import Conversation
        conv = Conversation("Hey cursor", clock=lambda: 10)
        self.assertEqual(conv.accept("Okay, hey cursor open Paint"), "open Paint")
        conv.idle()
        self.assertEqual(conv.accept("Hey curser, open Notepad"), "open Notepad")
        self.assertEqual(conv.accept("Stop please.", busy=True), "Stop please.")
        conv.idle()
        self.assertIsNone(conv.accept("Can you pass the salt?"))

    def test_type_on_menuitem_does_not_burn_written_guard(self):
        host = Mock()
        menu = {"id": 1, "role": "menuitem", "label": "Folder", "runtime": "rt_menu", "x": 10, "y": 10}
        host.snapshot.return_value = {"status": "ok", "hwnd": 5, "revision": "r1", "window": "Desktop - File Explorer",
                                      "browser": False, "elements": [menu]}
        host.request.side_effect = lambda op, **kw: {"names": []} if op == "catalog" else {"status": "ok"}
        host.act.return_value = {"status": "dispatched"}
        agent = Mock(desktop=host, pointer=None)
        agent.chat.side_effect = [
            json.dumps("D"),
            json.dumps("current"),
            json.dumps({"app": "", "effect": "other", "target": "", "state": ""}),
            'type #1 "Taxes"',
            'press #1 "Folder"',
            'done "done"',
        ]
        with ModelStop() as stop:
            ok, reply, _ = run_general(agent, "Create a folder called Taxes", stop, max_turns=3)
        self.assertFalse(ok)
        self.assertNotIn("already sent", reply.lower())
        host.act.assert_called_once()

    def test_browser_address_bar_blocks_search_query(self):
        host = Mock()
        addr = {"id": 1, "role": "edit", "label": "Address and search bar", "value": "youtube.com",
                "runtime": "rt_addr", "content": False, "x": 10, "y": 10}
        host.snapshot.return_value = {"status": "ok", "hwnd": 5, "revision": "r1", "window": "YouTube - Chrome",
                                      "browser": True, "elements": [addr]}
        host.request.return_value = {"names": []}
        agent = Mock(desktop=host, pointer=None)
        agent.chat.side_effect = [
            json.dumps("D"),
            json.dumps("current"),
            json.dumps({"app": "", "effect": "playback", "target": "", "state": ""}),
            'type #1 "lofi music"',
            'type #1 "lofi music"',
            'type #1 "lofi music"',
        ]
        with ModelStop() as stop:
            ok, reply, _ = run_general(agent, "Search YouTube for lofi music", stop, max_turns=4)
        self.assertFalse(ok)
        self.assertIn("address bar", reply.lower())
        self.assertNotIn("typeAny", [c.args[0] for c in host.request.call_args_list])

    def test_drawing_hint_surfaces_collapsed_palette_guidance(self):
        host = Mock()
        canvas = {"id": 1, "role": "pane", "label": "Canvas", "runtime": "rt_c",
                  "surface": True, "width": 600, "height": 400, "x": 300, "y": 300}
        host.snapshot.return_value = {"status": "ok", "hwnd": 5, "revision": "r1", "window": "Untitled - Paint",
                                      "browser": False, "elements": [canvas]}
        host.request.return_value = {"names": []}
        agent = Mock(desktop=host, pointer=None)
        agent.chat.side_effect = [
            json.dumps("D"),
            json.dumps("current"),
            json.dumps({"app": "", "effect": "drawing", "target": "", "state": ""}),
            'done "stopped"',
        ]
        with ModelStop() as stop:
            run_general(agent, "Draw a triangle", stop, max_turns=1)
        prompt = agent.chat.call_args_list[3].args[1]
        self.assertIn("No expanded color swatches", prompt)


if __name__ == "__main__":
    unittest.main()

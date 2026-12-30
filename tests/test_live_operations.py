"""Contracts for the supervised preview. Desktop passes are reported separately."""
import unittest
from unittest.mock import Mock, patch
from skyfall import grounding, operations
from skyfall.agent import Agent, Step, parse
from skyfall.ollama import ModelStop, ProbeError
from skyfall.config import local_tag


def screen(revision, names, display):
    return dict(status="ok", revision=str(revision), hwnd=81, window="Untitled",
                elements=[dict(id=i+1, label=n, role="button", focused=False) for i,n in enumerate(names)]
                + [dict(id=len(names)+1,label=display,role="text",focused=False)])


class Operations(unittest.TestCase):
    def setUp(self):
        self.host = Mock()
        self.agent = Agent(self.host)
        self.stop = ModelStop()
        self.host.request.return_value = dict(status="ok")
        self.host.act.return_value = dict(status="dispatched")
        self.initial = screen(1, ["One", "Two", "Plus", "Equals"], "0")
        self.agent.chat = Mock(return_value="One|Plus|Two|Equals")

    def sequence(self, confirm=lambda _:True):
        return operations.sequence(self.agent, self.initial, "1+2=", self.stop, lambda _:None, confirm)

    def test_sequence_rebinds_live_layout_for_each_label(self):
        self.host.snapshot.side_effect = [
            screen(i, ["Equals","Two","One","Plus"], v)
            for i,v in enumerate(["1","1 +","2","Result 3"], 2)]
        self.assertTrue(self.sequence()[0])
        self.assertEqual([(c.args[0]["revision"], c.args[2]) for c in self.host.act.call_args_list],
                         [("1",1),("2",4),("3",2),("4",1)])

    def test_missing_or_ambiguous_button_interrupts_before_second_press(self):
        self.host.snapshot.return_value = screen(2,["Two","Plus","Plus","Equals"], "1")
        self.assertFalse(self.sequence()[0])
        self.assertEqual(self.host.act.call_count,1)

    def test_unexpected_display_is_not_success(self):
        self.host.snapshot.side_effect = [screen(i, ["One","Plus","Two","Equals"], v)
                                          for i,v in enumerate(["1","1 +","2","Result 4"], 2)]
        self.assertFalse(self.sequence()[0])

    def test_cancel_or_reject_never_sends_the_next_button(self):
        self.assertFalse(self.sequence(lambda _:False)[0])
        self.host.act.assert_not_called()
        self.host.snapshot.return_value = screen(2, ["One","Two","Plus","Equals"], "1")
        self.host.act.side_effect = lambda *args: self.stop.stop() or {"status":"dispatched"}
        with self.assertRaises(ProbeError):
            self.sequence()
        self.assertEqual(self.host.act.call_count,1)

    def test_paths_are_data_only(self):
        self.assertEqual(operations.parse_paths("M5 5L90,10L40,50Z"),
                         [[[50,50],[900,100],[400,500],[50,50]]])
        for invalid in ("M0 1 L20 102","M0 2L5 4 <script>", "L0 1L4 8", "M-1 5L3 2"):
            self.assertEqual(operations.parse_paths(invalid), [])
        for invalid in ("1/0", "1**4", "2;exit", "open(1)", "1//3"):
            self.assertIsNone(operations.expected(invalid))

    def test_multi_step_plan_uses_user_input_and_no_screen_instructions(self):
        self.agent.chat.return_value = 'open "Example"\nsearch "orbit decay"'
        self.assertEqual(operations.plan(self.agent, "Open Example and search for orbit decay", parse),
                         [Step("open","Example"),Step("search","orbit decay")])
        self.agent.chat.return_value = 'open "Example"\nrun "code"'
        self.assertEqual(operations.plan(self.agent, "Open Example", parse), [])

    def test_model_no_newline_stop_and_no_thinking(self):
        agent = Agent()
        agent.client = Mock()
        agent.tag = "local:4b"
        agent.client.models.return_value = {}
        agent.client.call.return_value = {"done": True,"message":{"content":"\nwindows"}}
        self.assertEqual(parse(agent.chat("system","request"), []), Step("windows"))
        body = agent.client.call.call_args.args[1]
        self.assertNotIn('stop',body['options'])
        self.assertFalse(body["think"])
        self.assertEqual(body["options"]["num_ctx"],8192)

    def test_only_local_namespaced_tags(self):
        self.assertTrue(local_tag("vendor/model:4b-q4"))
        for tag in ("../model:v", "foo/bar/baz:t", "https://a/b:c", "a/cloud:v"):
            self.assertFalse(local_tag(tag))

    @patch("skyfall.grounding.locate",return_value=[500,410])
    def test_visual_label_mismatch_cannot_dispatch(self, locate):
        self.initial["protectedContent"] = False
        self.host.request.side_effect = [dict(status="ok"),dict(status="ok",image="test"),
                                         dict(status="ok",id=2,label="Delete")]
        found, reason = grounding.identify(self.agent,self.initial,"Copy",self.stop,Mock(),lambda _:True)
        self.assertIsNone(found)
        self.assertIn("did not match",reason)
        self.host.act.assert_not_called()

    @patch("skyfall.grounding.locate",return_value=[500,410])
    def test_changed_label_after_confirmation_is_rejected(self, locate):
        self.initial["protectedContent"] = False
        self.host.request.side_effect = [dict(status="ok"),dict(status="ok",image="test"),
                                         dict(status="ok",id=2,label="Copy"),dict(status="ok"),
                                         dict(status="ok",id=2,label="Delete")]
        found,_ = grounding.identify(self.agent,self.initial,"Copy",self.stop,Mock(),lambda _:True)
        self.assertIsNone(found)

    def test_report_visible_text_only_when_it_is_still_present(self):
        self.agent.predict = Mock(return_value='say "Review this change?"')
        initial = screen(1, ["Submit"], "Review this change?")
        self.host.snapshot.side_effect = [initial, initial, initial, screen(2, ["Submit"], "Different")]
        answer = self.agent.run("What is this asking?", self.stop, Mock(), preview=True)
        self.assertTrue(self.agent.verified)
        self.assertIn("Review this change?", answer)
        self.agent.run("What is this asking?", self.stop, Mock(), preview=True)
        self.assertFalse(self.agent.verified)
        self.host.act.assert_not_called()

    def test_no_image_for_protected_window(self):
        self.initial["protectedContent"] = True
        found,_ = grounding.identify(self.agent,self.initial,"Copy",self.stop,Mock(),lambda _:True)
        self.assertIsNone(found)
        self.host.request.assert_not_called()

"""Preview routing contracts. Browser fixture results do not establish live search."""
from queue import SimpleQueue
from threading import Event
import unittest
from unittest.mock import Mock, call

from skyfall.preview import Preview
from skyfall.capabilities import direct_operation
from skyfall import control_goals, transfer
from skyfall.ollama import ModelStop


class CompactChoices(unittest.TestCase):
    def test_ties_and_exclusions(self):
        from skyfall.field_plan import _resolve
        labels = ["a","b","c"]
        self.assertIsNone(_resolve("nearest", labels, [2,4,8], 3))
        self.assertIsNone(_resolve("only_above", labels, [2,4,8], 3))
        self.assertIsNone(_resolve("last_below", labels, [2,4,8], 2))
        self.assertEqual(_resolve("first_above", labels, [2,4,8], 4), "c")

    def test_refuse_unconfirmed_choices(self):
        from skyfall.field_plan import clauses, decide
        agent = Mock()
        for text in ("What's available?", "Do not choose one", "Select a format?"):
            self.assertEqual(decide(agent, clauses(text), "Type", ["Tea","Milk"]), (None,None))
        agent.chat.assert_not_called()
        agent.chat.return_value = '{"number":1,"decision":"5 cm"}'
        self.assertEqual(decide(agent, ["Choose the minimum"], "Length", ["5 cm","7 m"]), (None,None))
        for raw in ('{}', 'malformed', '{"number":true,"decision":"Tea"}', '{"number":1,"decision":"Water"}'):
            agent.chat.return_value = raw
            self.assertEqual(decide(agent, ["Pick a dairy product"], "Type", ["Tea","Milk"]), (None,None))

    def test_literal_binding_across_clauses(self):
        from skyfall.field_plan import decide
        agent = Mock()
        options = ["Large", "Medium", "Small"]
        self.assertEqual(decide(agent, ["Pick a fruit", "use medium size"], "Size", options), ("Medium",1))
        self.assertEqual(decide(agent, ["Pick Small","use Large"], "Size", options), (None,None))
        self.assertEqual(decide(agent, ["Pick anything but Small"], "Size", options), (None,None))
        agent.chat.assert_not_called()

    def test_blind_review_must_agree(self):
        from skyfall.field_plan import decide
        for index, expected in [("0",None), ("1",None), ("2","Maple"), ("true",None)]:
            agent = Mock()
            agent.chat.side_effect = ['{"number":2,"decision":"Maple"}', index]
            choice, _ = decide(agent, ["Use a boat","choose the tree"], "Symbol", ["Maple","Tulip"])
            self.assertEqual(choice, expected)
            second = agent.chat.call_args.args[1]
            self.assertNotIn("decision", second)
            self.assertNotIn("boat", second)

    def test_extreme_requires_agreement(self):
        from skyfall.field_plan import decide
        for order, expected in [("maximum","80 km"), ("minimum",None), ("neither",None)]:
            agent = Mock()
            agent.chat.side_effect = ['{"number":1,"decision":"80 km"}', '"'+order+'"']
            choice, _ = decide(agent, ["Pick the farthest"], "Distance", ["80 km","30 km"])
            self.assertEqual(choice, expected)
            self.assertNotIn("80", agent.chat.call_args.args[1])

    def test_inverted_bounds_veto_model_before_input(self):
        from skyfall.field_plan import decide
        agent = Mock()
        for goal, bad in [("Pick a weight under 9 kg", "15 kg"), ("Choose over 9 kg", "9 kg")]:
            agent.chat.return_value = '{"number":1,"decision":"' + bad + '"}'
            self.assertEqual(decide(agent, [goal], "Weight", ["7 kg","9 kg","15 kg"]), (None,None))

    def test_control_replaced_during_inference(self):
        from skyfall.choices import select_options
        agent = Mock()
        agent.chat.return_value = '{"number":1,"decision":"Tea"}'
        view = dict(status="ok", revision="a", hwnd=1, pid=2, elements=[
            dict(role="text", y=10, label="Drink"),
            dict(role="button", x=10, y=30, label="Tea", runtime="a", id=2),
            dict(role="button", x=10, y=60, label="Milk", runtime="b", id=3)])
        agent.desktop.snapshot.return_value = dict(view, elements=[
            view["elements"][0], dict(view["elements"][1], runtime="new"), view["elements"][2]])
        ok, reply, _ = select_options(agent, "Pick Tea", view, ModelStop(), 4, Mock(), Mock(), compact=True)
        self.assertFalse(ok)
        self.assertIn("form changed", reply)
        agent.desktop.act.assert_not_called()


class VisualHint(unittest.TestCase):
    def test_resident_vision_model_reused(self):
        from skyfall.grounding import visual_turn
        agent = Mock(tag="resident", router_digest="a"*64)
        agent.config = {"roles": {"roi_grounder": {"candidates":["resident"]},
                                  "reflex_router": {"keep_alive":"5m","num_ctx":8192}}}
        agent.client.models.return_value = {"resident": {"digest":agent.router_digest}}
        with visual_turn(agent) as request:
            self.assertEqual(request["model"], agent.tag)
        agent.client.call.assert_not_called()

    def test_zone_remap_and_rejection(self):
        from skyfall.grounding import refine
        host, stop = Mock(), Mock()
        host.request.return_value = dict(status="ok", image="crop", size=[1280,800],
                                         crop=[960,533,320,267])
        self.assertEqual(refine(host, "original", [999,999], lambda _: [500,500], stop), [875,833])
        host.request.assert_called_once_with("zone",revision="original",value="47")
        self.assertIsNone(refine(host, "original", [999,999], lambda _: [True,500], stop))
        host.request.return_value = dict(status="blocked")
        self.assertIsNone(refine(host, "stale", [0,0], self.fail, stop))

    def test_refined_button_still_requires_matching_id(self):
        from skyfall.core_loop import _visual_lookup
        for hit_id in (5,6):
            agent, host = Mock(), Mock()
            agent.config = {"roles":{"roi_grounder":{"small_grid_first":True}}}
            agent.chat.side_effect = ['{"x":500,"y":500}', '{"x":400,"y":200}']
            view = dict(revision="r", elements=[dict(id=5, role="button", label="Play")])
            host.request.side_effect = [dict(status="ok", image="whole", size=[800,600]),
                                        dict(status="blocked"),
                                        dict(status="ok", image="crop", size=[800,600], crop=[300,200,300,300]),
                                        dict(status="ok", id=hit_id, role="button", label="Play")]
            result, _, _ = _visual_lookup(agent, host, view, "Play", Mock(), Mock())
            self.assertEqual(bool(result), hit_id==5)
            self.assertEqual(host.request.call_args.kwargs["value"], "[525, 433]")

    def test_integer_coordinates_only(self):
        from skyfall.core_loop import _parse_xy
        for raw in ('{"x":true,"y":1}', '{"x":0.5,"y":5}', '{"x":1000,"y":0}',
                    '{"x":1,"y":1,"click":1}', 'Click here'):
            self.assertIsNone(_parse_xy(raw))

    def test_require_unique_live_button(self):
        from skyfall.core_loop import _visual_lookup
        button = dict(id=3, role="button", label="Play")
        for count, hit, allowed in [(1, button, True), (2, button, False),
                                    (1, {}, False), (1, dict(button, id=4), False)]:
            agent, host = Mock(), Mock()
            agent.chat.return_value = '{"x":40,"y":50}'
            host.request.side_effect = [dict(status="ok", image="fake"), dict(status="ok", **hit)]
            view = dict(revision="r", elements=[button] * count)
            result, _, _ = _visual_lookup(agent, host, view, "Play", Mock(), Mock())
            self.assertEqual(bool(result), allowed)
            self.assertEqual([c.args[0] for c in host.request.call_args_list], ["capture", "pointLabel"])


class ActionScope(unittest.TestCase):
    def setUp(self):
        from skyfall.authority import WindowScope
        self.host = Mock()
        self.view = dict(status="ok", hwnd=1, pid=2, revision="a",
                         elements=[dict(id=1, role="button", label="Close Calculator")])
        self.host.snapshot.return_value = self.view
        self.scope = WindowScope(self.host, ModelStop())
        self.scope.snapshot()

    def test_window_and_process_change_revoke_scope(self):
        from skyfall.authority import WindowScope
        for change in [dict(hwnd=9), dict(pid=7), dict(status="failed"), dict(protectedContent=True)]:
            scoped = WindowScope(self.host, ModelStop())
            self.host.snapshot.side_effect = [self.view, self.view | change, self.view]
            scoped.snapshot()
            with self.assertRaises(InterruptedError):
                scoped.snapshot()
            with self.assertRaises(InterruptedError):
                scoped.request("scroll", revision="a", value="down")
        self.host.request.assert_not_called()

    def test_no_generic_close_or_blind_input(self):
        from skyfall.authority import WindowScope
        for op, value in [("press",""), ("close","Calculator"), ("keys","ctrl+w"),
                          ("keys","alt+f4"), ("clickPoint",""), ("tabAction","close"),
                          ("typeFocused","63"), ("open","Calculator")]:
            scoped = WindowScope(self.host, ModelStop())
            scoped.snapshot()
            with self.assertRaises(InterruptedError):
                scoped.request(op, id="1", revision="a", value=value)
        self.host.request.assert_not_called()

    def test_stale_revision(self):
        with self.assertRaises(InterruptedError):
            self.scope.request("scroll", revision="old", value="up")

    def test_distress_preempts_wake_gate(self):
        from skyfall.activation import Conversation
        c = Conversation("Hey cursor")
        for text in ["Hey, no no no no no no no stop stop stop what are you doing?",
                     "Stop please!", "cancel now", "no no no"]:
            self.assertEqual(c.accept(text, True), "stop")
            self.assertFalse(c.active)
        self.assertIsNone(c.accept("Search for bus stop", False))

    def test_close_once_even_when_unverified(self):
        p = Preview(SimpleQueue(), general=True)
        p.agent.chat = Mock(side_effect=AssertionError("Unexpected fallback"))
        self.host.request.side_effect = [dict(status="ok", app="Google Chrome"), dict(status="blocked")]
        self.assertFalse(p.open(self.host, Event(), "Close the Chrome window.")[0])
        self.host.request.assert_called_with("close", revision="a", value="Google Chrome")
        self.assertEqual(self.host.request.call_count, 2)


class ResultTransfer(unittest.TestCase):
    def setUp(self):
        self.agent = Mock()
        self.host = self.agent.desktop
        self.host.request.return_value = dict(status="ok", hwnd=7)
        self.host.act.return_value = dict(status="ok", verified=True)
        self.source = dict(status="ok", hwnd=1, pid=2, revision="source",
                           elements=[dict(role="text", label="Display is 36")])
        self.destination = transfer.document(self.editor())

    def editor(self, value="", tab="original", revision="initial"):
        return dict(status="ok", hwnd=7, pid=9, revision=revision, elements=[
            dict(role="tabitem", label="Untitled, Unmodified", runtime=tab, state="selected"),
            dict(role="document", value=value, id=2, runtime="field")])

    def finish(self, *views):
        self.host.snapshot.side_effect = [self.source, *views]
        return transfer.finish(self.agent, self.source, "6*6", self.destination, ModelStop(), Mock())[0]

    def test_change_between_point_and_type(self):
        self.assertFalse(self.finish(self.editor(), self.editor(tab="other")))
        self.host.act.assert_not_called()

    def test_occupied_document(self):
        self.assertFalse(self.finish(self.editor("draft")))
        self.host.act.assert_not_called()

    def test_no_replay_if_readback_differs(self):
        self.assertFalse(self.finish(self.editor(), self.editor(), self.editor("3")))
        self.assertEqual(self.host.act.call_count, 1)

    def test_wrong_source(self):
        self.source["elements"][0]["label"] = "Display is 63"
        self.assertFalse(self.finish())
        self.host.request.assert_not_called()

    def test_stopped_during_pointer(self):
        from skyfall.ollama import ProbeError
        self.agent.point.side_effect = lambda field, job: job.stop()
        with self.assertRaises(ProbeError):
            self.finish(self.editor())
        self.host.act.assert_not_called()

    def test_verified_once(self):
        latest = self.editor(revision="fresh")
        self.assertTrue(self.finish(self.editor(), latest, self.editor("36")))
        self.host.act.assert_called_once_with(latest, "type", 2, "36")


class NativeStates(unittest.TestCase):
    def setUp(self):
        self.agent = Mock()
        self.agent.chat.return_value = '{"request":"set","0":"On","1":"Off"}'
        self.host = self.agent.desktop
        self.host.request.return_value = {"status": "dispatched"}

    def view(self, states="010", hwnd=5):
        return dict(status="ok", pid=8, hwnd=hwnd, revision=states, elements=[
            dict(id=i+1, runtime=str(i), role="checkbox", label=name,
                 state="On" if states[i]=="1" else "Off")
            for i, name in enumerate(("Alpha", "Beta", "Gamma"))])

    def execute(self, view=None):
        return control_goals.run(self.agent, "Check Alpha and uncheck Beta", view or self.view(),
                              ModelStop(), lambda _: None, 5)

    def test_ambiguous(self):
        screen = self.view()
        screen["elements"][2]["label"] = "Alpha"
        self.assertFalse(self.execute(screen)[0])
        self.agent.chat.assert_not_called()

    def test_explanation_is_not_permission(self):
        for goal in ("Explain how to turn on Alpha.", "Should I check Alpha?",
                     "Check Alpha if it is safe", "Check Alpha and erase the rest"):
            result = control_goals.run(self.agent, goal, self.view(), ModelStop(), None, 5)
            self.assertFalse(result[0])
        self.agent.chat.assert_not_called()
        self.host.request.assert_not_called()

    def test_window_changed(self):
        self.host.snapshot.return_value = self.view(hwnd=9)
        self.assertFalse(self.execute()[0])
        self.host.request.assert_not_called()

    def test_unrelated_change(self):
        self.host.snapshot.side_effect = [self.view(), self.view(), self.view("111")]
        self.assertFalse(self.execute()[0])
        self.assertEqual(self.host.request.call_count, 1)

    def test_already_satisfied(self):
        self.host.snapshot.return_value = self.view("100")
        self.assertTrue(self.execute(self.view("100"))[0])
        self.host.request.assert_not_called()

    def test_missing_field(self):
        self.agent.chat.return_value = '{"request":"set","0":"On"}'
        self.assertFalse(self.execute()[0])
        self.host.request.assert_not_called()

    def test_changed_during_motion(self):
        self.host.snapshot.side_effect = [self.view(), self.view("000")]
        self.assertFalse(self.execute()[0])
        self.host.request.assert_not_called()

    def test_partial_observation_rebinds_without_replay(self):
        partial = self.view()
        partial["elements"].pop()
        self.host.snapshot.side_effect = [partial, self.view(), self.view(), self.view("110"),
                                          self.view("110"), self.view("100")]
        self.assertTrue(self.execute()[0])
        self.assertEqual(self.host.request.call_count, 2)

    def test_inverted_proposal(self):
        self.agent.chat.return_value = '{"request":"set","0":"Off","1":"On"}'
        self.assertFalse(self.execute()[0])
        self.host.request.assert_not_called()

    def test_unclear_requires_explicit_clause(self):
        self.agent.chat.return_value = '{"request":"set","0":"On","1":"unclear"}'
        self.host.snapshot.return_value = self.view("100")
        self.assertTrue(self.execute(self.view("100"))[0])
        result = control_goals.run(self.agent, "Check Alpha and Beta", self.view(), ModelStop(), Mock(), 4)
        self.assertFalse(result[0])
        self.host.request.assert_not_called()

    def test_rebind_after_motion(self):
        moved = self.view()
        moved["elements"][0]["id"] = 8
        self.host.snapshot.side_effect = [self.view(), moved, self.view("110"), self.view("110"), self.view("100")]
        ok, _, trace = self.execute()
        self.assertTrue(ok and len(trace)==2 and all(row["verified"] for row in trace))
        self.assertEqual(self.host.request.call_args_list[0].kwargs["id"], "8")

    def test_unacknowledged_action(self):
        self.host.snapshot.return_value = self.view()
        self.host.request.return_value = {"status":"uncertain"}
        self.assertFalse(self.execute()[0])
        self.assertEqual(self.host.request.call_count, 1)


class SharedLoop(unittest.TestCase):
    def view(self, selected="North", role="tabitem"):
        return dict(status="ok", pid=8, hwnd=7, revision="r", browser=role=="tabitem", elements=[
            dict(role=role, id=i+1, runtime=name, label=name, tab=name,
                 state="selected" if name==selected else "not selected")
            for i,name in enumerate(("North","South"))])

    def test_tab_and_context(self):
        from skyfall.navigation import select_tab
        from skyfall.session import VerifiedContext
        agent = Mock()
        agent.chat.return_value = '"South"'
        after = self.view("South")
        agent.desktop.snapshot.side_effect = [self.view(), self.view(), after, after]
        agent.desktop.request.return_value = {"status":"ok"}
        ok, _, trace = select_tab(agent, "Switch to South", self.view(), ModelStop(), Mock())
        self.assertTrue(ok)
        agent.desktop.request.assert_called_once_with("tabAction", revision="r", id="2", app="", value="select")
        memory = VerifiedContext()
        memory.remember(after, trace)
        self.assertTrue(memory.consume(after))
        self.assertFalse(memory.consume(after))
        for changed in (self.view(), dict(after, pid=99), dict(after, protectedContent=True)):
            memory.remember(after, trace)
            self.assertFalse(memory.consume(changed))

    def test_mixed_controls(self):
        def screen(selected, state):
            view = self.view(selected, "radiobutton")
            view["elements"].append(dict(id=3, runtime="z", role="checkbox", label="Outline", state=state))
            return view
        agent = Mock()
        agent.chat.return_value = '{"request":"set","0":"selected","1":"On"}'
        before, mid, end = screen("North","Off"), screen("South","Off"), screen("South","On")
        agent.desktop.snapshot.side_effect = [before, before, mid, mid, end]
        agent.desktop.request.return_value = {"status":"dispatched"}
        ok, _, trace = control_goals.run(agent, "Choose South and check Outline", before, ModelStop(), Mock(), 3)
        self.assertTrue(ok)
        self.assertEqual([row["action"] for row in trace], ["select","setCheck"])


class Compound(unittest.TestCase):
    def setUp(self):
        self.session = Preview(SimpleQueue(), general=True)
        self.session.agent.chat = Mock(side_effect=AssertionError("unexpected inference"))
        self.host = Mock()
        self.host.snapshot.return_value = dict(status="ok", browser=True, hwnd=8,
                                                revision="test", elements=[])
        self.host.request.side_effect = self.request

    def request(self, op, **kw):
        if op == "resolve":
            if kw["value"].casefold() == "chrome":
                return dict(status="ok", app="Google Chrome")
            return dict(status="failed")
        if op == "open":
            self.assertEqual(kw["value"], "Google Chrome")
            return dict(status="ok", hwnd=8)
        if op == "refocus":
            return dict(status="ok")
        if op == "search":
            return dict(status="ok", verified=True)
        self.fail(op)

    def test_browser(self):
        ok, _ = self.session.open(self.host, Event(), "open chrome and search for youtube")
        self.assertTrue(ok)
        self.host.request.assert_called_with("search", revision="test", value="youtube")

    def test_wrong_window(self):
        self.host.snapshot.return_value["hwnd"] = 9
        ok, _ = self.session.open(self.host, Event(), "Open Chrome. Search for boats.")
        self.assertFalse(ok)
        self.assertNotIn("search", [c.args[0] for c in self.host.request.call_args_list])

    def page(self, address="www.youtube.com", tab="a"):
        return dict(status="ok", browser=True, hwnd=8, pid=4, revision="test", elements=[
            dict(role="edit", toolbar=True, value=address),
            dict(role="tabitem", state="selected", runtime=tab),
            dict(role="edit", content=True, label="Search", value="", id=12)])

    def test_page_search(self):
        for suffix in ("", " in YouTube"):
            self.host.snapshot.side_effect = [self.page(), self.page("www.youtube.com/results?search_query=chill+lo+fi+beats")]
            self.host.request.side_effect = [dict(status="ready", grant="once"), dict(status="dispatched")]
            ok, reply = self.session.open(self.host, Event(), "Search for chill lo fi beats" + suffix + ".")
            self.assertTrue(ok, reply)
            self.assertEqual(self.host.request.call_args_list, [
                call("pageSearch", id="12", value="chill lo fi beats", revision="test",
                     address="www.youtube.com", tab="a"), call("pageSubmit", value="once")])
            self.host.request.reset_mock()

    def test_loading_renderer_does_not_repeat_submission(self):
        self.host.snapshot.side_effect = [self.page(), self.page(tab=None),
                                          self.page("www.youtube.com/results?q=birds")]
        self.host.request.side_effect = [dict(status="ready", grant="once"), dict(status="dispatched")]
        self.assertTrue(self.session.open(self.host, Event(), "Search for birds.")[0])
        self.assertEqual(self.host.request.call_count, 2)

    def test_history_waits_for_toolbar_in_same_window(self):
        loading = dict(self.page(), browser=False)
        loading["elements"] = loading["elements"][1:]
        self.host.snapshot.side_effect = [self.page(), loading, self.page("example.org")]
        self.host.request.side_effect = [dict(status="dispatched")]
        self.assertTrue(self.session.open(self.host, Event(), "Go forward.")[0])
        self.host.request.assert_called_once()

    def test_history_stops_on_tab_switch(self):
        self.host.snapshot.side_effect = [self.page(), self.page("example.org", "b")]
        self.host.request.side_effect = [dict(status="dispatched")]
        self.assertFalse(self.session.open(self.host, Event(), "Please go back.")[0])
        self.host.request.assert_called_once_with("pageHistory", revision="test",
                                                 value="back", address="www.youtube.com", tab="a")

    def test_combined_search_is_not_one_query(self):
        ok, _ = self.session.open(self.host, Event(), "Search for a library and in it search for books.")
        self.assertFalse(ok)
        self.host.request.assert_not_called()

    def test_late_field_uses_new_revision(self):
        loading = self.page()
        loading["elements"].pop()
        ready = dict(self.page(), revision="ready")
        self.host.snapshot.side_effect = [loading, ready, self.page("www.youtube.com/results?q=birds")]
        self.host.request.side_effect = [dict(status="ready", grant="once"), dict(status="dispatched")]
        self.assertTrue(self.session.open(self.host, Event(), "Search for birds")[0])
        self.assertEqual(self.host.request.call_args_list, [
            call("pageSearch", revision="ready", id="12", value="birds", address="www.youtube.com", tab="a"),
            call("pageSubmit", value="once")])

    def test_missing_submit_grant(self):
        self.host.snapshot.return_value = self.page()
        self.host.request.side_effect = [dict(status="ready")]
        self.assertFalse(self.session.open(self.host, Event(), "Search for birds")[0])
        self.assertEqual(self.host.request.call_count, 1)

    def test_stop_after_fill_never_submits(self):
        ticket = Event()
        def cancel(op, **params):
            self.assertEqual(op, "pageSearch")
            ticket.set()
            return dict(status="ready", grant="once")
        self.host.snapshot.return_value = self.page()
        self.host.request.side_effect = cancel
        self.assertEqual(self.session.open(self.host, ticket, "Search for birds"), (False, "Stopped"))
        self.assertEqual(self.host.request.call_count, 1)

    def test_switch_while_waiting_for_field(self):
        loading = self.page()
        loading["elements"].pop()
        self.host.snapshot.side_effect = [loading, self.page(tab="b")]
        self.assertFalse(self.session.open(self.host, Event(), "Search for birds")[0])
        self.host.request.assert_not_called()

    def test_wrong_tab_no_retry(self):
        self.host.snapshot.side_effect = [self.page(), self.page("www.youtube.com/results?q=birds", "b")]
        self.host.request.side_effect = [dict(status="ready", grant="once"), dict(status="dispatched")]
        self.assertFalse(self.session.open(self.host, Event(), "Search for birds")[0])
        self.assertEqual(self.host.request.call_count, 2)

    def test_site_mismatch(self):
        self.host.snapshot.return_value = self.page("youtube.com.example.org")
        self.assertFalse(self.session.open(self.host, Event(), "Search for birds in YouTube")[0])
        self.host.request.assert_not_called()

    def test_link_evidence(self):
        from skyfall.page_context import link_arrived
        item = dict(link="https://www.youtube.com/")
        before = self.page("www.google.com/search?q=youtube")
        self.assertTrue(link_arrived(before, self.page(), item))
        self.assertFalse(link_arrived(before, self.page("youtube.com.example.org"), item))
        self.assertFalse(link_arrived(before, self.page(tab="other"), item))

    def links(self):
        page = self.page("www.google.com/search?q=youtube")
        for i,name in enumerate(("youtube.com","example.org")):
            page["elements"].append(dict(role="hyperlink",content=True,heading=True, label="Watch",
                x=50+i*100, y=50+i*60, width=70, height=34, runtime=name, link="https://"+name+"/",id=i+6))
        return page

    def test_first_link_to_named_site(self):
        self.host.snapshot.side_effect = [self.links(),self.links(),self.page()]
        self.host.request.side_effect = lambda op, **kw: dict(status="dispatched")
        ok, reply = self.session.open(self.host, Event(), "Click the first link to open YouTube.")
        self.assertTrue(ok,reply)
        self.host.request.assert_called_once_with("pageLink", revision="test",id="6",
            value="https://youtube.com/",address="www.google.com/search?q=youtube",tab="a")

    def test_planner_stops_on_tab_change(self):
        from skyfall.authority import WindowScope
        page = self.links()
        self.host.snapshot.side_effect = [page, self.page(tab="b")]
        self.host.request.side_effect = lambda op, **kw: dict(status="dispatched")
        scope = WindowScope(self.host, ModelStop())
        scope.snapshot()
        for _ in range(2):
            with self.assertRaises(InterruptedError):
                scope.act(page, "press", 6)
        self.assertEqual(self.host.request.call_count, 1)
        self.assertEqual(self.host.request.call_args.args, ("pageLink",))

    def test_wrong_first_link(self):
        page = self.links()
        page["elements"][-2]["link"] = "https://youtube.com.example.org/"
        self.host.snapshot.return_value = page
        self.assertFalse(self.session.open(self.host,Event(),"Click the first link to open YouTube.")[0])
        self.host.request.assert_not_called()

    def test_moving_link(self):
        moved = self.links()
        moved["elements"][-1]["x"] = 20
        self.host.snapshot.side_effect = [self.links(),moved]
        self.assertFalse(self.session.open(self.host, Event(),"Click the rightmost link named Watch.")[0])
        self.host.request.assert_not_called()

    def test_ambiguous_link(self):
        self.host.snapshot.return_value = self.links()
        self.assertFalse(self.session.open(self.host, Event(),"Click the link named Watch.")[0])
        self.host.request.assert_not_called()

    def test_link_no_retry(self):
        self.host.snapshot.side_effect = [self.links(), self.links(), self.page(tab="b")]
        self.host.request.side_effect = lambda op, **kw: dict(status="dispatched")
        self.assertFalse(self.session.open(self.host,Event(),"Click the first link.")[0])
        self.assertEqual(self.host.request.call_count,1)

    def test_stale_result(self):
        from skyfall.capabilities import Receipt
        for goal in ("Multiply that by 8.", "Copy this result and paste it in a new notepad."):
            self.session.agent.receipt = Receipt(1, 2, "63", float("inf"))
            self.assertFalse(self.session.open(self.host, Event(), goal)[0])
            self.host.request.assert_not_called()

    def test_offline_submission_does_not_claim_results_or_retry(self):
        self.host.request.side_effect = lambda op, **kw: (
            dict(status="ok", verified=True, offline=True) if op == "search" else self.request(op, **kw))
        ok, reply = self.session.open(self.host, Event(), "open chrome and search for gardens")
        self.assertFalse(ok)
        self.assertIn("offline", reply)
        self.assertEqual([c.args[0] for c in self.host.request.call_args_list].count("search"), 1)

    def test_protected(self):
        self.host.snapshot.return_value["protectedContent"] = True
        self.assertFalse(self.session.open(self.host, Event(), "Search for trees")[0])
        self.host.request.assert_not_called()

    def test_cancelled(self):
        event = Event()
        event.set()
        self.assertFalse(self.session.open(self.host, event, "Open Chrome and search for boats")[0])
        self.assertNotIn("open", [c.args[0] for c in self.host.request.call_args_list])

    def test_question(self):
        self.assertIsNone(direct_operation("How do I multiply 4 by 5?"))
        self.assertIsNone(direct_operation("Multiply 9 by 7 and save it"))

    def test_deferred_action_is_bound_and_consumed_once(self):
        ticket = Event()
        self.assertTrue(self.session.defer(ticket, "Search for maps"))
        self.session.last_launch = (ticket, 7)
        follow = self.session.take_followup(ticket, True)
        self.assertFalse(self.session.open(self.host, Event(), follow)[0])
        self.host.request.assert_not_called()
        self.assertIsNone(self.session.take_followup(ticket, True))

    def test_deferred_action_discarded_on_failure_or_stop(self):
        for stopped in (False, True):
            ticket = Event()
            self.session.last_launch = (ticket, 8)
            self.assertTrue(self.session.defer(ticket, "Multiply 8 by 3"))
            if stopped:
                ticket.set()
            self.assertIsNone(self.session.take_followup(ticket, stopped))

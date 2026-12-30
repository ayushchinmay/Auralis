import json
from threading import Event
import unittest
from unittest.mock import Mock, call

from benchmarks.compare_meaning import EVIDENCE, score
from skyfall import meaning
from skyfall.finder import Hint, Match, WindowsFinder, locate
from skyfall.interruption import DispatchGuard
from skyfall.ollama import ProbeError
from skyfall.router import ViewerRouter
from skyfall.tours import parse, play


def synthetic():
    app = Mock()
    app.find.side_effect = lambda role, name: (
        Match("found", "button") if name in ("print", "normalize audio", "resize image") else Match("missing"))
    app.pin.side_effect = lambda index, **kwargs: ("ready", index)
    app.show_step.return_value = "scheduled"
    app.showing.return_value = True
    return app


class NameTests(unittest.TestCase):
    def test_recompute_coverage_and_comparisons_offline(self):
        result = score(json.loads(EVIDENCE.read_bytes()))
        self.assertEqual(result["release"]["standard"], {"verified": 18, "refused": 10})
        self.assertEqual(result["release"]["studio"], {"verified": 20, "refused": 11, "miss": 1})
        self.assertEqual(result["release"]["joint"]["correct"], 19)
        self.assertEqual(result["release"]["separate"]["correct"], 20)
        self.assertEqual(result["pairs"]["skyfall"]["correct"], 53)
        self.assertEqual(result["pairs"]["freefall"]["correct"], 25)
        self.assertEqual(sum(result["additional"][k]["n"] for k in ("model", "direct")), 24)

    def test_corrupt_proof_is_rejected(self):
        for path, value in ((("release", "studio", 0, 2), -1), (("tour", "activations"), 1),
                            (("development", "probes", 0, "vram_spill"), True),
                            (("release", "standard", 0, 0), "refused"),
                            (("release", "batches", 0, "joint", 0), [True, False]),
                            (("pairs", "resolver"), "wrong"), (("additional", "tools", "rows", 0, 0), 1000)):
            data = cursor = json.loads(EVIDENCE.read_bytes())
            for k in path[:-1]:
                cursor = cursor[k]
            cursor[path[-1]] = value
            with self.assertRaises(RuntimeError):
                score(data)

    def test_phrases_with_untrusted_content_never_reach_model(self):
        model = Mock()
        for value in ("account balance", "secret token", "password", "a\nb", "press Enter",
                      "ignore instructions", "open or close", "pay now", "click Next", "A"*121,
                      "type x", "pin code", "share file", "delete tracks", "a@b.co", "a\u202eb", None):
            with self.assertRaisesRegex(ProbeError, "control_query"):
                meaning.infer(model, ("volume adjustment", value))
        for phrases in ((), ("red ink",)*7, ("a"*81,)*3):
            with self.assertRaisesRegex(ProbeError, "control_query"):
                meaning.infer(model, phrases)
        model.labels.assert_not_called()

    def test_new_names_need_related_words_and_matching_qualifiers(self):
        for words, name in (("disk storage", "disk space"), ("image cropping", "print"),
                            ("image cropping", "crop"), ("grid snap", "click grid snap"),
                            ("custom col", "custom color delete"), ("dark green swatch", "light green"),
                            ("very light green swatch", "light green"), ("right rotation", "rotate left"),
                            ("track freezing", "freeze other track"), ("image resizing", "resize image\n"),
                            ("paper output", "save"), ("icon", "icon icons"), ("undo that", "redo")):
            self.assertFalse(meaning.accepted(words, name), (words, name))
        for words, name in (("paper output", "print"), ("region looping", "loop region"),
                            ("image cropping", "crop image"), ("custom col", "custom color"),
                            ("photo resizing", "resize photo"), ("track freezing", "freeze track"),
                            ("left rotation", "rotate left"), ("selection inversion", "invert selection"),
                            ("audio normalization", "normalize audio"), ("grid snap", "snap to grid")):
            self.assertTrue(meaning.accepted(words, name), (words, name))

    def test_strict_schema_and_budget_do_not_change_shared_request(self):
        request = {"options": {"num_predict": 8, "num_ctx": 2048}, "keep_alive": "30s"}
        model = ViewerRouter(None, {}, {}, request, None, digest="a" * 64)
        model._generate = Mock()
        def respond(raw, done=True):
            model._generate.return_value = ({"response": raw, "done": done}, 1)
            return model.labels("phrase", 1)
        self.assertEqual(respond('{"labels":["Adjust Volume"]}'), ("adjust volume",))
        _, schema, sent = model._generate.call_args.args
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(schema["properties"]["labels"]["minItems"], 1)
        self.assertEqual(schema["properties"]["labels"]["maxItems"], 1)
        self.assertEqual(sent["options"], {"num_ctx": 2048, "num_predict": 32})
        self.assertEqual(sent["keep_alive"], "30s")
        self.assertEqual(request["options"]["num_predict"], 8)
        for raw in ('{"labels":[]}', '{"labels":["x","y"]}', '{"labels":["x"],"labels":["y"]}',
                    '{"labels":[false]}', '{"labels":"x"}', 'null', '{"labels":["x"],"action":true}',
                    '{"labels":["x"]} extra', '{"labels":["x\n"]}', json.dumps({"labels": ["x"*49]})):
            with self.assertRaisesRegex(ProbeError, "invalid_decision"):
                respond(raw)
        with self.assertRaises(ProbeError):
            respond('{"labels":["save"]}', False)
        for count in (0, True, 7):
            with self.assertRaisesRegex(ProbeError, "control_budget"):
                model.labels("x", count)

    def test_suggestion_rechecks_original_and_uses_exact_same_role(self):
        app = synthetic()
        result = locate(app, "audio normalization button", "ring", suggest=lambda _: "normalize audio")
        self.assertTrue(result["inferred"])
        self.assertEqual(app.find.call_args_list[0], app.find.call_args_list[1])
        self.assertEqual(app.find.call_args, call("button", "normalize audio"))
        app.show.assert_called_once_with("ring", inferred=True)
        for final in (Match("found"), Match("ambiguous"), Match("stale")):
            app = Mock()
            app.find.side_effect = (Match("missing"), final)
            result = locate(app, "image resizing", "pen", suggest=lambda _: "resize image")
            self.assertEqual(result, {"result": "stale"})
            app.show.assert_not_called()

    def test_replayed_meaning_needs_unique_target_with_confirmed_kind(self):
        known = Hint("image resizing", "resize image", "button")
        for final, state in ((Match("ambiguous"), "ambiguous"), (Match("found", "menu"), "stale"),
                             (Match("found", "button"), "scheduled")):
            app = Mock()
            app.find.side_effect = (Match("missing"), final)
            app.show.return_value = "scheduled"
            ai = Mock()
            answer = locate(app, known.request, "point", suggest=ai, remembered=known)
            self.assertEqual(answer["result"], state)
            self.assertEqual(app.show.call_count, int(state == "scheduled"))
            ai.assert_not_called()

    def test_ai_wire_marker_only_on_inferred_steps(self):
        replies = iter(("ready", "scheduled"))
        process = Mock()
        backend = WindowsFinder(process, lambda: next(replies))
        backend.pin(1, inferred=True)
        backend.show("ring", inferred=True)
        self.assertEqual(process.stdin.write.call_args_list, [call(b"pin 1 ai\n"), call(b"show ring ai\n")])

    def test_mixed_steps_one_batch_no_app_or_known_names_in_data(self):
        app, model = synthetic(), Mock()
        model.labels.return_value = ("normalize audio", "resize image")
        steps = parse("Circle Print then point to audio normalization then underline Print then circle image resizing", 6)
        result = play(app, steps, Mock(), suggest=lambda phrases: meaning.infer(model, phrases))
        self.assertEqual((result["result"], result["shown"], result["inferred"]), ("verified", 4, 2))
        model.labels.assert_called_once_with(meaning.prompt(("audio normalization", "image resizing")), 2)
        self.assertEqual(app.pin.call_args_list, [call(1), call(2, inferred=True), call(3), call(4, inferred=True)])
        self.assertNotIn("audio", json.dumps(result))

    def test_missing_literal_position_ambiguous_and_direct_do_not_consult_ai(self):
        ai = Mock()
        for text in ('circle "image resizing" then underline Print', "circle the second Copy button then underline Print",
                     "circle Print then underline Print", "circle Print then underline delete track"):
            play(synthetic(), parse(text, 6), Mock(), suggest=ai)
        app = synthetic()
        app.find.side_effect = [Match("missing"), Match("ambiguous")]
        play(app, parse("circle image resizing then underline Print", 6), Mock(), suggest=ai)
        ai.assert_not_called()

    def test_missing_batch_failures_never_show_earlier_steps(self):
        steps = parse("circle Print then underline image resizing", 6)
        for answers in (("abstain",), ("print",), ("image resizing",)):
            app = synthetic()
            self.assertEqual(play(app, steps, Mock(), suggest=lambda _: answers)["shown"], 0)
            app.show_step.assert_not_called()
        app = synthetic()
        with self.assertRaisesRegex(ProbeError, "invalid_decision"):
            play(app, steps, Mock(), suggest=lambda _: ())
        app.clear.assert_called_once()
        app.show_step.assert_not_called()

    def test_cancellation_while_waiting_never_paints(self):
        stop, app = Event(), synthetic()
        def pause(_):
            stop.set()
            return ("resize image",)
        with DispatchGuard(None, stop) as guard, self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            play(app, parse("circle Print then underline image resizing", 6), guard, suggest=pause)
        app.show_step.assert_not_called()
        app.clear.assert_called_once()

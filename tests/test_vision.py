from base64 import b64encode
from contextlib import nullcontext
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import Mock, patch

from skyfall.audit import Run, packet, timings
from skyfall.config import load_config, validate_config
from skyfall.finder import Match, WindowsFinder
from skyfall.ollama import ProbeError
from skyfall.probe import MIB
from skyfall.session import Session
from skyfall.vision import Crop, Grid, decode_point, ground, vision_candidates
from tests.test_probes import CONFIG, FakeOllama


class LocalVision(FakeOllama):
    response = '{"count":1,"x":500,"y":500}'

    def call(self, endpoint, body=None):
        result = super().call(endpoint, body)
        if endpoint == "generate" and body.get("images") == ["private-pixels"]:
            result["response"] = self.response
        return result

    def crop_calls(self):
        return [body for endpoint, body in self.calls if endpoint == "generate"
                and body.get("images") == ["private-pixels"]]


class VisionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.run = Run(Path(temp.name))
        self.config = load_config(CONFIG)
        self.model = LocalVision(self.config)
        self.session = Session(self.config, self.run)
        self.addCleanup(self.session.close)
        self.finder = WindowsFinder(Mock(), Mock())
        self.finder.find = Mock(return_value=Match("missing"))
        self.finder.clear = Mock()
        self.crop = Crop(120, 80, "private-pixels")
        self.finder.capture = Mock(return_value=self.crop)
        self.finder.ocr = Mock(return_value=("missing", None, None))
        self.finder.mark = Mock(return_value="scheduled")
        self.session.finding = True
        self.session.backend = self.finder
        self.session.pid = 17

    def review(self):
        self.session.preview("underline Workshop", False)
        return self.session.capture_crop(self.session.fallback_request)

    def test_only_eligible_misses_may_offer_a_crop(self):
        for key in ("Ctrl+P", "password", "Save then Print", "123456", "key@site", "Token"):
            self.session.preview(key, False)
            self.assertIsNone(self.session.fallback_request)
        for state in ("ambiguous", "stale"):
            self.finder.find.return_value = Match(state)
            self.session.preview("Profile", False)
            self.assertIsNone(self.session.fallback_request)
        with self.assertRaisesRegex(ProbeError, "crop_stale"):
            self.session.capture_crop(None)
        self.finder.capture.assert_not_called()

    def test_discard_reconnect_and_modified_ticket(self):
        for action in (self.session.discard, lambda: self.session.preview("else", False), self.session.disconnect):
            self.session.preview("Workshop", False)
            old = self.session.fallback_request
            action()
            with self.assertRaisesRegex(ProbeError, "crop_stale"):
                self.session.capture_crop(old)
        self.finder.capture.assert_not_called()

    def test_review_cannot_be_replaced_replayed_or_implied(self):
        for approve in (False, 1, True):
            current = self.review()
            review = replace(current) if approve is True else current
            with self.assertRaisesRegex(ProbeError, "crop_stale"):
                self.session.analyze_crop(review, approved=approve)
            with self.assertRaisesRegex(ProbeError, "crop_stale"):
                self.session.analyze_crop(current, approved=True)
        current = self.review()
        with patch("skyfall.session.time.monotonic", return_value=current.expires):
            with self.assertRaisesRegex(ProbeError, "crop_stale"):
                self.session.analyze_crop(current, approved=True)
        self.finder.ocr.assert_not_called()
        self.finder.mark.assert_not_called()

    def test_ocr_priority_and_ambiguity(self):
        with patch("skyfall.session.panel_client") as client:
            for state, allow in (("missing", False), ("unavailable", False), ("ambiguous", True)):
                self.finder.ocr.return_value = state, None, None
                result = self.session.analyze_crop(self.review(), approved=True, ai=allow)
                self.assertEqual(result, {"result": state, "source": "ocr"})
            self.finder.mark.assert_not_called()
            self.finder.ocr.return_value = "found", (15, 33), None
            self.session.analyze_crop(self.review(), approved=True, ai=True)
            self.finder.mark.assert_called_once_with("pen", (15, 33))
            client.assert_not_called()
            self.assertIsNone(self.session.pending)

    def test_model_released_before_mark_and_no_content_in_packet(self):
        def mark(tool, point):
            self.assertFalse(self.model.running)
            self.assertEqual((tool, point), ("pen", (60, 40)))
            return "scheduled"
        self.finder.mark.side_effect = mark
        with patch("skyfall.session.panel_client", return_value=nullcontext(self.model)):
            result = self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.assertEqual(result, {"result": "scheduled", "source": "vision"})
        calls = self.model.crop_calls()
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["options"]["num_ctx"], 2048)
        self.assertEqual(calls[0]["keep_alive"], "15s")
        probe, = [e for e in self.run.events if e["event"] == "probe"]
        self.assertIs(probe["evicted"], True)
        self.assertGreaterEqual(probe["eviction_ms"], 0)
        self.assertIsNone(self.session.pending)
        text = packet(self.run.events) + (self.run.directory / "run.jsonl").read_text()
        for item in ("private-pixels", "workshop", "No desktop pixels captured"):
            self.assertNotIn(item, text)

    def ready_router(self):
        client = patch("skyfall.session.panel_client", side_effect=lambda *a, **k: nullcontext(self.model))
        client.start()
        self.addCleanup(client.stop)
        policy = self.config["roles"]["roi_grounder"]
        # The first vision tag is missing. The second one is this session's
        # resident multimodal router, also selected by the shipped policy.
        self.model.tags.remove(policy["candidates"][0])
        self.session._infer(lambda router: None)
        self.model.calls.clear()
        return self.session.router.row["candidate"]

    def generations(self):
        return [body for op, body in self.model.calls if op == "generate"]

    def test_owned_router_probes_vision_in_place_then_unloads_before_mark(self):
        tag = self.ready_router()
        def mark(tool, point):
            self.assertFalse(self.model.running)
            self.assertIsNone(self.session.router)
            self.assertIsNone(self.session.release_at)
            return "scheduled"
        self.finder.mark.side_effect = mark
        result = self.session.analyze_crop(self.review(), approved=True, ai=True, cancelled=Event())
        self.assertEqual(result, {"result": "scheduled", "source": "vision"})
        smoke, crop, release = self.generations()
        self.assertNotEqual(smoke["images"], crop["images"])
        self.assertEqual(crop["images"], ["private-pixels"])
        self.assertEqual(release["keep_alive"], 0)
        for req in (smoke, crop):
            self.assertEqual((req["model"], req["keep_alive"], req["options"]["num_ctx"]), (tag, "15s", 2048))
        first, second = [e for e in self.run.events if e["event"] == "probe"]
        self.assertNotIn("evicted", first)
        self.assertTrue(second["resident_router"] and second["evicted"] and second["schema_ok"])
        self.assertEqual((second["selected_model"], second["rank"], second["cold_ms"]), (tag, 2, None))
        for key in ("load_ms", "probe_ms", "eviction_ms"):
            self.assertGreaterEqual(second[key], 0)
        report = packet(self.run.events)
        self.assertIn("resident router", report)
        self.assertIn("synthetic crop — 1", report)
        for value in (tag, "private-pixels", "workshop"):
            self.assertNotIn(value, report.lower())

    def test_router_is_untouched_until_a_real_approved_ocr_miss(self):
        tag = self.ready_router()
        with self.assertRaisesRegex(ProbeError, "crop_stale"):
            self.session.analyze_crop(self.review(), ai=True)
        self.session.analyze_crop(self.review(), approved=True, ai=False)
        for state in ("ambiguous", "found"):
            self.finder.ocr.return_value = state, (18, 19) if state == "found" else None, None
            self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.assertEqual(set(self.model.running), {tag})
        self.assertEqual(self.generations(), [])

    def test_vision_rank_or_context_change_requires_eviction_before_cold_load(self):
        tag = self.ready_router()
        policy = self.config["roles"]["roi_grounder"]
        policy["num_ctx"] = 4096
        self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.assertEqual([r["keep_alive"] for r in self.generations()], [0, "15s", "15s", "15s", 0])
        self.assertEqual(self.model.crop_calls()[0]["options"]["num_ctx"], 4096)
        self.assertFalse(self.model.running)
        policy["num_ctx"] = 2048
        self.session._infer(lambda router: None)
        self.model.calls.clear()
        first = policy["candidates"][0]
        self.model.tags.add(first)
        self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.assertEqual([r["model"] for r in self.generations()], [tag, first, first, first, first])
        self.assertFalse(self.model.running)

    def test_failed_warm_image_probe_is_evicted_before_another_candidate(self):
        tag = self.ready_router()
        self.model.bad_json.add(tag)
        self.session.analyze_crop(self.review(), approved=True, ai=True)
        failed, release, *others = self.generations()
        self.assertEqual(failed["model"], tag)
        self.assertEqual(release["keep_alive"], 0)
        self.assertTrue(all(r["model"] != tag for r in others))
        self.assertEqual(len(self.model.crop_calls()), 1)
        denied, accepted = [e for e in self.run.events if e.get("role") == "roi_grounder" and e.get("evicted")]
        self.assertEqual(denied["status"], "schema_failed")
        self.assertNotIn("resident_router", accepted)

    def test_warm_vision_checks_the_current_headroom_for_prior_peaks(self):
        tag = self.ready_router()
        router = self.session.router
        self.session.footprints.observe(self.model, dict(router.row, role="roi_grounder",
                                        resident_bytes=4200*MIB, vram_bytes=4200*MIB), router.digest)
        # 3 GB already loaded, 1.3 GB free. The peak would eat into our reserve.
        self.model.read_free_vram = lambda: 1300*MIB
        self.model.tags = {tag}
        with self.assertRaisesRegex(ProbeError, "no_vision"):
            self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.assertEqual([req["keep_alive"] for req in self.generations()], [0])
        denied, = [e for e in self.run.events if e.get("resident_router")]
        self.assertEqual(denied["status"], "vram_budget")
        self.assertTrue(denied["evicted"])
        self.finder.mark.assert_not_called()

    def test_router_spill_during_vision_smoke_prevents_pixels(self):
        tag = self.ready_router()
        self.model.tags = {tag}
        self.model.spill.add(tag)
        with self.assertRaisesRegex(ProbeError, "no_vision"):
            self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.assertFalse(self.model.crop_calls())
        self.assertFalse(self.model.running)
        denied, = [e for e in self.run.events if e.get("resident_router")]
        self.assertTrue(denied["evicted"] and denied["vram_spill"])
        self.assertEqual(denied["status"], "spill")

    def test_expired_router_takes_the_cold_path(self):
        self.ready_router()
        self.session.release_at = 0
        self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.assertEqual([r["keep_alive"] for r in self.generations()], [0, "15s", "15s", "15s", 0])
        self.assertFalse(any(e.get("resident_router") for e in self.run.events))

    def test_malformed_warm_prediction_is_not_replayed_on_another_candidate(self):
        self.ready_router()
        self.model.response = '{"count":1,"x":10,"y":15,"click":true}'
        with self.assertRaisesRegex(ProbeError, "invalid_decision"):
            self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.assertEqual(len(self.model.crop_calls()), 1)
        self.assertFalse(self.model.running)
        self.finder.mark.assert_not_called()

    def test_altered_resident_identity_is_not_used_or_evicted(self):
        tag = self.ready_router()
        self.model.running[tag]["digest"] = "c" * 64
        with self.assertRaisesRegex(ProbeError, "eviction_failed"):
            self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.assertEqual(self.generations(), [])
        self.assertIn(tag, self.model.running)
        self.assertTrue(self.session.models.failed.is_set())
        self.finder.mark.assert_not_called()
        self.session.models.failed.clear()  # Dispose the fixture session.

    def test_cancel_during_warm_image_probe_never_shares_the_crop(self):
        self.ready_router()
        stop = Event()
        original = self.model.call
        def interrupt(endpoint, body=None):
            result = original(endpoint, body)
            if endpoint == "generate" and body.get("images"):
                stop.set()
            return result
        self.model.call = interrupt
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            self.session.analyze_crop(self.review(), approved=True, ai=True, cancelled=stop)
        self.session.models.join()
        self.assertFalse(self.model.running)
        self.assertFalse(self.model.crop_calls())
        self.finder.mark.assert_not_called()

    def test_failed_warm_release_suppresses_result_and_never_retries(self):
        self.ready_router()
        self.model.settings["eviction_timeout_s"] = 0
        self.model.stuck = True
        with self.assertRaisesRegex(ProbeError, "eviction_failed"):
            self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.assertEqual(len(self.model.crop_calls()), 1)
        self.finder.mark.assert_not_called()
        self.assertFalse(any(e["event"] == "roi" for e in self.run.events))
        failed = self.run.events[-1]
        self.assertIs(failed["evicted"], False)
        self.assertEqual(failed["status"], "eviction_failed")
        self.assertTrue(self.session.models.failed.is_set())
        self.session.models.failed.clear()

    def test_grid_transcription_is_not_available_after_a_failed_unload(self):
        self.model.settings["eviction_timeout_s"] = 0
        self.model.stuck = True
        self.model.response = '{"labels":["Workshop","Back"]}'
        grid = Grid.parse("2 20,25 75,25", self.crop)
        readings = []
        with self.assertRaisesRegex(ProbeError, "eviction_failed"):
            ground(self.model, self.config, self.run, self.review(), None, grid, readings=readings)
        self.assertEqual(len(self.model.crop_calls()), 1)
        self.assertEqual(readings, [])

    def test_vision_peak_skips_oversized_reload_before_sharing_a_new_crop(self):
        first, second = self.config["roles"]["roi_grounder"]["candidates"][:2]
        original = self.model.call

        def grow(endpoint, body=None):
            result = original(endpoint, body)
            if endpoint == "generate" and body.get("images") == ["private-pixels"] and body["model"] == first:
                self.model.running[first].update(size=4500*MIB, size_vram=4500*MIB)
            return result

        self.model.call = grow
        with patch("skyfall.session.panel_client", return_value=nullcontext(self.model)):
            self.model.free_vram = 5400*MIB
            self.session.analyze_crop(self.review(), approved=True, ai=True)
            self.assertEqual([c["model"] for c in self.model.crop_calls()], [first])
            self.assertFalse(self.model.running)
            self.model.calls.clear()
            self.model.free_vram = 4100*MIB
            self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.assertEqual([c["model"] for c in self.model.crop_calls()], [second])
        self.assertFalse(any(b["model"] == first for op, b in self.model.calls if op == "generate"))
        self.assertFalse(self.model.running)
        rejected, accepted = [e for e in self.run.events if e["event"] == "probe"][-2:]
        self.assertEqual(rejected["status"], "vram_budget")
        self.assertEqual(rejected["prior_resident_bytes"], 4500*MIB)
        self.assertTrue(accepted["evicted"])

    def test_retag_before_crop_blocks_image_and_preserves_replacement(self):
        original = self.model.call
        def change(endpoint, body=None):
            result = original(endpoint, body)
            if endpoint == "ps" and sum(op == "generate" for op, _ in self.model.calls) == 2:
                self.model.digest = "b"*64
            return result
        with patch.object(self.model, "call", side_effect=change):
            with self.assertRaisesRegex(ProbeError, "eviction_failed"):
                ground(self.model, self.config, self.run, self.review(), None)
        self.assertFalse(self.model.crop_calls())
        self.assertTrue(self.model.running)
        self.assertFalse(any(op == "generate" and not b["keep_alive"] for op, b in self.model.calls))
        self.finder.mark.assert_not_called()

    def test_busy_spill_and_expired_review_send_no_data(self):
        review = self.review()
        self.model.running["other"] = {"name": "other"}
        with self.assertRaisesRegex(ProbeError, "daemon_busy"):
            ground(self.model, self.config, self.run, review, None)
        self.assertIn("other", self.model.running)
        self.model.running.clear()
        self.model.spill.update(self.model.tags)
        with self.assertRaisesRegex(ProbeError, "no_vision"):
            ground(self.model, self.config, self.run, review, None)
        self.model.spill.clear()
        with self.assertRaisesRegex(ProbeError, "crop_stale"):
            ground(self.model, self.config, self.run, replace(review, expires=0), None)
        self.assertFalse(self.model.crop_calls())
        self.assertFalse(self.model.running)

    def test_cancellation_and_unload_failure_suppress_hint(self):
        stop = Event()
        real = self.model.call
        def cancel(endpoint, request=None):
            result = real(endpoint, request)
            if self.model.crop_calls():
                stop.set()
            return result
        with (patch("skyfall.session.panel_client", return_value=nullcontext(self.model)),
              patch.object(self.model, "call", side_effect=cancel)):
            with self.assertRaisesRegex(ProbeError, "control_cancelled"):
                self.session.analyze_crop(self.review(), approved=True, ai=True, cancelled=stop)
            self.session.models.join()
        self.assertFalse(self.model.running)
        self.model.settings["eviction_timeout_s"] = 0
        self.model.stuck = True
        with patch("skyfall.session.panel_client", return_value=nullcontext(self.model)):
            with self.assertRaisesRegex(ProbeError, "eviction_failed"):
                self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.finder.mark.assert_not_called()
        cancelled, failed = [e for e in self.run.events if e["event"] == "probe"]
        self.assertIs(cancelled["evicted"], True)
        self.assertIs(failed["evicted"], False)
        self.assertEqual(failed["status"], "eviction_failed")
        self.assertNotIn("eviction_ms", failed)

    def test_reject_malformed_answers_without_retrying_the_image(self):
        for response in ('{"count":1,"x":true,"y":2}', '{"count":1,"x":9.9,"y":2}',
                         '{"count":1,"x":1,"x":5,"y":2}', '{"count":1,"x":1001,"y":0}',
                         '{"count":1,"x":33,"y":4,"action":"click"}', '[]'):
            self.model.response = response
            self.model.calls.clear()
            with self.assertRaisesRegex(ProbeError, "invalid_decision"):
                ground(self.model, self.config, self.run, self.review(), None)
            self.assertEqual(len(self.model.crop_calls()), 1)
            self.assertFalse(self.model.running)
        for count in (0, 2):
            result = json.dumps(dict(count=count, x=100, y=100))
            self.assertIsNone(decode_point(dict(response=result, done=True), self.crop))

    def test_grid_checks_shape_and_uses_only_exact_unique_labels(self):
        grid = Grid.parse("2 20,25 75,25 20,55 75,55", self.crop)
        for bad in ("3 20,25 75,25", "2 25,12 25,12", "1 10,25 10,93", "1 75,55 75,25"):
            with self.assertRaises(ProbeError):
                Grid.parse(bad, self.crop)
        self.assertEqual(grid.resolve({"labels": ["Print", "Cancel", "Open", "Zoom"]}, "OPEN"), (20, 55))
        for text in ("Open", ""):
            self.assertIsNone(grid.resolve({"labels": [text, "Cancel", "Open", "Zoom"]}, "Open"))
        with self.assertRaises(ProbeError):
            grid.resolve({"labels": ["Print"]}, "Print")

    def test_wrapped_toolbar_preserves_native_centers_and_bounds(self):
        fields = "rows 12,15 55,15 99,15 30,40 85,40 58,65"
        grid = Grid.parse(fields, self.crop)
        prompt, schema = grid.prompt()
        self.assertIn("3, 2, 1", prompt)
        self.assertNotIn("85,40", prompt)
        self.assertEqual(schema["properties"]["labels"]["minItems"], 6)
        labels = ["Load", "Save As", "Mute", "Mute Track", "Print", "Print Preview"]
        self.assertEqual(grid.resolve({"labels": labels}, "Mute Track"), (30, 40))
        self.assertIsNone(grid.resolve({"labels": labels}, "Preview"))
        for other in ("Mute", ""):
            self.assertIsNone(grid.resolve({"labels": labels[:-1]+[other]}, "Mute"))
        for bad in ("rows 4,10 4,10", "rows 4,10 4,20", "rows 4,20 8,10",
                    "rows 4,10 3,10 8,20", "rows 4,10 120,20", "rows 4,10 10,80",
                    "rows " + " ".join(f"{i},{i}" for i in range(17))):
            with self.assertRaises(ProbeError, msg=bad):
                Grid.parse(bad, self.crop)

    def test_wrapped_model_selects_only_a_verified_center(self):
        self.model.response = '{"labels":["Search","Workshop","Back"]}'
        grid = Grid.parse("rows 20,25 75,25 50,55", self.crop)
        self.finder.ocr.return_value = "missing", None, grid
        with patch("skyfall.session.panel_client", return_value=nullcontext(self.model)):
            result = self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.assertEqual(result, {"result": "scheduled", "source": "vision"})
        self.finder.mark.assert_called_once_with("pen", (75, 25))
        self.assertFalse(self.model.running)
        self.assertIsNone(self.session.pending)

    def seed_reading(self):
        self.model.response = '{"labels":["Search","Workshop","Back","Back"]}'
        self.grid = Grid.parse("2 20,25 75,25 20,55 75,55", self.crop)
        self.finder.ocr.return_value = "missing", None, self.grid
        with patch("skyfall.session.panel_client", return_value=nullcontext(self.model)):
            result = self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.assertEqual(result["source"], "vision")
        self.assertFalse(self.model.running)
        self.assertIsNotNone(self.session.grid_reading)
        self.finder.mark.reset_mock()

    def test_reuse_other_label_after_fresh_ocr_and_review(self):
        self.seed_reading()
        reading = self.session.grid_reading
        with patch("skyfall.session.panel_client") as client:
            for label, expected in (("Back", "abstain"), ("Missing", "abstain"), ("Search", "scheduled")):
                self.session.preview("circle the " + label + " button", False)
                review = self.session.capture_crop(self.session.fallback_request)
                result = self.session.analyze_crop(review, approved=True, ai=True)
                self.assertEqual(result, {"source": "reused", "result": expected})
                self.assertIs(reading, self.session.grid_reading)
                with self.assertRaisesRegex(ProbeError, "crop_stale"):
                    self.session.analyze_crop(review, approved=True, ai=True)
            client.assert_not_called()
        self.assertEqual(self.finder.ocr.call_count, 4)
        self.finder.mark.assert_called_once_with("ring", (20, 25))
        self.assertIsNone(self.session.pending)
        self.assertEqual(len(self.model.crop_calls()), 1)
        log = (self.run.directory / "run.jsonl").read_text() + packet(self.run.events)
        for item in ("private-pixels", "Workshop", "Search", reading.image.hex(), reading.key.hex()):
            self.assertNotIn(item, log)

    def test_reuse_requires_same_geometry_pixels_and_unexpired_connection(self):
        self.seed_reading()
        reading = self.session.grid_reading
        self.assertFalse(reading.matches(replace(self.crop, png="changed"), self.grid))
        self.assertFalse(reading.matches(self.crop, Grid.parse("2 21,25 75,25 21,55 75,55", self.crop)))
        self.assertFalse(reading.matches(self.crop, None))
        self.assertFalse(replace(reading, expires=0).matches(self.crop, self.grid))
        self.session.forget_hints()
        self.assertIsNone(self.session.grid_reading)
        self.session.grid_reading = reading
        self.session.disconnect()
        self.assertIsNone(self.session.grid_reading)

    def test_cached_labels_never_override_consent_ocr_or_final_recheck(self):
        self.seed_reading()
        reading = self.session.grid_reading
        for state, ai in (("missing", False), ("ambiguous", True)):
            self.session.grid_reading = reading
            self.finder.ocr.return_value = state, None, self.grid
            result = self.session.analyze_crop(self.review(), approved=True, ai=ai)
            self.assertEqual(result, {"source": "ocr", "result": state})
            self.assertIsNone(self.session.grid_reading)
        self.finder.mark.assert_not_called()
        self.session.grid_reading = reading
        self.finder.ocr.return_value = "missing", None, self.grid
        self.finder.mark.return_value = "stale"
        result = self.session.analyze_crop(self.review(), approved=True, ai=True)
        self.assertEqual(result, {"source": "reused", "result": "stale"})
        self.assertIsNone(self.session.grid_reading)

    def test_reuse_metrics_are_separate_from_inference(self):
        rows = [dict(event="vision_lab", status="verified", vision_turn_ms=5000),
                dict(event="vision_lab", status="verified", vision_reuse_ms=68, labels="private"),
                dict(event="vision_lab", status="wrong", vision_reuse_ms=-1)]
        stats = timings(rows)
        self.assertEqual(stats["vision_turn_ms"]["n"], 1)
        self.assertEqual(stats["vision_reuse_ms"]["p50"], 68)
        self.assertNotIn("private", packet(rows))

    def test_grid_size_preference_is_scoped_and_optional(self):
        policy = self.config["roles"]["roi_grounder"]
        order = list(enumerate(policy["candidates"], 1))
        tags = policy["candidates"]
        installed = {tags[0]: {"size": 4}, tags[1]: {"size": 2}, tags[2]: {"size": 2},
                     tags[3]: {"size": True}, "outside:1b": {"size": 1}}
        grid = Grid.parse("2 20,25 75,25 20,55 75,55", self.crop)
        self.assertEqual(vision_candidates(policy, installed, grid), [order[i] for i in (1, 2, 0, 3)])
        self.assertEqual(vision_candidates(policy, installed, None), order)
        large = Grid.parse("1 20,5 20,15 20,25 20,35 20,45 20,55 20,65", self.crop)
        self.assertEqual(vision_candidates(policy, installed, large), order)
        for value in (False, None):
            if value is None:
                policy.pop("small_grid_first")
            else:
                policy["small_grid_first"] = value
            validate_config(self.config)
            self.assertEqual(vision_candidates(policy, installed, grid), order)
        policy["small_grid_first"] = 1
        with self.assertRaisesRegex(ValueError, "small_grid_first"):
            validate_config(self.config)

    def test_smaller_grid_choice_must_pass_probe_before_pixels(self):
        tags = self.config["roles"]["roi_grounder"]["candidates"]
        self.model.tags = set(tags[:2])
        self.model.bad_json.add(tags[1])
        original = self.model.models
        def inventory(endpoint):
            rows = original(endpoint)
            if endpoint == "tags":
                rows[tags[1]]["size"] //= 2
            return rows
        self.model.response = '{"labels":["Workshop","Back"]}'
        grid = Grid.parse("2 20,25 75,25", self.crop)
        with patch.object(self.model, "models", side_effect=inventory):
            point = ground(self.model, self.config, self.run, self.review(), None, grid)
        self.assertEqual(point, (20, 25))
        self.assertEqual([body["model"] for body in self.model.crop_calls()], [tags[0]])
        self.assertEqual([(r["rank"], r["status"], r["evicted"]) for r in self.run.events
                          if r["event"] == "probe"], [(2, "schema_failed", True), (1, "ok", True)])

    def test_uneven_grid_requires_whole_button_labels(self):
        crop = replace(self.crop, width=480, height=240)
        grid = Grid.parse("2 84,69 315,69 84,131 315,131 84,197 315,197", crop)
        labels = {"labels": ["Load", "Save As", "Mute", "Mute Track", "Print", "Print Preview"]}
        self.assertEqual(grid.resolve(labels, "Print"), (84, 197))
        self.assertEqual(grid.resolve(labels, "Print Preview"), (315, 197))
        for fragment in ("Save", "Preview", "Track", "Canvas tools"):
            self.assertIsNone(grid.resolve(labels, fragment))
        with self.assertRaises(ProbeError):
            Grid.parse("2 84,69 315,69 84,131 316,131 84,197 315,197", crop)

    def test_untrusted_bridge_bounds_and_timeout(self):
        for value in ("png 8192 56 X", "png 80 64 $$$$", "png 120 120 " + b64encode(b"hi").decode(),
                      "png 200 200 " + "A" * 1_200_000, "provider", "stale", "blocked"):
            with self.assertRaises(ProbeError):
                Crop.from_bridge(value)
        child = Mock()
        child.poll.return_value = None
        finder = WindowsFinder(child, Mock(side_effect=ProbeError("native_timeout")))
        with self.assertRaisesRegex(ProbeError, "native_timeout"):
            finder.capture()
        child.kill.assert_called_once()
        with self.assertRaisesRegex(ProbeError, "control_provider"):
            finder.find("any", "Closed")
        self.assertEqual(child.stdin.write.call_count, 1)

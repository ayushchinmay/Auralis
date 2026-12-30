from contextlib import nullcontext
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import Mock, patch

from benchmarks.endpoint_lab import clean_end, measure, summarize
from tests.voice_wire import expand
from skyfall.audit import Run, packet, public_row, timings
from skyfall.config import load_config, validate_config
from skyfall.endpoint import Endpoint, level
from skyfall.ollama import ProbeError
from skyfall.voice import DEFAULTS, Draft, decode, grammar_frame, listen, microphone, transcribe, vocabulary
from skyfall.windows import compiled_helper


CONFIG = Path(__file__).resolve().parents[1] / "config.yaml"


def frame(volume, rate=16000):
    return int(volume).to_bytes(2, "little", signed=True) * (rate // 50)


class EndpointTests(unittest.TestCase):
    def test_click_and_silence_never_make_a_request(self):
        gate = Endpoint()
        gate.feed(frame(-12000))
        for _ in range(149):
            gate.feed(frame(40))
        self.assertFalse(gate.active)
        self.assertEqual((gate.state, gate.elapsed), ("empty", 3000))
        with self.assertRaises(ValueError):
            gate.feed(frame(0))

    def test_resume_after_half_second_pause(self):
        for rate in (16000, 24000):
            gate = Endpoint(rate)
            for volume in [2800]*10 + [25]*25 + [3100]*8 + [0]*25:
                self.assertIsNone(gate.feed(frame(volume, rate)))
            self.assertEqual(gate.feed(frame(0, rate)), "end")
            self.assertEqual(gate.elapsed, 1380)

    def test_constant_loud_audio_times_out(self):
        gate = Endpoint()
        for _ in range(350):
            gate.feed(frame(2100))
        self.assertEqual((gate.elapsed, gate.state), (7000, "timeout"))

    def test_fan_requires_a_drop_and_consistency(self):
        gate = Endpoint()
        for _ in range(12):
            gate.feed(frame(6000))
        for i in range(28):
            self.assertIsNone(gate.feed(frame(200 if i % 2 else 1000)))
        for _ in range(25):
            if gate.feed(frame(600)):
                break
        self.assertEqual(gate.state, "end")

    def test_reject_partial_unexpected_and_unbounded_settings(self):
        for rate, quiet in ((8000, 520), (16000, 325), (16000, 1220), (16000, 0), (16000, True)):
            with self.assertRaises(ValueError):
                Endpoint(rate, quiet)
        for invalid in [b"", b"x", bytes(639), bytes(641)]:
            with self.assertRaises(ValueError):
                Endpoint().feed(invalid)
        self.assertEqual(level(frame(-2400)), 2400)

    def test_benchmark_counts_early_and_missing_in_denominator(self):
        from array import array

        data = array("h", [5000]*4800 + [0]*12000 + [2800]*4800 + [0]*24000)
        truth = clean_end(data)
        self.assertEqual(truth, 21600)
        normal = measure(data.tobytes(), truth, 520)
        early = measure(data.tobytes(), truth, 440)
        missed = measure(bytes(24000*6), truth, 520)
        self.assertEqual(summarize([normal, early, missed]), {
            "n": 3, "early": 1, "miss": 1, "p50_ms": 540, "p95_ms": 540})


class VoiceTests(unittest.TestCase):
    def test_recognition_badge_dismisses_only_its_own_frame(self):
        from skyfall.annotations import TaskBadge
        badge = TaskBadge(None)
        with patch.object(badge, "_start"):
            for invalid in (None, (True, 1), (1, 0), (2**32, 1), (1, "private")):
                with badge.recognizing(invalid):
                    self.assertIsNone(badge.pending)
            with badge.recognizing((17, 22)):
                self.assertEqual(badge.pending[1], "task 17 1 1 recognizing 22")
            self.assertIsNone(badge.pending)
            with badge.recognizing((17, 22)):
                badge.displaying, badge.pending = badge.pending, None
            self.assertEqual(badge.pending[1], "dismiss")
            with badge.recognizing((17, 22)):
                badge.displaying, badge.pending = badge.pending, None
                badge.voice_prompt((17, 22), "review")
            self.assertEqual(badge.pending[1], "task 17 1 1 review 22")

    def test_cursor_prompt_wire_refuses_arbitrary_speech_or_window_data(self):
        from skyfall.annotations import TaskBadge
        badge = TaskBadge(None)
        with patch.object(badge, "_queue") as queue:
            for invalid in (None, (), (1, 0), (True, 2), (2**32, 2), (1, 2**63), (1, "title")):
                badge.voice_prompt(invalid, "review")
            for invalid in ("review private", "private", "verified", "review\ndismiss", None):
                badge.voice_prompt((11, 22), invalid)
            queue.assert_not_called()
            for state in ("missed", "review", "scope", "choose", "reuse"):
                badge.voice_prompt((11, 22), state)
                queue.assert_called_once_with(f"task 11 1 1 {state} 22")
                queue.reset_mock()

    def test_menu_speech_evidence_keeps_misses_and_wrong_branches(self):
        from benchmarks.compare_branch_speech import REPORT, score
        data = json.loads(REPORT.read_bytes())
        summary = score(data)
        self.assertEqual(summary["0.76.0"]["missed"], 14)
        self.assertEqual(summary["0.77.0"]["wrong"], 5)
        self.assertEqual(summary["0.77.1"]["verified"], 14)
        self.assertEqual(summary["0.77.1"]["declined"], 16)
        for field, value in (("activations", 1), ("popups", 1), ("wheel_sha256", ""),
                             ("speech", data["windows"][-1]["speech"][:-1])):
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                score({**data, "windows": [*data["windows"][:-1], {**data["windows"][-1], field: value}]})

    def test_speech_results_against_installer_manifests(self):
        from benchmarks.installed_voice_lab import GUIDES, REFUSALS
        from benchmarks.compare_short import elapsed
        docs = CONFIG.parent/"docs"
        record = json.loads((docs/"installed-voice-evidence.json").read_bytes())
        for row, version in zip(record["sessions"], ("0.61.0", "0.62.0"), strict=True):
            self.assertEqual(row["version"], version)
            filename = f"Open-Computer-Use-{version}-Windows-x64-Setup.exe"
            hashes = (docs/f"SHA256SUMS-{version}.txt").read_text().splitlines()
            self.assertIn(row["installer_sha256"]+"  "+filename, hashes)
            self.assertEqual(len(row["ready_ms"]), 4)
            for value in row["ready_ms"]:
                elapsed(value)
        current = record["sessions"][1]
        self.assertEqual(current["drafts"], (["correct"]*len(GUIDES) + ["declined"]*len(REFUSALS))*2)
        pcb = record["pcb"]
        self.assertEqual(pcb["installer_sha256"], current["installer_sha256"])
        self.assertIs(pcb["checked_bindings"], True)
        self.assertIs(pcb["wrong_app_declined"], True)
        self.assertEqual(len(pcb["draw_ms"]), 2*sum(app == "KiCad PCB Editor" for _, app, _ in GUIDES))
        for value in pcb["draw_ms"]:
            elapsed(value)

    def test_all_spoken_guide_entries_resolve_locally(self):
        from skyfall.app_guide import PROFILES, lookup, question
        from skyfall.voice import guide_vocabulary, menu_vocabulary, spoken_guide
        guide = guide_vocabulary()
        ask = vocabulary(False, ask=True)
        self.assertEqual(ask, {**vocabulary(False), **guide, **menu_vocabulary()})
        self.assertGreater(len(ask), 1000)
        header = grammar_frame(ask)
        self.assertGreater(len(header), 32767)
        self.assertEqual(int.from_bytes(header[:4], "little"), len(header)-4)
        # Large catalogs use SpeechBridge's bounded prefix encoding.
        # Each position must still identify the same draft after expansion.
        self.assertEqual(expand(header), list(ask))
        names = tuple("a"*31 + c for c in "abcdefghijkl")
        named = vocabulary(False, ask=True, browser="named", routine_names=names)
        frame = grammar_frame(named)
        self.assertGreater(len(named), 2500)
        self.assertLess(frame[4:].count(b"|"), 2500)
        self.assertEqual(expand(frame), list(named))
        short = tuple("a"*13 + c for c in "abcdefghijkl")
        choices = vocabulary(False, ask=True, browser="named", routine_names=short)
        packed = grammar_frame(choices)
        self.assertIn(b"=", packed)
        self.assertIn(b",", packed)
        self.assertEqual(expand(packed), list(choices))
        self.assertEqual(decode(f"match {len(ask)-1} 90".encode(), ask, 65), list(ask.values())[-1])
        self.assertTrue(set(guide).isdisjoint(vocabulary(True, ask=True)))
        self.assertTrue(set(guide).isdisjoint(vocabulary(False)))
        for speech, draft in guide.items():
            self.assertRegex(speech, r"^[a-z ]{2,80}$")
            self.assertIsNotNone(lookup(None, question(draft)))
        for profile in PROFILES:
            for command, keys, aliases in profile.commands:
                for name in (command, *filter(None, aliases.split("|"))):
                    speech = spoken_guide(profile.title, name)
                    for variant in (speech, speech.replace(" the ", " ", 1)):
                        self.assertEqual(lookup(None, question(guide[variant])), (profile, command, keys))
        for speech, expected in (("where is the ruler in key cad", "Measure Tool"),
                                 ("where are the footprint libraries in key cad", "Manage Footprint Libraries"),
                                 ("where is the mixer in f l studio", "Mixer"),
                                 ("where is the preview pane in file explorer", "Preview pane")):
            self.assertEqual(lookup(None, question(guide[speech]))[1], expected)

    def test_menu_drafts_keep_the_exact_scope_and_never_grant_input(self):
        from skyfall.finder import menu_request
        from skyfall.requests import plan
        from skyfall.voice import menu_vocabulary
        menus = menu_vocabulary()
        self.assertGreater(len(menus), 250)
        self.assertTrue(set(menus).isdisjoint(vocabulary(False)))
        self.assertTrue(set(menus).isdisjoint(vocabulary(True, ask=True)))
        for draft in menus.values():
            self.assertTrue(menu_request(draft))
            self.assertEqual(plan(draft, windows=True, limit=4, infer=self.fail).kind, "find")
        for spoken, path in (
                ("where is the zoom in in the zoom submenu of view", ("Zoom In", ("View", "Zoom"))),
                ("where are audio settings in the options menu", ("Audio settings", ("Options",))),
                ("where is the wave file in the export submenu of file", ("Wave file", ("File", "Export"))),
                ("where is reset in the tools menu", ("Reset", ("Tools",)))):
            self.assertEqual(menu_request(menus[spoken]), path)
        self.assertNotIn("where is the password in the tools menu", menus)

    def test_ask_voice_still_requires_manual_review(self):
        from skyfall.panel import Panel
        panel = Mock(voice_open=True, voice_focus=None, shortcut_popup=None, closing=False, stop=Event())
        panel.ask_mode.get.return_value = True
        panel.find_mode.get.return_value = False
        panel.dispatch.side_effect = lambda fn, done, **kw: Panel.voice_draft(panel, fn())
        draft = Draft("Where is the Mixer in FL Studio?", "draft", 1900, 70, True)
        with (patch("skyfall.panel.input_boundary", return_value=(1, 2)),
              patch("skyfall.panel.listen", return_value=draft) as listen_once):
            Panel.start_voice(panel, wake=True)
        self.assertIs(listen_once.call_args.kwargs["ask"], True)
        self.assertIs(listen_once.call_args.kwargs["wake"], True)
        panel.text.set.assert_called_once_with(draft.text)
        panel.preview_request.assert_not_called()
        panel.work.preview.assert_not_called()
        panel.session.preview.assert_not_called()

    def test_new_panel_names_need_review_then_work_in_one_connection(self):
        from skyfall.ask import Workspace
        from skyfall.menu_path import panel_command
        from skyfall.voice import decode_natural
        work = Workspace(Mock())
        browser = "desktop-tabs"
        def grammar():
            return vocabulary(False, ask=True, browser=browser, panel_names=work.panel_names)
        reply = b"match 98 hide the spectrum analyzer panel"
        request = "Hide the Spectrum Analyzer panel"
        self.assertEqual(decode_natural(reply, grammar(), 70, True, browser=browser), (request, True))
        self.assertEqual(decode_natural(reply, grammar(), 70, True, browser="chrome.exe"), (None, False))
        self.assertEqual(decode_natural(reply, grammar(), 70, False, browser=browser), (None, False))
        work.remember_panel(panel_command(request))
        known = grammar()
        self.assertEqual(decode_natural(reply, known, 70, True, browser=browser), (request, False))
        self.assertEqual(decode_natural(reply.replace(b"98", b"82"), known, 70, True, browser=browser),
                         (request, True))
        self.assertNotIn(request.lower(), vocabulary(False, ask=True, browser="named", panel_names=work.panel_names))
        for name in ("wave editor", "paint mixer", "audio meters", "color picker", "graph view",
                     "timeline tools", "object list", "sample browser tools", "diagram tools", "paint mixer"):
            work.remember_panel(panel_command(f"Open the {name} panel"))
        self.assertEqual(work.panel_names[0], "paint mixer")
        self.assertEqual(len(set(work.panel_names)), 8)
        grammar_frame(grammar())
        self.assertNotIn(request.lower(), grammar())
        work.close()
        self.assertFalse(work.panel_names)

    def test_folder_answer_has_no_general_commands_or_dictation(self):
        from skyfall.explorer_goals import FOLDERS
        from skyfall.voice import decode_natural
        choices = vocabulary(False, browser="folder-answer")
        self.assertEqual(choices, {"in " + name: name for name in FOLDERS} | {"cancel": "cancel"})
        grammar_frame(choices)
        for name in FOLDERS:
            self.assertEqual(decode_natural(("match 98 in " + name).encode(), choices, 70, False), (name, False))
        self.assertEqual(decode_natural(b"match 88 in downloads", choices, 70, False), ("downloads", True))
        for phrase in (b"open chrome", b"find my latest spreadsheet", b"in downloads then run"):
            self.assertEqual(decode_natural(b"match 98 " + phrase, choices, 70, False), (None, False))
        with self.assertRaises(ProbeError):
            transcribe(None, None, False, DEFAULTS, Event(), ask=True, browser="folder-answer")

    def test_cpu_only_one_shot_policy(self):
        config = load_config(CONFIG)
        self.assertEqual(config["voice"], DEFAULTS)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "config.yaml"
            for key, value in (("activation", "always"), ("device", "cuda"), ("store", True),
                               ("silence_ms", 401), ("min_confidence", 0), ("min_confidence", True)):
                path.write_text(json.dumps({**config, "voice": {**DEFAULTS, key: value}}))
                with self.assertRaises(ValueError):
                    load_config(path)

    def test_missing_consent_or_cancelled_turn_never_starts_a_child(self):
        with patch("skyfall.voice.compiled_helper") as launch:
            for approved, focus, cancelled in ((False, 41, False), (1, 41, False),
                                                (True, 0, False), (True, 41, True)):
                stop = Event()
                if cancelled:
                    stop.set()
                with self.assertRaisesRegex(ProbeError, "cancelled"):
                    listen(Mock(), {}, approved=approved, finder=False, focus=focus,
                           stop=stop, update=Mock())
            launch.assert_not_called()

    def test_unavailable_engine_keeps_input_closed(self):
        engine, source = Mock(), Mock()
        engine.stdout = io.BytesIO(b"unavailable\n")
        with (patch("skyfall.voice.child", return_value=nullcontext(engine)),
              self.assertRaisesRegex(ProbeError, "voice_engine")):
            transcribe("engine", source, False, DEFAULTS, Event())
        source.assert_not_called()

    def test_article_encoding_never_adds_or_reorders_a_command(self):
        # Include reversed, separated, similar and unpaired forms.
        entries = ["if free ram exceeds eight gigabytes run setup", "where is display", "where is the display", "where are the menus",
                   "open settings", "where are menus", "where is the tab", "where is tabs"]
        for i in range(1300):
            name = str(i).translate(str.maketrans("0123456789", "abcdefghij"))
            entries.extend(["where are the "+name, "where are "+name])
        frame = grammar_frame(dict.fromkeys(entries))
        self.assertEqual(frame[4:].count(b"%"), 1300)
        self.assertEqual(expand(frame), entries)
        with self.assertRaisesRegex(ProbeError, "voice_engine"):
            grammar_frame(dict.fromkeys(["open test", "$test"]))

    def test_bounded_grammar_and_failed_handshake(self):
        self.assertTrue(grammar_frame({"a"*80: 1, "b"*80: 2}))
        suffixes = [chr(97+i//26) + chr(97+i%26) + suffix
                    for suffix in ("a", "b", "c", "d") for i in range(641)]
        boundary = ["a"*68+s for s in suffixes[:1024]]
        boundary[0] += "b"
        self.assertEqual(len(grammar_frame(dict.fromkeys(boundary))), 72*1024+4)
        boundary[0] += "b"
        with self.assertRaisesRegex(ProbeError, "voice_engine"):
            grammar_frame(dict.fromkeys(boundary))
        self.assertTrue(grammar_frame(dict.fromkeys(suffixes[:2560])))
        for words in ({"first": 1}, {"first": 1, "  ": 2}, {"first": 1, "x|y": 2},
                      {"first": 1, "a"*81: 2}, dict.fromkeys(suffixes[:2561]),
                      dict.fromkeys("a"*75+s for s in suffixes[:1000])):
            with self.assertRaisesRegex(ProbeError, "voice_engine"):
                grammar_frame(words)
        engine, source = Mock(), Mock()
        engine.stdin.write.side_effect = BrokenPipeError
        stop = Event()
        with (patch("skyfall.voice.child", return_value=nullcontext(engine)) as launch,
              self.assertRaisesRegex(ProbeError, "voice_engine")):
            transcribe("engine", source, False, DEFAULTS, stop, ask=True)
        launch.assert_called_once_with("engine", (), stop, 16)
        source.assert_not_called()

    def test_installed_voice_alias_comparison(self):
        from benchmarks.compare_voice_aliases import EVIDENCE, score
        runs = json.loads(EVIDENCE.read_bytes())
        report = score(runs)
        self.assertEqual(report["0.73.0"]["missed"], 24)
        self.assertEqual(report["0.74.1"]["correct"], 24)
        self.assertEqual(report["0.74.1"]["declined"], 12)
        for field, invalid in (("invalid_refused", 9), ("installer_sha256", "0"*64),
                               ("ready_ms", [float("nan")]*4), ("drafts", ["correct"]*36)):
            with self.assertRaises(RuntimeError):
                score([*runs[:2], {**runs[-1], field: invalid}])

    def test_grammar_never_contains_grants(self):
        tabs, controls = vocabulary(False), vocabulary(True)
        self.assertEqual(tabs["underline the previous tab"], "underline previous tab")
        self.assertEqual(controls["show me the print button"], "point to the print button")
        for mapping in (tabs, controls):
            self.assertLessEqual(len(mapping), 600)
            self.assertTrue({"apply", "approve", "send", "delete", "replay"}.isdisjoint(mapping.values()))
        self.assertTrue(all(v.startswith(("circle ", "point to ", "underline ", "draw an arrow to "))
                            for v in controls.values()))

    def test_reply_does_not_accept_transcripts_or_untrusted_indices(self):
        words = vocabulary(False)
        self.assertEqual(decode(b"match 0 100", words, 65), "first tab")
        self.assertIsNone(decode(b"match 1 64", words, 65))
        self.assertIsNone(decode(b"abstain", words, 65))
        for line in (b"match 999 88", b"match -1 99", b"match 1 101", b"click save",
                     b"match 2 99\nmatch 1 100", b"failed"):
            with self.assertRaisesRegex(ProbeError, "voice_engine"):
                decode(line, words, 65)

    def test_no_device_before_readiness_and_no_capture_after_endpoint(self):
        engine, device, stop, update = Mock(), Mock(), Event(), Mock()
        engine.stdout = io.BytesIO(b"ready\nspeech\nmatch 0 95\n")
        engine.wait.return_value = 0
        extra = frame(6000)*10
        device.stdout = io.BytesIO(b"\x01" + frame(3000)*10 + frame(0)*26 + extra)
        with patch("skyfall.voice.child", side_effect=[nullcontext(engine), nullcontext(device)]):
            result = transcribe("asr", lambda: microphone("device", 5, stop, update),
                                False, DEFAULTS, stop)
        device.stdin.write.assert_called_once_with(b"once\n")
        device.stdin.close.assert_called_once()
        self.assertEqual([call.args[0] for call in update.call_args_list], ["listening", "processing"])
        self.assertEqual(device.stdout.read(), extra)
        self.assertEqual(result.text, "first tab")
        self.assertEqual(result.audio_ms, 720)
        self.assertEqual(engine.stdin.write.call_args_list[0].args, (grammar_frame(vocabulary(False)),))
        self.assertEqual(engine.stdin.write.call_count, 37)

    def test_reject_multiple_finals_and_drop_cancelled_late_reply(self):
        for replies, cancelled in ((b"match 0 99\nmatch 1 95\n", False), (b"match 0 99\n", True)):
            process, stop = Mock(), Event()
            process.stdout = io.BytesIO(b"ready\n" + replies)

            def finalize(timeout):
                if cancelled:
                    stop.set()
                return 0

            process.wait.side_effect = finalize
            source = lambda: nullcontext([frame(3000)]*10 + [frame(0)]*26)
            with (patch("skyfall.voice.child", return_value=nullcontext(process)),
                  self.assertRaisesRegex(ProbeError, "voice_cancelled" if cancelled else "voice_engine")):
                transcribe("engine", source, False, DEFAULTS, stop)

    def test_badge_settings_and_grants(self):
        config = load_config(CONFIG)
        self.assertIs(config["voice"].pop("cursor_badge"), True)
        self.assertIs(validate_config(config)["voice"]["cursor_badge"], True)
        for invalid in (1, "true", None):
            config["voice"]["cursor_badge"] = invalid
            with self.assertRaises(ValueError):
                validate_config(config)
        for enabled, motion, mode in ((False, "standard", ()), (True, "standard", ("meter",)),
                                      (True, "instant", ("still",))):
            config["voice"]["cursor_badge"] = enabled
            config["overlay"]["motion"] = motion
            wake, engine, device = Mock(), Mock(), Mock()
            wake.stdout = io.BytesIO(b"armed\nawake\n")
            wake.wait.return_value = 0
            engine.stdout = io.BytesIO(b"ready\nspeech\nmatch 0 95\n")
            engine.wait.return_value = 0
            device.stdout = io.BytesIO(b"\x01" + frame(3000)*10 + frame(0)*26)
            with (patch("skyfall.voice.compiled_helper", side_effect=lambda _, name: nullcontext(name)),
                  patch("skyfall.voice.child", side_effect=[nullcontext(p) for p in (wake, engine, device)]) as child):
                result = listen(Mock(), config, approved=True, finder=False, focus=44,
                                stop=Event(), update=Mock(), wake=True)
            self.assertEqual(result.text, "first tab")
            self.assertEqual(child.call_args_list[0].args[1][2:], ("still",) if enabled else ())
            self.assertEqual(child.call_args_list[2].args[1][2:], mode)
            device.stdin.write.assert_called_once_with(b"once\n")
            wake.stdin.write.assert_called_once_with(b"arm hey cursor\n")

    def test_folder_prompt_only_uses_fixed_modes_in_a_single_turn(self):
        for enabled, motion, mode in ((False, "standard", ()), (True, "standard", ("folder-meter",)),
                                      (True, "instant", ("folder-still",))):
            config = load_config(CONFIG)
            config["voice"]["cursor_badge"] = enabled
            config["overlay"]["motion"] = motion
            engine, device = Mock(), Mock()
            engine.stdout = io.BytesIO(b"ready\nspeech\nmatch 0 95\n")
            engine.wait.return_value = 0
            device.stdout = io.BytesIO(b"\x01" + frame(3000)*10 + frame(0)*26)
            with (patch("skyfall.voice.compiled_helper", side_effect=lambda _, name: nullcontext(name)),
                  patch("skyfall.voice.child", side_effect=[nullcontext(p) for p in (engine, device)]) as child):
                result = listen(Mock(), config, approved=True, finder=False, focus=44,
                                stop=Event(), update=Mock(), browser="folder-answer")
            self.assertEqual(result.text, "camera roll")
            self.assertEqual(child.call_args_list[1].args[1][2:], mode)
            device.stdin.write.assert_called_once_with(b"once\n")
        with patch("skyfall.voice.compiled_helper") as helper, self.assertRaises(ProbeError):
            listen(Mock(), config, approved=True, finder=False, focus=44,
                   stop=Event(), update=Mock(), browser="folder-answer", wake=True)
        helper.assert_not_called()

    def test_only_fixed_status_logged_for_live_voice(self):
        draft = Draft("secret", "draft", 1234, 90, True)
        with (TemporaryDirectory() as tmp, patch("skyfall.voice.compiled_helper", side_effect=lambda *_: nullcontext()),
              patch("skyfall.voice.transcribe", return_value=draft)):
            run = Run(Path(tmp))
            self.assertIs(listen(run, {}, approved=True, finder=False, focus=44, stop=Event(), update=Mock()), draft)
            self.assertEqual(run.events, [{"event": "voice", "status": "draft"}])
            self.assertNotIn("secret", repr(draft) + (run.directory / "run.jsonl").read_text())
            row = {**run.events[0], "private": "secret", "turn_ms": 980}
            self.assertEqual(public_row(row), run.events[0])
            self.assertEqual(timings([row]), {})
            self.assertNotIn("secret", packet([row]))

    def test_lab_synthesizer_and_driver_require_a_lab_branch(self):
        for name in ("SpeechSample", "VoiceFixture"):
            with (patch("skyfall.windows.branch", return_value="main"),
                  self.assertRaisesRegex(ProbeError, "native_blocked"), compiled_helper(Mock(), name)):
                self.fail()

    def test_published_voice_totals_and_endpoint_tradeoff(self):
        data = json.loads((CONFIG.parent / "docs/voice-evidence.json").read_text("utf8"))
        speech = data["speech"]
        self.assertEqual(speech["metrics"], timings(speech["cases"]))
        self.assertEqual(len(speech["cases"]), 28)
        self.assertTrue(all(r["paced"] and r["status"] == "verified" for r in speech["cases"]))
        self.assertEqual(sum(r["positive"] and r["streaming"] for r in speech["cases"]), 20)
        self.assertEqual(sum(r["abstained"] for r in speech["cases"]), 8)
        replay = data["endpoint"]["results"]
        self.assertEqual(sum(r["standard"]["n"] for r in replay.values()), 270)
        self.assertTrue(all(r[key]["miss"] == r[key]["early"] == 0
                            for r in replay.values() for key in ("standard", "reference")))
        self.assertEqual(sum(r["standard"]["p50_ms"] < r["reference"]["p50_ms"] for r in replay.values()), 2)
        self.assertEqual(replay["trailing"]["short"]["early"], 30)
        self.assertIn("30 early stops", packet([dict(event="endpoint_lab", silence_ms=440,
                      rows=[dict(cut_off=True, no_end=False)] * 30)]))

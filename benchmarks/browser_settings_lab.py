"""Verify native Settings navigation in offline, throwaway Windows browsers."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.browser_guide_lab import lab, trial
from benchmarks.linux_lab import check
from skyfall import navigation
from skyfall.ask import Workspace
from skyfall.audit import Run, branch
from skyfall.config import load_config
from skyfall.interruption import ApprovalStop, DispatchGuard
from skyfall.ollama import ProbeError
from skyfall.session import Session
from skyfall.windows import compiled_helper

# Older installed builds use subprocess directly.
runner = getattr(navigation, "nav_process", subprocess)


def permission_speech(run, keys, questions):
    """Verify both grammars with synthetic PCM only, then use the recognized drafts."""
    from contextlib import nullcontext
    from threading import Event
    from benchmarks.installed_voice_lab import speech_only
    from benchmarks.voice_lab import chunks, synthesize
    from skyfall.navigation import plan
    from skyfall.voice import DEFAULTS, transcribe

    drafts = []
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        speech_only(engine)
        for mode in ("named", "chrome.exe"):
            names = tuple("a"*31+c for c in "abcdefghijkl") if mode == "named" else ()
            for text, key in zip(questions, keys, strict=True):
                phrase = text.lower() + (" in chrome" if mode == "named" else "")
                audio = synthesize(sample, phrase.replace("javascript", "java script"), "Zira")
                draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                   Event(), ask=True, browser=mode, routine_names=names)
                check(draft.text and draft.text.lower() == phrase and not draft.review_only and
                      plan(draft.text, "chrome.exe") == (("chrome", key),),
                      f"permission recognition {mode} {key} {draft.outcome}")
                if mode == "chrome.exe":
                    drafts.append(draft.text)
    return drafts


def switch_intent(desk, name, hwnd, session, work, send):
    """Use the installed local router, synthetic speech, and the real accessibility tree."""
    import tkinter as tk
    import time
    from contextlib import nullcontext
    from threading import Event
    from benchmarks.installed_voice_lab import speech_only
    from benchmarks.named_window_lab import foreground
    from benchmarks.voice_lab import chunks, synthesize
    from skyfall.chrome_status import CHECKS
    from skyfall.panel import Panel
    from skyfall.voice import DEFAULTS, transcribe

    run = session.run
    pair = "Does Chrome pause unused tabs to free up RAM and use my GPU?"
    before = dict(lab.windows(desk, work.pid))[hwnd]
    with patch.object(session, "model_call", side_effect=AssertionError("premature inference")):
        check(work.preview(pair, ai=True).outcome == "preview", "missing preview")
        send(pair, state="abstain")
        send(pair[:-1] + " then turn it off", ai=True, state="abstain")
        check(dict(lab.windows(desk, work.pid))[hwnd] == before, "unexpected navigation")
    with patch.object(session, "model_call", wraps=session.model_call) as inference:
        answer = send(pair, "performance", "system", ai=True)
        check(answer.inferred and inference.call_count == 1 and "Memory Saver" in answer.detail and
              "Graphics acceleration" in answer.detail, "two-page check")
    cases = (
        ("Will Chrome keep working after I close the last window?", "readbackground"),
        ("Does Chrome save energy when my laptop is unplugged?", "readenergy"),
        ("Is Chrome set to visually mark inactive tabs?", "readinactive"),
        ("Does Chrome warn about tabs slowing down my computer?", "readalerts"),
        ("Will Chrome ask me where to save each download?", "readprompt"),
        ("Does Chrome show notifications when downloads finish?", "readdownloads"),
        ("Does Chrome show a shortcut to my homepage?", "readhome"),
        ("Does Chrome show a button to search my tabs?", "readtabsearch"),
        ("Does Chrome show saved tab groups on the bookmarks bar?", "readgroups"),
        ("Does Chrome switch between my two most recently used tabs?", "readrecent"),
        ("Does Chrome show tips about new features?", "readtips"),
    )
    previous = "system"
    for text, key in cases:
        page, label, _ = CHECKS[key]
        result = send(text, page, ai=True, state="present" if previous == page else "opened")
        check(result.inferred and label in result.detail, key + " mismatch")
        direct = send("Check " + label, page, state="present")
        check(result.detail.startswith(direct.detail), "reading differs from direct check")
        previous = page
    model = session.router.row["selected_model"]
    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
        speech_only(engine)
        words = "Does Chrome put unused tabs to sleep"
        audio = synthesize(sample, words.lower(), "Zira")
        draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                           Event(), ask=True, browser="named")
        check(draft.text == words and not draft.review_only, "speech")

    with (patch.object(session, "model_call", wraps=session.model_call) as model_call,
          closing(Panel(tk.Tk(), session, start_in_ask=True)) as panel):
        root = panel.root

        def wait():
            deadline = time.monotonic() + 45
            root.update()
            while panel.busy:
                lab.isolated(desk, name)
                check(time.monotonic() < deadline, "panel timeout")
                time.sleep(.01)
                root.update()

        wait()
        panel.text.set(draft.text)
        panel.auto_toggle.invoke()
        panel.preview()
        check(not panel.automatic_action() and "Check Memory Saver in Chrome" in panel.detail.cget("text"),
              "missing offline hint")
        panel.checkbox.invoke()
        wait()
        panel.preview()
        check(panel.automatic_action() and panel.open_button.cget("text") == "Check with AI" and
              "Memory Saver" in panel.detail.cget("text") and not model_call.called and not panel.busy, "AI preview")

        def ask(text, label):
            panel.text.set(text)
            with foreground(desk, name, hwnd, root.winfo_id()), patch.object(root, "focus_get", return_value=panel.entry):
                panel.enter(None)
                wait()
            check(label in panel.detail.cget("text") and panel.work.app_replay == "Check " + label + " in Chrome",
                  "panel " + label + " " + panel.summary.cget("text"))

        ask(draft.text, "Memory Saver")
        session.release_model()
        ask("What about Energy Saver?", "Energy Saver")
        ask(draft.text, "Memory Saver")
        check(model_call.call_count == 1 and not session.router, "repeat")
        panel.checkbox.invoke()
        wait()
        check(not panel.work.switch_meanings and not panel.automatic_action(), "stale match")
    log = json.dumps(run.events).lower()
    check(all(word not in log for word in ("unused tabs", "my gpu", "homepage", *CHECKS)), "private audit")
    run.finish(False)
    return dict(app="Chrome", model=model, paired_calls=1, verified_switches=2+len(cases),
                speech=True, panel=True, followup=True, repeat_calls=0)


def exercise(desk, name, pid, hwnd, app, compact, toolbar, decoy, window):
    run = Run()
    config = load_config(Path("config.yaml"))
    config["ollama"]["auto_pull"] = False
    if os.environ.get("OCU_SWITCH_INTENT") == "1":
        config["ollama"].update(panel_inventory=False, prepare_on_enable=False, prepare_after_idle=False)
    boundary = (100, hwnd)
    actions = []
    model = None
    with closing(Session(config, run)) as session, closing(Workspace(session)) as work:
        work.connect(pid, hwnd, writable=True)
        initial = dict(lab.windows(desk, pid))[hwnd]
        preview = work.preview("Open appearance settings then languages")
        check(preview.outcome == "preview" and dict(lab.windows(desk, pid))[hwnd] == initial, "preview")

        def send(text, *expected, ai=False, state="opened"):
            lab.isolated(desk, name)
            before = len(run.events)
            result = work.navigate(text, boundary=boundary, stop=ApprovalStop(), ai=ai)
            rows = [row for row in run.events[before:] if row["event"] == "browser_navigation"]
            check(result.outcome == state, text + " " + result.outcome)
            check([row["action"] for row in rows] == list(expected), "incorrect route")
            check(all(row["status"] == state for row in rows), "partial action")
            titles = dict(lab.windows(desk, pid))
            check(hwnd in titles and "Unexpected action" not in str(titles), "page interaction")
            actions.extend(expected)
            return result

        # The private desktop cannot take foreground. Substitute only its input clock.
        with patch("skyfall.interruption.input_reader", return_value=lambda: boundary):
            send("Open settings then delete history", state="abstain")
            send("Open privacy then languages then accessibility", state="abstain")
            check(dict(lab.windows(desk, pid))[hwnd] == initial, "partial dispatch")
            if app == "Chrome" and os.environ.get("OCU_SWITCH_INTENT") == "1":
                return switch_intent(desk, name, hwnd, session, work, send)
            if app == "Chrome" and os.environ.get("OCU_SWITCH_TRIAL") == "1":
                from skyfall.chrome_status import CHECKS
                expected = "on" if compact else "off"
                with patch.object(session, "model_call", side_effect=AssertionError("unexpected inference")):
                    prompt = "Check Memory Saver and graphics acceleration in Chrome"
                    check("No settings will change" in work.preview(prompt).detail and
                          dict(lab.windows(desk, pid))[hwnd] == initial, "switch preview")
                    first = send(prompt, "performance", "system", ai=True)
                    check("Memory Saver " in first.detail and "Graphics acceleration " in first.detail,
                          "missing comparison")
                    same = send("Check hardware acceleration and background apps in Chrome", "system", state="present")
                    check("Graphics acceleration " in same.detail and "Background apps" in same.detail, "same page")
                    check("acceleration" not in send("Open System", "system", state="present").detail,
                          "unrequested reading")
                    for query, key, label in (("Does Chrome ask where to save downloads?", "downloadprefs", "Download prompt"),
                                              ("Is the Home button on in Chrome?", "appearance", "Home button")):
                        result = send(query, key)
                        value = expected if key == "downloadprefs" else "off"
                        check(label + " " + value.capitalize() in result.detail, label + " wrong state")
                        check(send(query, key, state="present").detail == result.detail, "changed setting")
                    if not compact:
                        previous = "appearance"
                        for key, (section, label, _) in CHECKS.items():
                            result = send("Check " + label + " in Chrome", section,
                                          state="present" if previous == section else "opened")
                            check(label in result.detail and "No settings changed" in result.detail, key)
                            previous = section
                    send("Check Memory Saver and disable it in Chrome", state="abstain")
                    if not compact:
                        import tkinter as tk
                        from contextlib import nullcontext
                        from threading import Event
                        from benchmarks.installed_voice_lab import speech_only
                        from benchmarks.named_window_lab import foreground
                        from benchmarks.voice_lab import chunks, synthesize
                        from skyfall.voice import DEFAULTS, transcribe
                        origin = tk.Tk()
                        try:
                            origin.update()
                            source = origin.winfo_id()
                            with (compiled_helper(run, "SpeechSample") as sample,
                                  compiled_helper(run, "SpeechBridge") as engine, closing(Workspace(session)) as named):
                                speech_only(engine)
                                for words, label, state in (("Is Memory Saver on in Chrome", "Memory Saver", "opened"),
                                                            ("What about Energy Saver", "Energy Saver", "present")):
                                    audio = synthesize(sample, words.lower(), "Zira")
                                    draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                                       Event(), ask=True, browser="named")
                                    check(draft.text == words and not draft.review_only, "switch speech " + label)
                                    with foreground(desk, name, hwnd, source):
                                        reply = named.navigate_named(draft.text, boundary=(100, source), stop=ApprovalStop())
                                    check(reply.outcome == state and label in reply.detail and
                                          named.app_replay == "Check " + label + " in Chrome", "voice reply " + label)
                        finally:
                            origin.destroy()
                check(not any("readmemory" in str(row) or "readgraphics" in str(row) for row in run.events),
                      "switch id in audit")
                run.finish(False)
                return dict(app=app, compact=compact, download_prompt=expected,
                            picked_actions=len(actions), named_speech=0 if compact else 2, model_calls=0)
            if app == "Chrome" and os.environ.get("OCU_SUBPAGES") == "1":
                send("Where can I manage search engines in Chrome?", "engines")
                send("Show me site search shortcuts", "engines", state="present")
                send("Where can I customize fonts in Chrome?", "fonts")
                send("Open customize fonts", "fonts", state="present")
                send("Open site settings", "siteprefs")
                check(not session.router, "unexpected inference")
                run.finish(False)
                return dict(app=app, compact=compact, verified=actions)
            if app == "Chrome" and os.environ.get("OCU_CONTENT_LINKS") == "1":
                from skyfall.voice import CONTENT_QUESTIONS, CONTENT_STATUS
                keys = ("jsprefs", "imageprefs", "popupprefs")
                with patch.object(session, "model_call", side_effect=AssertionError("unexpected inference")):
                    drafts = permission_speech(run, keys, CONTENT_QUESTIONS)
                    checks = permission_speech(run, keys, CONTENT_STATUS)
                    for text, query, key, topic in zip(drafts, checks, keys, ("JavaScript", "images", "popups"), strict=True):
                        check(work.preview(text).outcome == "preview", "content preview")
                        first = send(query, key)
                        check(not send(text, key, state="present").permission_default, "site list read")
                        plain = send("Open " + topic + " settings in Chrome", key, state="present")
                        check(not plain.permission_default, "unrequested content reading")
                        expected = "block" if key == "popupprefs" else "allow"
                        if os.environ.get("OCU_REVERSE_CONTENT") == "1":
                            expected = "allow" if expected == "block" else "block"
                        report = send(query, key, state="present")
                        verb = "allows" if expected == "allow" else "blocks"
                        check(first.permission_default == report.permission_default == expected and
                              first.detail == report.detail and report.detail.startswith("Chrome " + verb + " ") and
                              navigation.CONTENT_NAMES[key].lower() in report.detail.lower(), "content default")
                    check("://" not in json.dumps(run.events), "address in content audit")
                check(not session.router, "unexpected inference")
                if os.environ.get("OCU_LAB_SETTINGS_AI") == "1":
                    from skyfall.navigation import plan
                    for topic, key in zip(("javascript", "images", "popups"), keys, strict=True):
                        text = "Show me website permissions for " + topic
                        check(not plan(text, "chrome.exe"), "expected unfamiliar question")
                        send(text, key, ai=True)
                    model = session.router.row["selected_model"]
                run.finish(False)
                return dict(app=app, verified=actions, speech_checks=4*len(keys), model=model)
            if app == "Chrome" and os.environ.get("OCU_DEVICES") == "1":
                follow_trial = os.environ.get("OCU_PERMISSION_FOLLOW") == "1"
                pair_trial = os.environ.get("OCU_PAIR_CHECK") == "1"
                text = "Check camera and microphone permissions in Chrome"
                with patch.object(session, "model_call", side_effect=AssertionError("unexpected model")):
                    check(work.preview(text).outcome == "preview", "check preview")
                    with patch.dict(config["safety"], max_batch=7):
                        send(text, state="abstain")
                    check(dict(lab.windows(desk, pid))[hwnd] == initial, "budget")
                    from contextlib import nullcontext
                    from threading import Event
                    from benchmarks.installed_voice_lab import speech_only
                    from benchmarks.named_window_lab import foreground
                    from benchmarks.voice_lab import chunks, synthesize
                    from skyfall.voice import DEFAULTS, transcribe

                    with compiled_helper(run, "SpeechSample") as sample, compiled_helper(run, "SpeechBridge") as engine:
                        speech_only(engine)
                        audio = synthesize(sample, text.lower(), "Zira")
                        draft = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                           Event(), ask=True, browser="named")
                        check(draft.text == text and not draft.review_only, "device speech recognition")
                        if pair_trial:
                            query = "Check location and notification permissions in Chrome"
                            audio = synthesize(sample, query.lower(), "Zira")
                            paired = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                                Event(), ask=True, browser="named")
                            check(paired.text == query and not paired.review_only, "paired permission speech")
                        if follow_trial:
                            audio = synthesize(sample, "what about notifications", "Zira")
                            follow = transcribe(engine, lambda: nullcontext(chunks(audio, False)), False, DEFAULTS,
                                                Event(), ask=True, browser="named")
                            check(follow.text == "What about notifications" and not follow.review_only, "follow-up speech")
                    import tkinter as tk
                    origin = tk.Tk()
                    try:
                        origin.update()
                        source = origin.winfo_id()
                        with closing(Workspace(session)) as named:
                            with foreground(desk, name, hwnd, source):
                                report = named.navigate_named(draft.text, boundary=(100, source), stop=ApprovalStop())
                                check(report.outcome == "opened" and not named.pid, "named device navigation "+report.outcome)
                            if follow_trial:
                                with foreground(desk, name, hwnd, source):
                                    reply = named.navigate_named(follow.text, boundary=(100, source), stop=ApprovalStop())
                                    check(reply.outcome == "opened" and
                                          named.app_replay == "Check notification permissions in Chrome", "follow-up replay")
                    finally:
                        origin.destroy()
                    observed = [row["action"] for row in run.events if row["event"] == "browser_navigation"]
                    expected_route = ["cameraprefs", "micprefs"] + (["notificationprefs"] if follow_trial else [])
                    check(observed == expected_route, "named device route")
                    actions.extend(observed)
                    check("Camera Ask" in report.detail and "Microphone Block" in report.detail, "unexpected default")
                    location_blocked = os.environ.get("OCU_LOCATION_BLOCK") == "1"
                    location = "Location Block" if location_blocked else "Location Ask"
                    notification = "Notification Ask" if location_blocked else "Notification Block"
                    if follow_trial:
                        check(notification in reply.detail and "Camera" not in reply.detail, "follow-up default")
                    for device, key, expected, other in (("camera", "cameraprefs", "Camera Ask", "Microphone"),
                                                         ("microphone", "micprefs", "Microphone Block", "Camera"),
                                                         ("location", "locationprefs", location, "Camera"),
                                                         ("notification", "notificationprefs", notification, "Camera")):
                        query = "Check " + device + " permissions in Chrome"
                        check("No permission changes" in work.preview(query).detail, "single device preview")
                        with patch.dict(config["safety"], max_batch=6):
                            one = send(query, key, ai=True)
                        check(expected in one.detail and other not in one.detail, "wrong single default")
                        same = send("Read my " + device + " permissions", key, state="present")
                        check(same.detail == one.detail, "present value")
                        plain = send("Open " + device + " settings", key, state="present")
                        check(expected not in plain.detail, "unrequested device read")
                    if pair_trial:
                        pair = send(paired.text, "locationprefs", "notificationprefs")
                        check(location in pair.detail and notification in pair.detail, "paired defaults")
                        mixed = send("Check microphone and location permissions", "micprefs", "locationprefs")
                        check(location in mixed.detail and "Microphone Block" in mixed.detail, "mixed defaults")
                    send("Open site settings", "siteprefs")
                    reverse = send("Review microphone and camera permissions", "micprefs", "cameraprefs")
                    check(report.detail == reverse.detail, "device order changed readings")
                    send("Check camera and microphone permissions then allow both", state="abstain", ai=True)
                    stop = ApprovalStop()
                    original = runner.run
                    sent = []

                    def interrupt(args, **kwargs):
                        response = original(args, **kwargs)
                        if len(args) >= 6 and args[1:3] == [str(pid), str(hwnd)]:
                            sent.append(args[4])
                            stop.set()
                        return response

                    with patch.object(runner, "run", side_effect=interrupt):
                        try:
                            work.navigate(text, boundary=boundary, stop=stop)
                        except ProbeError as exc:
                            check(str(exc) == "tabs_cancelled", "interruption")
                        else:
                            raise AssertionError("missed stop")
                    check(sent == ["cameraprefs"], "second dispatch after stop")
                    check(all(value not in json.dumps(run.events) for value in
                              ("://", "Microphone Block", "Camera Ask", location, notification)),
                          "private state in audit")
                run.finish(False)
                return dict(verified=actions, interrupted=True, model_calls=0, mixed_defaults=True, speech=True,
                            paired_speech=pair_trial, follow_up=follow_trial)
            if app == "Chrome" and os.environ.get("OCU_PERMISSION_TRIAL") == "1":
                from skyfall.navigation import plan
                from skyfall.voice import SITE_QUESTIONS
                keys = ("cameraprefs", "micprefs", "locationprefs", "notificationprefs")
                with patch.object(session, "model_call", side_effect=AssertionError("unexpected inference")):
                    for text, key in zip(permission_speech(run, keys, SITE_QUESTIONS), keys, strict=True):
                        check(work.preview(text).outcome == "preview", "permission preview")
                        send(text, key)
                requests = (
                    ("Where can I review webcam access for websites in Chrome?", "cameraprefs"),
                    ("Show me sites with permission to use the mic", "micprefs"),
                    ("Show me website requests for geolocation", "locationprefs"),
                    ("Show me website alerts preferences", "notificationprefs"),
                    ("Show me permissions for websites", "siteprefs"),
                )
                for text, key in requests:
                    check(not plan(text, "chrome.exe"), "expected an unfamiliar question")
                    send(text, key, ai=True)
                with patch.object(session, "model_call", side_effect=AssertionError("unexpected model call")):
                    send(requests[0][0], "cameraprefs", ai=True)
                    send("Show me which sites can use my microphone then grant access", state="abstain", ai=True)
                check("webcam" not in json.dumps(run.events), "request in audit")
                check("://" not in json.dumps(run.events), "address in audit")
                model = session.router.row["selected_model"]
                run.finish(False)
                return dict(app=app, compact=compact, verified=actions, model=model, speech_checks=2*len(keys))
            if app == "Chrome":
                send("Open camera settings in Chrome", "cameraprefs")
                send("Where can I manage camera permissions in Chrome?", "cameraprefs", state="present")
                send("Open site settings", "siteprefs")
                send("Open microphone permissions", "micprefs")
                send("Open location settings", "locationprefs")
                send("Open notification permissions", "notificationprefs")
            send("Open " + app + " settings then appearance then download settings", "appearance", "downloadprefs")
            send("Open download settings", "downloadprefs", state="present")
            send("Open languages then privacy", "languages", "privacy")
            if not compact:
                send("Open startup settings then accessibility", "startup", "accessibility")
                send("Open system settings then default browser", "system", "defaultbrowser")
                if app == "Chrome":
                    send("Open memory saver then search engine", "performance", "search")
            check(not session.router, "unexpected inference")
            stop = ApprovalStop()
            native_run = runner.run
            sent = []

            def interrupt(args, **kwargs):
                response = native_run(args, **kwargs)
                if len(args) >= 6 and args[1:3] == [str(pid), str(hwnd)]:
                    sent.append(response.stdout.strip())
                    stop.set()
                return response

            with patch.object(runner, "run", side_effect=interrupt):
                try:
                    work.navigate("Open appearance then extensions", boundary=boundary, stop=stop)
                except ProbeError as exc:
                    check(str(exc) == "tabs_cancelled", "unexpected interruption")
                else:
                    raise AssertionError("did not stop")
            check(sent == [b"opened"], "second dispatch after stop")
            send("Open appearance", "appearance", state="present")
            # Simulate a stale first-step observation on the real browser, without
            # granting a different window or touching the user's physical input.
            with (DispatchGuard(boundary, ApprovalStop()) as guard,
                  compiled_helper(run, "BrowserNav") as program):
                browser = "chrome" if app == "Chrome" else "msedge"
                rejected = subprocess.run([program, str(pid), str(hwnd), browser, "extensions",
                                           guard.signal.key, "privacy"], capture_output=True, timeout=10,
                                          creationflags=subprocess.CREATE_NO_WINDOW)
                check(rejected.returncode == 1 and rejected.stdout.strip() == b"changed", "stale first step")
            if not compact:
                send("Open extensions then privacy settings", "extensions", "privacy")
            if app == "Chrome" and not compact and os.environ.get("OCU_LAB_SETTINGS_AI") == "1":
                query = "Where can I choose where to save downloaded files in Chrome?"
                check(work.preview(query, ai=True).outcome == "preview" and not session.router, "AI preview")
                send(query, "downloadprefs", ai=True)
                model = session.router.row["selected_model"]
            check("://" not in json.dumps(run.events), "address in audit")
    run.finish(False)
    return dict(app=app, compact=compact, sections=len(set(actions) - {"extensions"}),
                interrupted=True, stale_rejected=True, model=model)


if __name__ == "__main__":
    check(os.name == "nt" and branch().startswith("lab/"), "Windows lab only")
    check(set(sys.argv[1:]) <= {"--installed", "--ai", "--permissions", "--devices", "--location-block", "--follow", "--content", "--subpages", "--switches", "--switch-intent"}, "unexpected arguments")
    os.environ["OCU_LAB_SETTINGS_AI"] = "1" if "--ai" in sys.argv else "0"
    os.environ["OCU_PERMISSION_TRIAL"] = "1" if "--permissions" in sys.argv else "0"
    lab.api()
    with TemporaryDirectory(dir=Path("artifacts/runs").resolve()) as tmp:
        from benchmarks.installed_menu_lab import install
        package = install(Path(tmp)/"private", "0.215.0") if "--installed" in sys.argv else None
        if "--switch-intent" in sys.argv:
            os.environ["OCU_SWITCH_INTENT"] = "1"
            print(json.dumps(trial("Chrome", package, False, paths=3)), flush=True)
            raise SystemExit(0)
        if "--switches" in sys.argv:
            os.environ["OCU_SWITCH_TRIAL"] = "1"
            for compact in (True, False):
                print(json.dumps(trial("Chrome", package, compact, paths=3)), flush=True)
            raise SystemExit(0)
        if "--subpages" in sys.argv:
            os.environ["OCU_SUBPAGES"] = "1"
            for compact in (False, True):
                print(json.dumps(trial("Chrome", package, compact, paths=3)), flush=True)
            raise SystemExit(0)
        if "--content" in sys.argv:
            os.environ["OCU_CONTENT_LINKS"] = "1"
            print(json.dumps(trial("Chrome", package, paths=3)), flush=True)
            raise SystemExit(0)
        if {"--devices", "--location-block", "--follow"}.intersection(sys.argv):
            os.environ["OCU_PERMISSION_FOLLOW"] = "1" if "--follow" in sys.argv else "0"
            os.environ["OCU_LOCATION_BLOCK"] = "1" if "--location-block" in sys.argv else "0"
            os.environ["OCU_PAIR_CHECK"] = "1"
            os.environ["OCU_DEVICES"] = "1"
            print(json.dumps(trial("Chrome", package, paths=3)), flush=True)
            raise SystemExit(0)
        if "--permissions" in sys.argv:
            print(json.dumps(trial("Chrome", package, paths=3)), flush=True)
            raise SystemExit(0)
        for app in ("Chrome", "Edge"):
            for compact in (False, True):
                print(json.dumps(trial(app, package, compact, paths=3)), flush=True)

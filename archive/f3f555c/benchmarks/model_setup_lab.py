"""Run setup/models through editor_navigation_lab on a fresh, inactive Windows desktop."""
from pathlib import Path
from threading import Event, get_ident
import time
import tkinter as tk
from unittest.mock import patch

from benchmarks import chrome_lab as lab
from benchmarks.linux_lab import check
from skyfall.config import ROLES, load_config
from skyfall.model_setup import Report, offer_for
from skyfall.preferences import SettingsDialog
from skyfall.probe import probe_row


def exercise(name, home):
    desk = lab.user.GetThreadDesktop(lab.kernel.GetCurrentThreadId())
    lab.isolated(desk, name)
    check(home.name == name and home.resolve() == home and not any(home.iterdir()), "fresh lab home required")
    path = home / "config.local.yaml"
    defaults = load_config(Path("config.yaml"))
    router, vision, planner = ROLES
    offered = offer_for(defaults, vision, {})
    check(offered is not None, "no vision offer fixture")
    calls, errors = [], []
    ui_thread = get_ident()
    waiting, stopped = Event(), Event()

    def synthetic(config, role, root, stop, update, *, download=None):
        if get_ident() == ui_thread:
            errors.append("test blocked Tk")
            return Report("unavailable")
        if root != home / "artifacts":
            errors.append("wrong diagnostics directory")
            return Report("unavailable")
        calls.append((role, download))
        policy = config["roles"][role]
        if len(calls) == 1:
            update("testing", policy["candidates"][0])
            waiting.set()
            if stop.cancelled.wait(5):
                stopped.set()
            return Report("control_cancelled")
        if role == planner:
            return Report("missing")
        if role == vision:
            if download is None:
                return Report("missing", offer=offer_for(config, role, {}))
            update("downloading", download.tag)
            update("progress", (50, 100))
        rows = []
        for rank, tag in enumerate(policy["candidates"][:2 if role == router else 1], 1):
            update("testing", tag)
            row = probe_row(role, tag, rank, policy)
            row.update(status="ok", selected_model=tag if rank == 1 else None, evicted=True,
                       schema_ok=True, vram_spill=False, cold_ms=4000., load_ms=3650.,
                       probe_ms=205. if rank == 1 else 110., resident_bytes=2**31, vram_bytes=2**31)
            rows.append(row)
        return Report("ok", tuple(rows))

    def pump(until=lambda: True):
        deadline = time.monotonic() + 4
        while True:
            root.update()
            check(not errors, "Settings callback failed " + str(errors))
            if until():
                return
            check(time.monotonic() < deadline, "Settings update timed out")
            time.sleep(.01)

    def active(button):
        return button is not None and button.winfo_ismapped() and str(button.cget("state")) != "disabled"

    def press(button):
        check(active(button), "hidden or disabled control")
        button.invoke()
        pump()

    def test_role(role):
        count = len(calls)
        press(card.test)
        pump(lambda: not card.busy)
        check(calls[count:] == [(role, None)], "test must inspect only the chosen role")

    with (patch("socket.socket", side_effect=AssertionError("network")) as network,
          patch("subprocess.Popen", side_effect=AssertionError("launch")) as launch,
          patch("skyfall.ollama.Ollama.call", side_effect=AssertionError("Ollama")) as inference,
          patch("skyfall.model_setup_ui.check_role", synthetic)):
        root = tk.Tk()
        root.report_callback_exception = lambda kind, *_: errors.append(kind.__name__)
        try:
            pump()
            dialog = SettingsDialog(root, defaults, path, artifact_root=home / "artifacts")
            dialog.select("Models")
            pump()
            card = dialog.model_setup
            fields = {role: dialog.fields[role, "candidates"] for role in ROLES}
            original = {role: field.get() for role, field in fields.items()}
            check(not calls and not card.busy and not active(card.action) and set(card.roles) == set(ROLES)
                  and "Test installed" in card.test.cget("text"), "unexpected initial controls")
            press(card.test)
            pump(waiting.is_set)
            check(card.busy and "Stop" in card.test.cget("text") and calls == [(router, None)], "test state")
            check(not active(dialog.save_button) and not any(map(active, card.roles.values())), "busy controls")
            press(card.test)
            pump(lambda: not card.busy)
            check(stopped.is_set() and "stop" in card.status.get().lower() and not active(card.action), "stop")

            press(card.roles[planner])
            test_role(planner)
            check(not active(card.action), "unexpected planner download")
            press(card.roles[vision])
            test_role(vision)
            check(active(card.action) and "Download" in card.action.cget("text")
                  and "GB" in card.action.cget("text"), "download size not disclosed")
            fields[vision].set("fixture:2b, " + original[vision])
            pump()
            if active(card.action):
                press(card.action)
            check(not card.busy and not active(card.action) and len(calls) == 3
                  and "changed" in card.status.get().lower(), "stale download was allowed")
            fields[vision].set(original[vision])
            test_role(vision)
            check(not any(offer for _, offer in calls), "implicit download")
            press(card.action)
            pump(lambda: not card.busy)
            check(calls[4:] == [(vision, offered)] and "ready" in card.status.get().lower(), "download consent")

            press(card.roles[router])
            test_role(router)
            check("Prefer fastest" in card.action.cget("text") and active(card.action)
                  and all(fields[role].get() == original[role] for role in ROLES), "automatic reorder")
            press(card.action)
            first, second, *others = defaults["roles"][router]["candidates"]
            expected = [second, first, *others]
            check(fields[router].get() == ", ".join(expected) and not path.exists(), "unexpected preference write")
            press(dialog.save_button)
            saved = load_config(path)
            check(saved["roles"][router]["candidates"] == expected
                  and all(saved["roles"][r] == defaults["roles"][r] for r in (vision, planner))
                  and len(calls) == 6, "unexpected changes on Save")
            for external in (network, launch, inference):
                external.assert_not_called()
            lab.isolated(desk, name)
            return dict(roles=3, stopped=True, stale_rejected=True, explicit_download=True, explicit_preference=True,
                        saved_to_fixture=True, synthetic_reports=True, network_calls=0)
        finally:
            root.destroy()

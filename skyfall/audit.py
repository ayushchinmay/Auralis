"""Write private diagnostic rows and a separate allowlisted view for human review."""

from datetime import datetime, timezone
import json
import math
from pathlib import Path
import subprocess
from threading import Lock
from uuid import uuid4

from .config import ROLES


def git(*args):
    result = subprocess.run(["git", "-c", "core.fsmonitor=false", *args], capture_output=True,
                            timeout=10, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return result.stdout


def branch():
    try:
        return git("symbolic-ref", "--short", "HEAD").decode().strip()
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return ""


def redacted_diff():
    """Tracked + staged numstat only. No paths, hunk text or external diff programs."""
    try:
        try:
            git("rev-parse", "--verify", "HEAD")
            base = "HEAD"
        except subprocess.CalledProcessError:
            base = "--cached"
        output = git("diff", "--no-ext-diff", "--no-textconv", "--no-renames",
                     "--numstat", "-z", base, "--", ".", ":(exclude)artifacts")
        rows = []
        for item in output.split(b"\0"):
            if not item:
                continue
            added, removed, _ = item.split(b"\t", 2)
            if added.isdigit() and removed.isdigit():
                change = f"+{int(added)} -{int(removed)}"
            else:
                change = "binary"
            rows.append(f"file {len(rows) + 1:02d}   {change}")
        return "\n".join(rows[:40]) or "No tracked changes outside artifacts."
    except (OSError, ValueError, subprocess.SubprocessError):
        return "Git diff unavailable."


STATUS_CODES = frozenset("""
    missing ok ram_budget ram_unavailable remote_disabled missing_completion missing_vision schema_failed
    unknown_residency context_unverified planner_used_gpu spill vram_budget vram_unavailable latency_budget
    unexpected_residency daemon_busy model_preparing model_draining eviction_failed unavailable http_error oversize_reply
    bad_reply bad_inventory model_changed probe_busy pull_failed degraded complete failed inventory
    disk_unknown disk_budget setup_changed no_match
    invalid_decision invalid_observation no_router wrong
    windows_required native_incomplete native_blocked native_build_failed native_failed
    native_timeout native_unavailable native_password native_unverified native_grounding
    native_overlay native_cancelled native_barge_in native_repeat native_postcondition
    native_invoke native_stale native_target native_owner native_bounds native_post
    tabs_cancelled tabs_stale tabs_stale_after tabs_postcondition tabs_window
    tabs_ambiguous_strip tabs_protected tabs_provider tabs_input_unavailable tabs_hidden tabs_ocr tabs_unnamed
    tabs_unverified tabs_invalid_request tabs_preview_only atspi_unavailable tabs_replay_stale tabs_sequence
    control_query control_provider control_budget control_cancelled control_stale ambiguous stale hidden scheduled guide
    found crop_blocked crop_stale no_vision labels_missing
    filter_window filter_control filter_protected filter_ambiguous filter_stale filter_cancelled
    filter_hidden filter_occupied filter_request filter_count filter_selection filter_no_match
    filter_identity filter_postcondition filter_expired filter_provider
    voice_engine voice_device voice_cancelled draft timeout empty
    view_window view_control view_ambiguous view_missing view_stale view_request view_provider
    view_budget view_hidden view_expired view_postcondition
    interrupted incomplete workflow_unchanged abstain out_of_range unchanged verified observed preview suggestion sequence
    photo_request photo_count photo_changed photo_stale photo_restored photo_declined
    document_text document_name document_exists document_stale document_folder document_writer document_unverified
    page_outline page_browser
""".split())


LINUX_TAB_METRICS = ("linux_tab_ms", "linux_batch_ms", "linux_motion_ms", "linux_escape_ms", "linux_focus_ms")


def public_row(row):
    """Build from scratch. Even config-supplied local tag names may be private."""
    public = {}
    if row.get("event") in ("probe", "pull", "summary", "fixture", "routing", "uia", "native_guards", "ink",
                            "tabs", "ask", "ask_lab", "ask_ground", "ask_filter", "control", "control_lab", "control_replay",
                            "reaction", "interrupt_lab", "workflow",
                            "crop", "ocr", "roi", "ocr_lab", "vision_lab", "batch", "guard_lab", "advice_lab",
                            "labels", "label_lab", "filter", "filter_lab", "search_lab", "search_variant",
                          "voice", "voice_lab", "endpoint_lab", "linux_lab", "linux_tabs_lab", "views", "view_lab",
                         "photos", "tour", "document", "inventory", "browser_navigation", "editor_navigation", "application",
                         "chrome_appearance", "code_appearance", "menu_appearance", "sudoku", "rule_play", "tree_navigation",
                         "windows_settings", "explorer_navigation"):
        public["event"] = row["event"]
    if row.get("role") in ROLES:
        public["role"] = row["role"]
    status = row.get("status")
    public["status"] = status if isinstance(status, str) and status in STATUS_CODES else "unknown"
    if public.get("event") in ("browser_navigation", "editor_navigation", "application", "tree_navigation"):
        # Omit which app and which section the user opened from the shared packet.
        public["status"] = "verified" if status in ("present", "opened") else "incomplete"
    if public.get("event") in ("chrome_appearance", "code_appearance", "menu_appearance"):
        public["status"] = "verified" if status in ("present", "changed", "undone") else "incomplete"
    if public.get("event") in ("windows_settings", "explorer_navigation"):
        public["status"] = "verified" if status == "verified" else "incomplete"
    if public.get("event") == "sudoku":
        public["status"] = ("verified" if status in ("solved", "repaired", "corrected", "filled", "undone", "complete",
                                                      "checked", "hint", "mistake")
                            else "preview" if status in ("unique", "restore") else "incomplete")
    if public.get("event") == "rule_play":
        public["status"] = "verified" if status in ("handoff", "undone") else "incomplete"
    if public.get("event") == "inventory" and type(row.get("matches")) is int and 0 <= row["matches"] <= 32:
        public["matches"] = row["matches"]
    if row.get("event") == "probe":
        for key in ("rank", "num_ctx", "cold_ms", "probe_ms", "load_ms"):
            value = row.get(key)
            public[key] = value if type(value) in (float, int) and 0 <= value < 1e9 else None
        for key in ("schema_ok", "vram_spill"):
            public[key] = row[key] if type(row.get(key)) is bool else None
        if row.get("residency_at_unload") is True and public["vram_spill"] is not None:
            public["residency_at_unload"] = True
        if row.get("cuda_restart") is True:
            public["cuda_restart"] = True
        if row.get("resident_router") is True and public.get("role") == "roi_grounder":
            public["resident_router"] = True
        if type(row.get("evicted")) is bool:
            public["evicted"] = row["evicted"]
            ms = row.get("eviction_ms")
            if row["evicted"] and type(ms) in (float, int) and 0 <= ms < 1e6:
                public["eviction_ms"] = ms
        public["selected_model"] = public["rank"] if row.get("selected_model") else None
    if row.get("event") in ("routing", "uia"):
        keys = (("case", "generate_ms", "decision_ms") if row["event"] == "routing"
                else ("step", "tree_ms", "action_ms", "end_to_end_ms"))
        for key in keys:
            value = row.get(key)
            if type(value) in (float, int) and 0 <= value < 1e9:
                public[key] = value
    if public.get("event") == "ask_filter" and public["status"] == "verified":
        for key in ("filter_start_ms", "filter_reuse_ms"):
            if type(row.get(key)) in (float, int) and 0 < row[key] < 120000:
                public[key] = row[key]
    if public.get("event") in ("ask", "ask_lab", "ask_ground"):
        key = {"ask": "ask_ms", "ask_lab": "interpret_ms", "ask_ground": "ground_ms"}[public["event"]]
        if type(row.get(key)) in (float, int) and 0 <= row[key] < 1e9:
            public[key] = row[key]
        if public["event"] != "ask":
            if type(row.get("case")) is int and 1 <= row["case"] <= 1000:
                public["case"] = row["case"]
            for field in ("ai", "abstained"):
                if type(row.get(field)) is bool:
                    public[field] = row[field]
    if public.get("event") == "tabs" and public["status"] == "verified":
        ms = row.get("tab_ms")
        if type(ms) in (float, int) and 0 <= ms < 1e9:
            public["tab_ms"] = ms
    if public.get("event") in ("batch", "workflow"):
        total, completed = row.get("steps"), row.get("completed")
        if type(total) is int and type(completed) is int and 0 <= completed <= total <= 16:
            public.update(steps=total, completed=completed)
            workflow = public["event"] == "workflow"
            if workflow and row.get("hint") in ("scheduled", "preview", "missing", "ambiguous", "stale", "hidden"):
                public["hint"] = row["hint"]
            key = "workflow_ms" if workflow else "batch_ms"
            ms = row.get(key)
            if (public["status"] == "verified" and total == completed and total >= (1 if workflow else 2)
                    and type(ms) in (float, int) and 0 < ms < 1e9):
                public[key] = ms
                public["replayed"] = row.get("replayed") is True
    if public.get("event") == "guard_lab" and public["status"] == "verified":
        for key in ("stop_ms", "signal_ms"):
            ms = row.get(key)
            if type(ms) in (float, int) and 0 < ms < 10000:
                public[key] = ms
    if public.get("event") == "advice_lab":
        for field, limit in (("case", 1000), ("repeat", 3)):
            if type(row.get(field)) is int and 0 < row[field] <= limit:
                public[field] = row[field]
        for field in ("abstained", "sensitive", "flagged"):
            if type(row.get(field)) is bool:
                public[field] = row[field]
        ms = row.get("advice_ms")
        if type(ms) in (int, float) and 0 < ms < 1e9:
            public["advice_ms"] = ms
    if public.get("event") in ("linux_lab", "linux_tabs_lab") and public["status"] == "verified":
        keys = LINUX_TAB_METRICS if public["event"] == "linux_tabs_lab" else ("guide_ms", "dismiss_ms")
        for key in keys:
            ms = row.get(key)
            if type(ms) in (float, int) and 0 < ms < 10000:
                public[key] = ms
    if public.get("event") in ("views", "view_lab"):
        total, completed = row.get("steps"), row.get("completed")
        if type(total) is int and type(completed) is int and 0 <= completed <= total <= 4:
            public.update(steps=total, completed=completed)
        for key in ("view_ms", "view_turn_ms", "view_ai_ms", "view_replay_ms"):
            ms = row.get(key)
            if type(ms) in (float, int) and 0 < ms < 120000:
                public[key] = ms
        if public.get("event") == "view_lab" and "view_ai_ms" in public:
            if type(row.get("case")) is int and 1 <= row["case"] <= 100:
                public["case"] = row["case"]
            for key in ("positive", "abstained"):
                if type(row.get(key)) is bool:
                    public[key] = row[key]
    if public.get("event") in ("control_lab", "label_lab"):
        ms = row.get("lookup_ms")
        if type(ms) in (float, int) and 0 <= ms < 1e9:
            public["lookup_ms"] = ms
    if public.get("event") in ("filter", "filter_lab") and public["status"] == "verified":
        ms = row.get("filter_ms")
        if type(ms) in (float, int) and 0 < ms < 1e9:
            public["filter_ms"] = ms
    if public.get("event") in ("search_lab", "search_variant"):
        for key in ("ai", "abstained", "term_ok", "position_ok"):
            if type(row.get(key)) is bool:
                public[key] = row[key]
        for key in ("plan_ms", "search_ms"):
            ms = row.get(key)
            if type(ms) in (float, int) and 0 <= ms < 1e9:
                public[key] = ms
    if public.get("event") == "summary" and type(row.get("pause_ms")) is int and 0 <= row["pause_ms"] <= 5000:
        public["pause_ms"] = row["pause_ms"]
        for key in ("fresh", "challenge"):
            if type(row.get(key)) is bool:
                public[key] = row[key]
    if public.get("event") == "voice_lab":
        for key in ("positive", "abstained", "paced", "streaming"):
            if type(row.get(key)) is bool:
                public[key] = row[key]
        for key in ("after_speech_ms", "finish_ms", "turn_ms"):
            value = row.get(key)
            if type(value) in (int, float) and 0 <= value <= 30000:
                public[key] = value
    if public.get("event") == "endpoint_lab":
        wait = row.get("silence_ms")
        items = row.get("rows")
        if (type(wait) is int and wait in (440, 520) and type(items) is list and len(items) == 30
                and all(type(item) is dict and type(item.get("no_end")) is bool and
                        type(item.get("cut_off")) is bool for item in items)):
            early = sum(item["cut_off"] for item in items)
            misses = sum(item["no_end"] for item in items)
            public.update(silence_ms=wait, early=early, missed=misses, status="wrong" if early or misses else "ok")
    if public.get("event") in ("ocr_lab", "vision_lab"):
        key = "ocr_turn_ms" if public["event"] == "ocr_lab" else "vision_turn_ms"
        if key == "vision_turn_ms" and "vision_reuse_ms" in row and key not in row:
            key = "vision_reuse_ms"
        ms = row.get(key)
        if type(ms) in (float, int) and 0 < ms < 1e9:
            public[key] = ms
    if public.get("event") == "control_replay":
        for key in ("first_lookup_ms", "replay_ms"):
            ms = row.get(key)
            if type(ms) in (float, int) and 0 <= ms < 1e9:
                public[key] = ms
    if public.get("event") == "reaction" and public["status"] == "verified":
        ms = row.get("reaction_ms")
        if type(ms) in (float, int) and 0 < ms < 10000:
            public["reaction_ms"] = ms
    if public.get("event") == "interrupt_lab" and public["status"] == "verified":
        for key in ("esc_ms", "mouse_ms"):
            ms = row.get(key)
            if type(ms) in (float, int) and 0 < ms <= 1500:
                public[key] = ms
    if public.get("event") == "summary" and type(row.get("trials")) is int and 1 <= row["trials"] <= 100:
        public["trials"] = row["trials"]
    return public


def timings(events):
    """Nearest-rank percentiles. Never mix cold probes and warm decisions."""
    rows = [public_row(event) for event in events]
    stats = {}
    for key in ("generate_ms", "decision_ms", "tree_ms", "action_ms", "end_to_end_ms", "tab_ms",
                "lookup_ms", "first_lookup_ms", "replay_ms", "reaction_ms", "esc_ms", "mouse_ms",
                "ocr_turn_ms", "vision_turn_ms", "vision_reuse_ms", "batch_ms", "stop_ms", "signal_ms", "guide_ms", "dismiss_ms",
                "filter_ms", "plan_ms", "search_ms", "after_speech_ms", "finish_ms", "turn_ms",
                "view_ms", "view_turn_ms", "view_ai_ms", "view_replay_ms", "interpret_ms", "ground_ms",
                "filter_start_ms", "filter_reuse_ms", "workflow_ms", *LINUX_TAB_METRICS):
        values = sorted(r[key] for r in rows if key in r)
        if values:
            stats[key] = {"n": len(values), "correct": sum(r["status"] in ("ok", "verified") for r in rows if key in r),
                          "first": next(r[key] for r in rows if key in r),
                          "p50": values[math.ceil(len(values) * .5) - 1],
                          "p95": values[math.ceil(len(values) * .95) - 1]}
    return stats


def packet(events):
    rows = [public_row(event) for event in events]
    lines = ["# Open Computer Use critic packet", "",
             "Review rejected routes, schema failures, latency and missing safety evidence.",
             "Local review only. Inspect before sharing. Candidate numbers refer to config order.",
             "A dash denotes an unavailable measurement.", "", "## Probe timings", "",
             "| Role | Rank | Cold ms | Load ms | Warm ms | Spill | Schema | Result | Selected | Evicted | Release ms |",
             "| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- | --- | ---: |"]
    for row in rows:
        if row.get("event") == "probe":
            cells = [row.get(k) for k in ("role", "rank", "cold_ms", "load_ms", "probe_ms",
                                          "vram_spill", "schema_ok", "status", "selected_model",
                                          "evicted", "eviction_ms")]
            if row.get("residency_at_unload"):
                cells[5] = str(cells[5]) + " (at unload)"
            lines.append("| " + " | ".join("-" if v is None else str(v) for v in cells) + " |")
    if any(r.get("cuda_restart") for r in rows):
        lines += ["", "The router repeated a cold probe after restarting its private CUDA server."]
    if any(r.get("resident_router") for r in rows):
        lines += ["", "A vision check used the session's resident router. Cold timing is omitted for that check."]
    if not any(r.get("event") == "probe" for r in rows):
        lines += ["", "No candidate measurements for this run."]
    if metrics := timings(events):
        lines += ["", "## Latency by stage", "",
                  "| Stage | Samples | Correct | First ms | p50 ms | p95 ms |",
                  "| --- | ---: | ---: | ---: | ---: | ---: |"]
        for key, m in metrics.items():
            lines.append(f"| {key} | {m['n']} | {m['correct']} | {m['first']} | {m['p50']} | {m['p95']} |")
        if "end_to_end_ms" in metrics:
            lines += ["", "End-to-end samples include only expected, verified button actions.",
                      "Abstentions and mismatches count in routing accuracy. Model load precedes the sample."]
        if "replay_ms" in metrics:
            lines += ["", "First lookup and replay use the same independently verified positive cases.",
                      "Replay starts after model release and repeats accessibility checks."]
    lines += ["", "## Grounding", ""]
    if any(r.get("event") in ("crop", "ocr", "roi", "ocr_lab", "vision_lab") for r in rows):
        lines.append("Window crop requested. Pixels, labels, OCR content and coordinates omitted.")
        if any(r.get("event") in ("ocr_lab", "vision_lab") for r in rows):
            lines.append("Offscreen synthetic labels only. Each timed turn starts after crop review. "
                         "Vision trials force an OCR miss. Fresh calls include unload. Reuse runs after eviction.")
    else:
        lines.append("No window crop events recorded.")
    for row in rows:
        if row.get("event") == "summary" and "trials" in row:
            verified = sum("reaction_ms" in sample for sample in rows)
            lines.append(f"- Reaction run {row['status']} — {verified}/{row['trials']} verified.")
            lines.append("- Target update through the button handler in the offscreen fixture. Only verified trials enter percentiles.")
    if any("esc_ms" in row and "mouse_ms" in row for row in rows):
        lines.append("- Cancellation uses synthetic fixture messages, timed from posting the second Esc or a mouse press through rejection of a queued action.")
    if any(r.get("event") == "tabs" for r in rows):
        lines.append("- Tab metadata only. Names, page content and process IDs omitted.")
    if any(r.get("event") == "ask" for r in rows):
        lines.append("- Ask previews omit the request, selected app, filter term, labels and destinations.")
    if any(r.get("event") == "ask_lab" for r in rows):
        lines.append("- Synthetic request interpretation only. Includes refusals. No desktop execution.")
    if any(r.get("event") == "ask_ground" for r in rows):
        lines.append("- Offscreen accessibility previews. Includes routing and opening each required helper. "
                     "Independent checks and human review excluded. No approval issued.")
    if any(r.get("event") == "ask_filter" for r in rows):
        lines.append("- Paired filter previews on an offscreen list with fresh observations in both cases. "
                     "First use includes compilation and process startup. No filter was applied.")
    if any(r.get("event") == "batch" for r in rows):
        lines.append("- Batch time includes inter-step pauses. Interrupted sequences count verified steps only.")
    if any(r.get("event") == "workflow" for r in rows):
        lines.append("- Mixed sequences count verified changes. Times include checks, pauses and any final lookup. "
                     "A scheduled hint can still disappear before painting.")
    if any(r.get("event") == "guard_lab" for r in rows):
        lines.append("- Synthetic timestamp changes during pauses and manual stop signals during native checks. "
                     "Times end after the helper clears the queue. Physical-device latency is unmeasured.")
    advice = [r for r in rows if r.get("event") == "advice_lab"]
    if advice:
        correct = sum(r["status"] == "ok" for r in advice)
        refusals = sum(r.get("abstained", False) for r in advice)
        lines.append(f"- First proposals on synthetic accessibility data — {correct}/{len(advice)} correct, "
                     f"including {refusals} refusals in the denominator. No commands executed.")
    if any(r.get("event") in ("control", "control_lab") for r in rows):
        lines.append("- Read-only control lookup. Requests, labels, shortcuts, geometry and process IDs omitted.")
    if any(r.get("event") == "linux_lab" for r in rows):
        lines.append("- Private Xvfb fixture. Guide time ends when X11 maps the overlay. "
                     "Dismissal ends when the popup disappears. Animation time is excluded.")
    if any(r.get("event") == "linux_tabs_lab" for r in rows):
        lines.append("- Private Xvfb and GTK. Tab times include preview, automatic approval and verification. "
                     "Synthetic interference follows the first verified step. No physical input timing.")
    if any(r.get("event") in ("views", "view_lab") for r in rows):
        lines.append("- Reviewed display preferences. Window, checkbox names and values omitted.")
    if any(r.get("event") == "photos" for r in rows):
        lines.append("- Photo numbering or recovery. Paths, names, instructions and fingerprints omitted.")
    if any(r.get("event") == "document" for r in rows):
        lines.append("- New document. Requests, drafts, filenames and destinations omitted.")
    if any(r.get("event") == "tour" for r in rows):
        lines.append("- Read-only numbered hints. Control labels, window identity and positions omitted.")
    if any(r.get("event") in ("labels", "label_lab") for r in rows):
        lines.append("- Reviewed control labels used for local inference. Contents and selected elements omitted.")
    if any(r.get("event") == "filter" for r in rows):
        lines.append("- Reviewed Windows list navigation. Timed operations begin after confirmation.")
    if any(r.get("event") == "voice" for r in rows):
        lines.append("- Voice can draft a request only. Audio, transcripts and live timings are omitted.")
    speech = [r for r in rows if r.get("event") == "voice_lab"]
    if speech:
        good = sum(r["status"] == "verified" for r in speech)
        detected = sum(r.get("streaming") is True and r.get("positive") is True for r in speech)
        count = sum(r.get("positive") is True for r in speech)
        lines.append(f"- Synthetic voice requests — {good}/{len(speech)} correct, including expected refusals. "
                     f"Speech detected before closing the pipe in {detected}/{count} positive trials. "
                     "No microphone, model service or desktop action.")
        lines.append("- After speech measures the audio tail. Finish measures recognition shutdown after the "
                     "endpoint. Turn includes helper startup. Only paced runs use real-time delivery.")
    for wait in (520, 440):
        clips = [r for r in rows if r.get("event") == "endpoint_lab" and r.get("silence_ms") == wait]
        if clips:
            lines.append(f"- {wait} ms endpoint — {len(clips)*30} speech replays, "
                         f"{sum(r['early'] for r in clips)} early stops, {sum(r['missed'] for r in clips)} missed ends.")
    if any(r.get("event") == "filter_lab" for r in rows):
        lines.append("- Disposable list, from preview through selection. Independent restore check outside the timer.")
    searches = [r for r in rows if r.get("event") in ("search_lab", "search_variant")]
    if searches:
        correct = sum(r["status"] == "verified" for r in searches)
        kind = "varied requests" if searches[0]["event"] == "search_variant" else "one repeated request"
        lines.append(f"- Three-step WPF search, {kind} — {correct}/{len(searches)} verified. "
                     "Timing starts before planning and ends after native checks or abstention. "
                     "Model setup and independent scoring are outside the timer.")
        for r in rows:
            if "pause_ms" in r:
                lines.append(f"- Pause between steps — {r['pause_ms']} ms.")
    native = sum(r.get("event") == "uia" and r["status"] == "ok" for r in rows)
    if native:
        lines.append(f"- Verified Windows UIA fixture actions — {native}")
    if any(r.get("event") == "native_guards" and r["status"] == "ok" for r in rows):
        lines.append("- Native fixture passed password, overlay, double-Esc and mouse cancellation checks.")
    if any(r.get("event") == "ink" and r["status"] == "ok" for r in rows):
        lines.append("- Offscreen layer passed hit testing, focus and expiry checks.")
    for key, label in (("tree", "Accessibility tree"), ("shortcut", "Shortcut"), ("roi", "ROI")):
        count = sum(e.get("event") == "fixture" and e.get("route") == key for e in events)
        if count:
            lines.append(f"- {label} fixture hits — {count}")
    images = sum(r.get("role") == "roi_grounder" and
                 (r.get("cold_ms") is not None or r.get("probe_ms") is not None) for r in rows)
    lines += [f"- Vision probes using a synthetic crop — {images}", "",
              "## Redacted run.jsonl slice", "", "```jsonl",
              *(json.dumps(r, separators=(",", ":")) for r in rows[-12:]), "```", "",
              "## Redacted diff", "",
              "Up to 40 tracked files against HEAD, or the initial index. Paths and text omitted.",
              "", "```text", redacted_diff(), "```", ""]
    return "\n".join(lines)


class Run:
    def __init__(self, root=Path("artifacts")):
        self.root = root
        now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.directory = root / "runs" / f"{now}-{uuid4().hex[:8]}"
        self.directory.mkdir(parents=True, exist_ok=False)
        self.events = []
        self._lock = Lock()

    def emit(self, row):
        with self._lock:
            with (self.directory / "run.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, allow_nan=False) + "\n")
            self.events.append(row)

    def finish(self, publish):
        report = packet(self.events)
        (self.directory / "critic_packet.md").write_text(report, encoding="utf-8")
        if publish:
            (self.root / "critic_packet.md").write_text(report, encoding="utf-8")

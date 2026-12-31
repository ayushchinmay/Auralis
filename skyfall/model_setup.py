"""Explicit, one-role diagnostics and missing-model setup. No desktop input."""
from copy import deepcopy
from dataclasses import dataclass

from .audit import Run
from .config import ROLES, validate_config
from .local import panel_client
from .model_storage import free_disk
from .ollama import Ollama, ProbeError, admitted, check_model_stop
from .probe import ABORT, available_budget, budget, probe_row, verified_candidate


# Approximate decimal GB from the Ollama tag pages. Only used for
# disclosure and preflight. The installed manifest and live GPU checks win.
SIZES = {"ahmadwaqar/holo-3.1:4b-q4": 3.7, "qwen3.5:4b": 4.0, "qwen3.5:2b": 3.1, "qwen3-vl:4b": 3.3, "qwen3-vl:4b-instruct": 3.3, "gemma4:e4b": 9.5}
_RESERVE = 2 * 1024**3


@dataclass(frozen=True, repr=False)
class Offer:
    role: str
    tag: str
    url: str
    candidates: tuple


@dataclass(frozen=True, repr=False)
class Report:
    status: str
    rows: tuple = ()
    offer: Offer | None = None

    @property
    def fastest(self):
        if self.status == "ok":
            passing = (row for row in self.rows if row["status"] == "ok" and row.get("evicted") is True)
            row = min(passing, key=lambda r: r["probe_ms"], default=None)
            return row["candidate"] if row else None


def offer_for(config, role, tags):
    policy = config["roles"][role]
    ranked = tuple(policy["candidates"])
    first = ranked[0]
    if (role not in ("reflex_router", "roi_grounder") or policy["allow_pull"] is not True
            or config["ollama"]["pull_policy"] != "first_if_role_missing"
            or any(name in tags for name in ranked) or first not in SIZES
            or SIZES[first] * 10**9 > budget(config["hardware"], "vram")):
        return None
    return Offer(role, first, config["ollama"]["url"], ranked)


def _capacity(service, config, offer):
    if offer:
        with service.memory_source() as read:
            free = read() if read else None
        if type(free) is not int or not 0 <= free < 2**50:
            raise ProbeError("vram_unavailable")
        if SIZES[offer.tag] * 10**9 > available_budget(config["hardware"], "vram", free):
            raise ProbeError("vram_budget")
    return offer


def download_missing(service, config, role, offer, emit, update):
    from .model_download import pull_model
    if type(offer) is not Offer or offer_for(config, role, service.models("tags")) != offer:
        raise ProbeError("setup_changed")
    _capacity(service, config, offer)
    if free_disk() < SIZES[offer.tag] * 10**9 + _RESERVE:
        raise ProbeError("disk_budget")
    if service.models("ps"):
        raise ProbeError("daemon_busy")
    if offer_for(config, role, service.models("tags")) != offer:
        raise ProbeError("setup_changed")
    check_model_stop()
    update("downloading", offer.tag)

    def progress(done, total):
        if free_disk() < total - done + _RESERVE:
            raise ProbeError("disk_budget")
        update("progress", (done, total))

    try:
        pull_model(service, offer.tag, progress)
        check_model_stop()
        installed = service.models("tags")
        model = installed.get(offer.tag)
        if not model or model.get("remote_host") or model.get("remote_model"):
            raise ProbeError("pull_failed")
    except ProbeError as exc:
        emit(dict(event="pull", role=role, status=str(exc)))
        raise
    emit(dict(event="pull", role=role, status="ok"))
    return installed


def inspect_role(config, role, run, update, *, download=None):
    """Check every installed candidate for this role in rank order. Never infer consent."""
    validate_config(config)
    if role not in ROLES:
        raise ProbeError("invalid_role")
    policy = config["roles"][role]
    settings = config["ollama"]
    private = settings.get("windows_private_diagnostics") is True
    source = panel_client(settings) if private else None
    rows = []
    selected = None
    with admitted(None if private else Ollama(settings), run.directory.parent, source) as client:
        if client.models("ps"):
            raise ProbeError("daemon_busy")
        installed = (client.models("tags") if download is None
                     else download_missing(client, config, role, download, run.emit, update))
        for rank, tag in enumerate(policy["candidates"], 1):
            check_model_stop()
            row = probe_row(role, tag, rank, policy)
            if tag in installed:
                update("testing", tag)
                try:
                    with verified_candidate(client, config, row, installed[tag]) as (status, _):
                        row["status"] = status
                    check_model_stop()
                    if status == "ok" and row.get("evicted") is not True:
                        raise ProbeError("eviction_failed")
                except ProbeError as exc:
                    row["status"] = str(exc)
                    if str(exc) in ABORT:
                        run.emit(row)
                        raise
                if row["status"] == "ok" and selected is None:
                    selected = row["selected_model"] = tag
                rows.append(row)
            run.emit(row)
        check_model_stop()
        if client.models("ps"):
            raise ProbeError("daemon_busy")
        if not rows:
            return Report("missing", offer=_capacity(client, config, offer_for(config, role, installed)))
        return Report("ok" if selected else "no_match", tuple(rows))


def check_role(config, role, root, stop, update, *, download=None):
    """Own the diagnostic lifecycle on a non-Tk thread, including release after Stop."""
    run = Run(root)
    try:
        with stop:
            stop.check()
            report = inspect_role(deepcopy(config), role, run, update, download=download)
            stop.check()
    except ProbeError as exc:
        report = Report(str(exc))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError):
        report = Report("unavailable")
    choices = dict.fromkeys(ROLES)
    if report.status == "ok":
        choices[role] = next(r["selected_model"] for r in report.rows if r["selected_model"])
    run.emit(dict(event="summary", status="complete" if report.status == "ok" else report.status,
                  selected_model=choices))
    run.finish(False)
    return report

"""Cold and warm structured-output probes. No desktop observations enter this module."""

import base64
from contextlib import contextmanager, nullcontext
import json
import os
import struct
import time
import zlib

from .config import ROLES, unique_keys
from .ollama import ProbeError, check_model_stop, exclusive_turn, generate, record_residency, require_identity


SMOKE_SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}},
    "required": ["ok"],
    "additionalProperties": False,
}
MIB = 1024**2
ABORT = {"daemon_busy", "eviction_failed", "unavailable", "control_cancelled",
         "unexpected_residency", "bad_inventory", "vram_unavailable", "model_changed"}


def probe_row(role, tag, rank, policy):
    return dict(event="probe", role=role, rank=rank, candidate=tag,
                num_ctx=policy["num_ctx"], selected_model=None, status="missing",
                cold_ms=None, probe_ms=None, load_ms=None, vram_spill=None,
                schema_ok=None)


def inventory(client, config):
    """Read policy matches in priority order. No admission, pulls or generation."""
    rows = client.models("tags")
    return {role: [tag for tag in config["roles"][role]["candidates"] if tag in rows
                   and not rows[tag].get("remote_host") and not rows[tag].get("remote_model")]
            for role in ROLES}


def synthetic_roi():
    """A 64px monochrome PNG for exercising the vision input path offline."""
    def chunk(name, data):
        return (struct.pack(">I", len(data)) + name + data
                + struct.pack(">I", zlib.crc32(name + data)))

    header = struct.pack(">IIBBBBB", 64, 64, 8, 0, 0, 0, 0)
    rows = (b"\x00" + b"\xff" * 64) * 64
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
           + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    return base64.b64encode(png).decode("ascii")


def smoke_ok(response):
    try:
        value = json.loads(response["response"], object_pairs_hook=unique_keys)
    except (ValueError, TypeError, KeyError, RecursionError):
        return False
    return (response.get("done") is True and isinstance(value, dict)
            and set(value) == {"ok"} and value["ok"] is True)


def budget(hardware, kind):
    return (hardware[f"{kind}_mib"] - hardware[f"{kind}_reserve_mib"]) * MIB


def available_budget(hardware, kind, free):
    ceiling = budget(hardware, kind)
    if type(free) is int:
        ceiling = min(ceiling, max(0, free - hardware[f"{kind}_reserve_mib"] * MIB))
    return ceiling


def gpu_budget(client, config, free=None):
    if free is None:
        free = getattr(client, "free_vram", None)
    return available_budget(config["hardware"], "vram", free)


def check_planner_ram(client, config, row, size, *, resident):
    read = getattr(client, "read_free_ram", None)
    if read is None:
        return
    free = read()
    if type(free) is not int or not 0 <= free < 2**63:
        raise ProbeError("ram_unavailable")
    hardware = config["hardware"]
    if resident:
        # The OS has already accounted for the loaded model.
        row["min_free_ram_resident_bytes"] = min(row.get("min_free_ram_resident_bytes", free), free)
        if free < hardware["ram_reserve_mib"] * MIB:
            raise ProbeError("ram_budget")
    else:
        row["free_ram_before_bytes"] = free
        if size > available_budget(hardware, "ram", free):
            raise ProbeError("ram_budget")


def sample_vram(client, row, config, *, resident):
    read = getattr(client, "read_free_vram", None)
    if read is None:
        # A private server's startup sample and the configured GPU size are
        # not evidence of free memory at the time of loading or inference.
        if os.name == "nt" or getattr(client, "telemetry_seen", False) is True:
            raise ProbeError("vram_unavailable")
        return
    free = read()
    if type(free) is not int or not 0 <= free < 2**50:
        raise ProbeError("vram_unavailable")
    client.telemetry_seen = True
    if resident:
        # The resident model is already charged to the board. Check only the reserve.
        row["min_free_resident_bytes"] = min(row.get("min_free_resident_bytes", free), free)
        if free < config["hardware"]["vram_reserve_mib"] * MIB:
            raise ProbeError("vram_budget")
    else:
        row["free_before_bytes"] = free


class ModelFootprints:
    """Short-lived VRAM prefilter for repeated turns in one desktop session."""

    def __init__(self):
        self._samples = {}

    def _key(self, client, row, digest):
        return row["role"], row["candidate"], digest, row["num_ctx"], client.private_cuda

    def observe(self, client, row, digest):
        # Only called after validating identity, byte counts and actual context.
        # CPU-only placement may indicate failed CUDA discovery.
        if not row["vram_bytes"]:
            return
        key = self._key(client, row, digest)
        size = row["resident_bytes"]
        now = time.monotonic()
        old, expiry = self._samples.pop(key, (0, 0))
        if expiry > now and old >= size:
            size = old
        else:
            expiry = now + 600
        self._samples[key] = size, expiry
        if len(self._samples) > 32:
            self._samples.pop(next(iter(self._samples)))

    def required(self, client, row, digest, disk):
        key = self._key(client, row, digest)
        size, expiry = self._samples.get(key, (0, 0))
        if time.monotonic() >= expiry:
            self._samples.pop(key, None)
            return disk
        row["prior_resident_bytes"] = size
        return max(size, disk)


def check_residency(client, row, config, digest, *, footprints=None):
    tag = row["candidate"]
    require_identity(client.models("tags").get(tag), digest)
    running = client.models("ps")
    if set(running) != {tag}:
        raise ProbeError("unexpected_residency")
    model = running[tag]
    require_identity(model, digest)
    if not record_residency(row, model):
        return "unknown_residency"
    size, gpu = row["resident_bytes"], row["vram_bytes"]
    if type(model.get("context_length")) is not int or model["context_length"] != row["num_ctx"]:
        return "context_unverified"
    # Once observed, a later context mismatch can indicate a different runner
    # under the same tag and digest. Do not reset this on a failed recheck.
    row["context_verified"] = True
    if row["role"] == "planner_critic":
        if gpu != 0:
            return "planner_used_gpu"
        if size > available_budget(config["hardware"], "ram", row.get("free_ram_before_bytes")):
            return "ram_budget"
        check_planner_ram(client, config, row, size, resident=True)
    else:
        if footprints is not None:
            footprints.observe(client, row, digest)
        if gpu < size or gpu > gpu_budget(client, config, row.get("free_before_bytes")):
            return "spill" if gpu < size else "vram_budget"
        sample_vram(client, row, config, resident=True)
    return "ok"


def eligibility(client, config, row, manifest):
    role, tag = row["role"], row["candidate"]
    size = manifest.get("size")
    if type(size) is not int or size <= 0 or size > budget(config["hardware"], "ram"):
        return "ram_budget"
    if manifest.get("remote_host") or manifest.get("remote_model"):
        return "remote_disabled"
    # On-disk size is a prefilter only. The loaded model and KV still have to fit.
    if role != "planner_critic" and size > budget(config["hardware"], "vram"):
        return "vram_budget"
    metadata = client.call("show", {"model": tag})
    if metadata.get("remote_host") or metadata.get("remote_model"):
        return "remote_disabled"
    capabilities = metadata.get("capabilities")
    if not isinstance(capabilities, list) or "completion" not in capabilities:
        return "missing_completion"
    if role == "roi_grounder" and "vision" not in capabilities:
        return "missing_vision"
    return "ok"


@contextmanager
def verified_candidate(client, config, row, manifest, *, footprints=None):
    """Keep a passing candidate resident only for the caller's bounded turn."""
    check_model_stop()
    status = eligibility(client, config, row, manifest)
    if status != "ok":
        yield status, None
        return
    if row["role"] == "planner_critic":
        with _checked_candidate(client, config, row, manifest) as result:
            yield result
        return
    with getattr(client, "memory_source", nullcontext)() as read:
        client.read_free_vram = read
        try:
            with _checked_candidate(client, config, row, manifest, footprints=footprints) as result:
                yield result
        finally:
            client.read_free_vram = None


@contextmanager
def _checked_candidate(client, config, row, manifest, *, footprints=None):
    role, tag = row["role"], row["candidate"]
    policy = config["roles"][role]

    options = {"num_ctx": policy["num_ctx"], "temperature": 0, "num_predict": 32}
    check_model_stop()
    if role == "planner_critic":
        options["num_gpu"] = 0

    def before_load():
        # Do this after the last potentially slow inventory call and before taking
        # ownership. A rejected candidate must not cause an unload request.
        check_model_stop()
        if role == "planner_critic":
            check_planner_ram(client, config, row, manifest["size"], resident=False)
        else:
            sample_vram(client, row, config, resident=False)
            required = manifest["size"]
            if footprints is not None:
                required = footprints.required(client, row, digest, required)
            if required > gpu_budget(client, config, row.get("free_before_bytes")):
                raise ProbeError("vram_budget")

    digest = manifest.get("digest")
    row["load_started"] = False
    with exclusive_turn(client, tag, options, policy["keep_alive"], digest=digest,
                        evidence=row, before_load=before_load) as request:
        yield _smoke(client, config, row, digest, request, footprints=footprints)


def probe_resident_vision(router, config, row, manifest):
    """Re-qualify the session's own live model for vision inside its original slot."""
    if router.closed or router.row["status"] != "ok" or router.row["role"] != "reflex_router":
        raise ProbeError("unexpected_residency")
    client, digest = router.client, router.digest
    require_identity(manifest, digest)
    if (router.request["model"] != row["candidate"] or
            router.request["options"]["num_ctx"] != row["num_ctx"]):
        raise ProbeError("context_unverified")
    router._verify()
    status = eligibility(client, config, row, manifest)
    if status != "ok":
        return status, None
    # The router is already charged to the GPU. Use the free space measured
    # before it loaded, plus a fresh check of the remaining reserve.
    if "free_before_bytes" in router.row:
        row["free_before_bytes"] = router.row["free_before_bytes"]
    required = manifest["size"]
    if router.footprints is not None:
        required = router.footprints.required(client, row, digest, required)
    if required > gpu_budget(client, config, row.get("free_before_bytes")):
        return "vram_budget", None
    status = check_residency(client, row, config, digest, footprints=router.footprints)
    if status != "ok":
        raise ProbeError(status)
    # Another application may have used the spare VRAM since admission.
    # Count the GPU bytes already owned once, then budget for prior vision peaks.
    free = row.get("min_free_resident_bytes")
    if free is not None and required > gpu_budget(client, config, free + row["vram_bytes"]):
        return "vram_budget", None
    request = dict(router.request, keep_alive=config["roles"]["roi_grounder"]["keep_alive"])
    return _smoke(client, config, row, digest, request, footprints=router.footprints, resident=True)


def _smoke(client, config, row, digest, request, *, footprints=None, resident=False):
    role = row["role"]
    policy = config["roles"][role]
    request = {**request, "format": SMOKE_SCHEMA, "think": False,
               "prompt": 'Return exactly {"ok":true} as JSON.'}
    if role == "roi_grounder":
        request["images"] = [synthetic_roi()]
    # A failed first sample cannot be admitted. Release it without another generation.
    status = "ok"
    for sample in (("probe_ms",) if resident else ("cold_ms", "probe_ms")):
        check_model_stop()
        start = time.perf_counter_ns()
        row["schema_ok"] = None
        try:
            # Let loading finish before permitting cancellation. The second
            # request follows successful identity and residency checks.
            if sample == "cold_ms":
                row["load_started"] = True
                response = client.call("generate", request)
            else:
                limit = policy["max_probe_ms"] if role == "reflex_router" else None
                response = generate(client, request, max_ms=limit)
        finally:
            row[sample] = round((time.perf_counter_ns() - start) / 1e6, 3)
        if resident or sample == "cold_ms":
            load = response.get("load_duration")
            if type(load) is int and load >= 0:
                row["load_ms"] = round(load / 1e6, 3)
        row["schema_ok"] = smoke_ok(response)
        status = check_residency(client, row, config, digest, footprints=footprints)
        if status != "ok" or not row["schema_ok"]:
            break
    check_model_stop()
    if status == "ok" and not row["schema_ok"]:
        status = "schema_failed"
    elif (status == "ok" and role == "reflex_router"
          and row["probe_ms"] >= policy["max_probe_ms"]):
        status = "latency_budget"
    return status, request if status == "ok" else None


def _windows_pull(client, config, role, installed, emit):
    # Import at the point of use: the Settings diagnostic also uses this
    # module's candidate checks. Both entry points must guard the same pull.
    from .model_setup import download_missing, offer_for

    offer = offer_for(config, role, installed)
    if offer is None:
        return installed
    events = []
    try:
        refreshed = download_missing(client, config, role, offer, events.append, lambda *_: None)
    except ProbeError as exc:
        # Preflight refusals and interrupted transfers each get one event.
        emit(dict(event="pull", role=role, status=str(exc)))
        if str(exc) in ABORT:
            raise
        return installed
    for event in events:
        emit(event)
    return refreshed


def sweep(client, config, emit, *, pull=False):
    """Probe every installed policy candidate. The first eligible rank wins."""
    installed = client.models("tags")
    selected = dict.fromkeys(ROLES)
    attempted = set()
    gpu_started = False
    for role in ROLES:
        policy = config["roles"][role]
        tags = policy["candidates"]
        should_pull = ((pull or client.settings["auto_pull"]) and policy["allow_pull"]
                       and not installed.keys() & set(tags) and tags[0] not in attempted)
        if should_pull:
            attempted.add(tags[0])
            if os.name == "nt":
                installed = _windows_pull(client, config, role, installed, emit)
            else:
                try:
                    result = client.call("pull", {"model": tags[0], "stream": False})
                    if result.get("status") != "success":
                        raise ProbeError("pull_failed")
                    installed = client.models("tags")
                except ProbeError:
                    emit({"event": "pull", "role": role, "status": "pull_failed"})
        for rank, tag in enumerate(tags, 1):
            row = probe_row(role, tag, rank, policy)
            if tag in installed:
                try:
                    with verified_candidate(client, config, row, installed[tag]) as (status, _):
                        row["status"] = status
                except ProbeError as exc:
                    row["status"] = str(exc)
                    emit(row)
                    # A startup reading alone does not mean we loaded anything.
                    # Keep CPU probes available until a GPU turn has begun.
                    if row["status"] == "vram_unavailable" and not gpu_started and not row.get("load_started"):
                        continue
                    if row["status"] in ABORT:
                        raise
                    continue
                finally:
                    if role != "planner_critic" and row.get("load_started"):
                        gpu_started = True
                if row["status"] == "ok" and selected[role] is None:
                    selected[role] = row["selected_model"] = tag
            emit(row)
    return selected


def checked_generate(client, config, row, request, digest):
    """Revalidate the model identity, context and GPU residency on both sides of a turn."""
    def verify():
        check_model_stop()
        status = check_residency(client, row, config, digest)
        if status != "ok":
            raise ProbeError(status)
    verify()
    response = generate(client, request)
    verify()
    return response

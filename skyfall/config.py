"""Parse a strict JSON subset of YAML 1.2 using only the standard library."""

import json
from pathlib import Path
import re

# Duration multipliers for the visual guide only. Never scale input or safety timers.
MOTION = {"slow": 1.5, "standard": 1.0, "fast": .5, "instant": 0.0}


def guide_seconds(tool):
    """Unscaled duration shared by the settings preview and X11 layer."""
    return .28 if tool == "ring" else .24


ROLES = ("reflex_router", "roi_grounder", "planner_critic")


def local_tag(tag):
    return (isinstance(tag, str) and "cloud" not in tag and
            re.fullmatch(r"(?:[a-z0-9][a-z0-9_-]{0,62}/)?[a-z0-9][a-z0-9_.-]{0,63}:[a-z0-9][a-z0-9_.-]{0,63}", tag) is not None)


VOICE_DEFAULTS = {"activation": "once", "device": "cpu", "silence_ms": 520, "min_confidence": 65,
                  "wake_phrase": "Hey cursor", "vosk": False, "cursor_badge": True}


def valid_phrase(value):
    return (type(value) is str and len(value) <= 36
            and re.fullmatch(r"[a-zA-Z]{2,16}( [a-zA-Z]{2,16}){1,3}", value) is not None)


def require(condition: bool, key: str) -> None:
    if not condition:
        raise ValueError(f"Invalid config field {key}")


def integer(section, key, low, high):
    value = section[key]
    require(type(value) is int and low <= value <= high, key)
    return value


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def load_config(path: Path) -> dict:
    config = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    return validate_config(config)


def validate_config(config):
    server = config["ollama"]
    match = re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):([0-9]{1,5})", server["url"])
    require(match and 0 < int(match[1]) <= 65535, "ollama.url")
    require(type(server["auto_pull"]) is bool, "auto_pull")
    require(type(server.get("windows_auto_cuda", False)) is bool, "windows_auto_cuda")
    for key in ("windows_private_diagnostics", "panel_inventory", "prepare_on_enable", "prepare_on_voice",
                "prepare_on_quick_bar", "prepare_after_idle"):
        require(type(server.get(key, False)) is bool, key)
    require(server["pull_policy"] == "first_if_role_missing", "pull_policy")
    integer(server, "timeout_s", 1, 600)
    integer(server, "pull_timeout_s", 1, 7200)
    integer(server, "eviction_timeout_s", 1, 60)

    hardware = config["hardware"]
    integer(hardware, "max_loaded_models", 1, 1)
    for kind, limit in (("vram", 6144), ("ram", 32768)):
        total = integer(hardware, f"{kind}_mib", 1, limit)
        integer(hardware, f"{kind}_reserve_mib", 1, total - 1)

    roles = config["roles"]
    require(isinstance(roles, dict) and set(roles) == set(ROLES), "roles")
    require(type(roles["roi_grounder"].get("small_grid_first", False)) is bool, "small_grid_first")
    for name, role in roles.items():
        tags = role["candidates"]
        require(isinstance(tags, list) and 0 < len(tags) <= 32, "candidates")
        for tag in tags:
            require(local_tag(tag), "candidate tag")
        require(len(tags) == len(set(tags)), "duplicate candidates")
        require(type(role["allow_pull"]) is bool, "allow_pull")
        integer(role, "num_ctx", 512, 8192)
        ttl = role["keep_alive"]
        limit = 1800 if name == "reflex_router" else 60
        require(type(ttl) is str and re.fullmatch(r"[1-9][0-9]{0,3}[sm]", ttl)
                and int(ttl[:-1]) * (60 if ttl.endswith("m") else 1) <= limit,
                "keep_alive")
    integer(roles["reflex_router"], "max_probe_ms", 1, 1000)

    voice = config.setdefault("voice", VOICE_DEFAULTS.copy())
    require(isinstance(voice, dict), "voice")
    voice.setdefault("wake_phrase", VOICE_DEFAULTS["wake_phrase"])
    voice.setdefault("vosk", False)
    voice.setdefault("cursor_badge", True)
    require(set(voice) == set(VOICE_DEFAULTS), "voice")
    require(type(voice["vosk"]) is bool, "voice.vosk")
    require(type(voice["cursor_badge"]) is bool, "voice.cursor_badge")
    require(valid_phrase(voice["wake_phrase"]), "voice.wake_phrase")
    require(voice["device"] == "cpu" and voice["activation"] == "once", "voice.policy")
    require(integer(voice, "silence_ms", 320, 1200) % 20 == 0, "voice.silence_ms")
    integer(voice, "min_confidence", 50, 100)
    overlay = config.setdefault("overlay", {"motion": "standard"})
    require(isinstance(overlay, dict) and isinstance(overlay.get("motion"), str)
            and overlay["motion"] in MOTION, "overlay.motion")
    require(type(overlay.setdefault("task_badge", True)) is bool, "overlay.task_badge")
    safety = config["safety"]
    require(safety["dry_run"] is True, "dry_run")
    require(safety["exclude_password_fields"] is True, "exclude_password_fields")
    integer(safety, "double_esc_ms", 100, 1000)
    integer(safety, "max_batch", 1, 16)
    if "step_pause_ms" in safety:
        integer(safety, "step_pause_ms", 0, 5000)
    if "replay_pause_ms" in safety:
        integer(safety, "replay_pause_ms", 300, 5000)
    return config

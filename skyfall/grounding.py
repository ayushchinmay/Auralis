"""Local image fallback. The image model proposes a point, never an input event."""
import json
from time import monotonic

from .ollama import ProbeError, exclusive_turn, require_identity, check_model_stop

PAIR = dict(type="array", minItems=2, maxItems=2,
            items=dict(type="integer", minimum=0, maximum=1000))


def locate(agent, image, label):
    client = agent.client
    inventory = client.models("tags")
    vision = agent.config["roles"]["roi_grounder"]
    tag = next((t for t in vision["candidates"] if t in inventory and t != agent.tag
                and not inventory[t].get("remote_model") and not inventory[t].get("remote_host")), None)
    if not tag:
        raise ProbeError("no_vision")
    running = client.models("ps")
    if running:
        if set(running) != {agent.tag} or not agent.owns_router:
            raise ProbeError("other_model_loaded")
        require_identity(running[agent.tag], agent.router_digest)
        require_identity(inventory[agent.tag], agent.router_digest)
        client.call("generate", {"model":agent.tag, "stream":False, "keep_alive":0})
        deadline = monotonic() + client.settings["eviction_timeout_s"]
        while client.models("ps"):
            if monotonic() >= deadline:
                raise ProbeError("eviction_timeout")
            check_model_stop(wait=.08)
    agent.owns_router = False
    agent.needs_admission = True
    options = dict(num_ctx=8192, temperature=0, num_predict=48, presence_penalty=0)
    with exclusive_turn(client, tag, options, vision["keep_alive"], digest=inventory[tag]["digest"]) as request:
        prompt = ("Locate the center of this control in the screenshot: " + label +
                  ". Return only [x,y] on one line. Use integer coordinates normalized to 0-1000 "
                  "on each axis, from the top left corner.")
        check_model_stop()
        response = client.call("chat", dict(**request, think=False, format=PAIR,
                               messages=[dict(role="user", content=prompt, images=[image])]))
        if not response.get("done") or response.get("done_reason") == "length":
            return None
        try:
            point = json.loads(response["message"]["content"])
        except (ValueError, KeyError, TypeError):
            return None
        if (isinstance(point, list) and len(point) == 2 and
                all(type(v) is int and 0 <= v < 1000 for v in point)):
            return point
    return None


def identify(agent, screen, label, stop, progress, confirm):
    from .operations import focus
    if not screen.get("revision") or screen.get("protectedContent", True):
        return None, "This window is unavailable for visual lookup."
    if not confirm(f"Use a local image of {screen['window'][:60]} to locate “{label}”?"):
        return None, "No image taken."
    host = agent.desktop
    focus(host, screen, stop)
    revision = screen["revision"]
    shot = host.request("capture", revision=revision)
    if shot["status"] != "ok":
        return None, shot["reason"]
    progress("Locating the control locally…")
    point = locate(agent, shot["image"], label)
    if point is None:
        return None, "I couldn’t locate a reliable point. Please choose the control."
    stop.check()
    args = dict(revision=revision, value=json.dumps(point))
    result = host.request("pointLabel", **args)
    if result["status"] != "ok":
        return None, result["reason"]
    if result["label"].strip().casefold() != label.strip().casefold():
        return None, "The label under that point did not match. Nothing pressed."
    if not confirm(f"Press “{result['label']}” in {screen['window'][:60]}?"):
        return None, "No button pressed."
    focus(host, screen, stop)
    agent.point(result, stop)
    if host.request("pointLabel", **args) != result:
        return None, "The control changed. Nothing pressed."
    return result, ""

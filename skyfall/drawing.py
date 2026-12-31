"""Model-composed geometric strokes using a live native palette and verified canvas."""
from collections import Counter
import json

from .sketch import KINDS, path


def palette(screen):
    rows = [e for e in screen.get("elements", ()) if e.get("swatch")]
    groups = Counter((e["y"], e["width"], e["height"]) for e in rows)
    labels = Counter(e["label"] for e in rows)
    return {e["label"]: e for e in rows if labels[e["label"]] == 1 and
            groups[e["y"], e["width"], e["height"]] >= 4}


def selected(screen, colors):
    # Require a selected UIA color indicator. Compare whole names, including modifiers.
    active = {e["label"].rsplit(":", 1)[-1].strip() for e in screen["elements"]
              if e["role"] == "radiobutton" and e.get("state") == "selected"}
    matching = active.intersection(colors)
    return next(iter(matching)) if len(matching) == 1 else None


def design(agent, goal, colors):
    properties = {"part": {"type": "string", "maxLength": 32}, "color": {"enum": list(colors)},
                  "shape": {"enum": list(KINDS)},
                  "bounds": {"type": "array", "minItems": 4, "maxItems": 4,
                             "items": {"type": "integer", "minimum": 3, "maximum": 97}}}
    schema = {"type": "array", "minItems": 1, "maxItems": 16,
              "items": {"type": "object", "required": list(properties), "properties": properties}}
    layout = agent.chat("""You are a designer drawing a flat icon in side view. Describe a layout for a line illustration on a white 100x100 canvas.
Top left is 0,0, bottom right 100,100. Identify 6 to 12 essential parts.
Give a center, size, color and geometric outline for each. For pairs and repeated details, specify each part separately.
Make the parts touch at the right places and keep proportions consistent. Start with the largest supporting parts, then the subject. Use short notes only.""", goal, tokens=650)
    prompt = """Convert the supplied layout into geometry, respecting each part’s shape, location and size. Convert centers and sizes to opposite corners. Output only the geometric parts.
Use the available palette. Keep related parts connected and proportional. Use up to 16 simple outlines.
Coordinates span 3 through 97, with y increasing downwards. Bounds are [left,top,right,bottom].
For a line use [startX,startY,endX,endY]. For an oval give its bounding rectangle.
Use a square bounding box for a circle. For complex subjects include their distinguishing details.
Choose visible ink on white. Use multiple colors if requested. No text, commands or background."""
    raw = agent.chat(prompt, json.dumps({"request": goal, "layout": layout, "palette": list(colors)}),
                     schema=schema, tokens=1350)
    parts = json.loads(raw)
    if not isinstance(parts, list) or not 1 <= len(parts) <= 16:
        return []
    plan = []
    for part in parts:
        bounds = part["bounds"]
        if part["shape"] != "line" and len(bounds) == 4:
            # Small details need a minimum diameter for the native stroke verifier.
            for i in (0, 1):
                if abs(bounds[i+2]-bounds[i]) < 4:
                    bounds[i] = min(93, max(3, (bounds[i]+bounds[i+2])//2 - 2))
                    bounds[i+2] = bounds[i]+4
        points = path(part["shape"], bounds)
        if not points or part["color"] not in colors or (part["color"], points) in plan:
            return []
        plan.append((part["color"], points))
    return plan


def draw(agent, screen, surface, goal, stop, report):
    """Return None before dispatch if the existing single-stroke loop should take over."""
    colors = palette(screen)
    if not colors or not selected(screen, colors) or screen.get("protectedContent"):
        return None
    host = agent.desktop
    window = screen["hwnd"]
    identity = surface["runtime"]

    def current(view):
        if view.get("hwnd") != window or view.get("protectedContent"):
            return None
        return next((e for e in view.get("elements", ()) if e.get("surface")
                     and e["runtime"] == identity and e["label"] == surface["label"]
                     and (e["width"], e["height"]) == (surface["width"], surface["height"])), None)

    def background(view, canvas):
        return host.request("blank", revision=view["revision"], id=str(canvas["id"]))

    initial = background(screen, surface)
    if not initial.get("blank"):
        return None
    report("Planning canvas geometry…")
    visible = [color for color in colors if color not in initial["lowContrast"]]
    if not visible:
        return None
    plan = design(agent, goal, visible)
    if not plan:
        return None
    evidence = []
    for i, (color, points) in enumerate(plan):
        stop.check()
        view = host.snapshot()
        canvas = current(view)
        if not canvas or (not i and not background(view, canvas).get("blank")):
            return False, "The drawing surface changed.", evidence
        ink = palette(view).get(color)
        if not ink or ink["runtime"] != colors[color]["runtime"]:
            return False, "The palette changed.", evidence
        report(f"Stroke {i+1} of {len(plan)} · {color}")
        if selected(view, colors) != color:
            stop.check()
            result = host.act(view, "press", ink["id"])
            if result.get("status") != "dispatched":
                return False, "Color selection was not acknowledged.", evidence
            stop.cancelled.wait(.18)
            view = host.snapshot()
            canvas = current(view)
            if not canvas or selected(view, colors) != color:
                return False, "Could not verify the active color.", evidence
        stop.check()
        result = host.request("stroke", revision=view["revision"], id=str(canvas["id"]),
                              value=json.dumps(points))
        if not result.get("verified"):
            return False, result.get("reason", "Stroke unconfirmed."), evidence
        evidence.append({"color": color, "changed": result["changed"], "sampled": result["sampled"]})
    return False, f"Verified {len(evidence)} strokes. Please check the drawing.", evidence

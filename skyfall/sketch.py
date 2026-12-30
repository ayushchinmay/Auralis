"""Local vector sketching. Model output is bounded geometric data, never executable code."""
from math import cos, sin, pi
import json

from .ollama import ProbeError

KINDS = ("rectangle", "oval", "triangle", "line", "diamond")
PARTS = dict(type="array", minItems=3, maxItems=8,
             items=dict(type="object", additionalProperties=False, required=["part", "shape", "bounds"],
                        properties=dict(part=dict(type="string", maxLength=24),
                                        shape=dict(type="string", enum=list(KINDS)),
                                        bounds=dict(type="array", minItems=4, maxItems=4,
                                                    items=dict(type="integer", minimum=3, maximum=97)))))

PROMPT = """Draw the requested subject as a simple, recognizable front-view pictogram on a square 100 by 100 canvas.
Think about the object's geometry. Draw the largest parts first, correctly aligned with each other, then a few small details.
Origin is top LEFT, y increases DOWN. Use 4 to 7 named shapes. A rectangle and an oval use opposite corners [left,top,right,bottom].
For triangles the apex is centered at the top and the base horizontal at the bottom. For lines give start and end coordinates.
Coordinates are integers 3 to 97. Reply with just the shapes."""


def path(shape, bounds):
    if (shape not in KINDS or not isinstance(bounds, list) or len(bounds) != 4
            or any(type(n) is not int or not 3 <= n <= 97 for n in bounds)):
        return []
    x, y, r, b = [v * 10 for v in bounds]
    if shape == "line":
        return [[x, y], [r, b]] if max(abs(r-x), abs(b-y)) >= 40 else []
    x, r = sorted((x, r))
    y, b = sorted((y, b))
    if r-x < 40 or b-y < 40:
        return []
    h, v = (x+r)//2, (y+b)//2
    if shape == "rectangle":
        points = [[x, y], [r, y], [r, b], [x, b]]
    elif shape == "triangle":
        points = [[x, b], [h, y], [r, b]]
    elif shape == "diamond":
        points = [[h, y], [r, v], [h, b], [x, v]]
    else:
        points = [[round(h + (r-h)*cos(i*pi/10)), round(v + (b-v)*sin(i*pi/10))] for i in range(20)]
    return points + [points[0]]


def compose(agent, subject):
    try:
        parts = json.loads(agent.chat(PROMPT, subject, schema=PARTS, tokens=440))
    except ProbeError as error:
        if str(error) != "incomplete_turn":
            raise
        return []
    except ValueError:
        return []
    if not isinstance(parts, list) or not 3 <= len(parts) <= 8:
        return []
    paths = []
    for part in parts:
        if not isinstance(part, dict):
            return []
        line = path(part.get("shape"), part.get("bounds"))
        if line and line not in paths:
            paths.append(line)
    return paths if len(paths) >= 3 else []

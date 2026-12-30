"""Plan from the user's words alone. Bind operations against live controls at dispatch."""
import ast
import json
import operator
from decimal import Decimal, DecimalException
from time import monotonic

from .ollama import ProbeError

PLAN = """Convert the user's task to an ordered list of operations. Use only necessary operations, one per line. No descriptions, code, markdown or comments.
To launch or switch to an explicitly named app use open "name"
For arithmetic use sequence "expression" in infix notation with digits and operators, end with =
To draw on a canvas use draw "subject"
To close a named app use close "name"
For a web search use search "query" copying only the exact query
For a list of open windows use windows
For a literal web address use goto "address"
To enter verbatim text use write "text"
For any other interaction use interact
Use only explicitly requested tasks. Never invent an app. Keep quotes. Stop after the last operation."""


def plan(agent, goal, parse):
    raw = agent.chat(PLAN, goal, first=True, tokens=160)
    commands = []
    for line in raw.strip().splitlines():
        line = line.strip()
        verb, _, arg = line.partition(" ")
        if line == "interact":
            return []
        if verb not in {"windows", "open", "write", "close", "goto", "search", "draw", "sequence"}:
            return []
        if arg and not arg.startswith(('"', '“')):
            line = verb + " " + json.dumps(arg)
        action = parse(line, [])
        if not action or len(commands) >= 8:
            return []
        commands.append(action)
    return commands


def by_label(screen, label):
    options = [t for t in screen["elements"] if t["role"] == "button"
               and t["label"].strip().casefold() == label.casefold()]
    return options[0] if len(options) == 1 else None


def focus(host, screen, stop):
    stop.check()
    result = host.request("refocus", revision=screen["revision"])
    if result["status"] != "ok":
        raise InterruptedError(result["reason"])


def expected(expression):
    """Independent numeric readback check. No evaluation of code or shell input."""
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}

    def value(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return Decimal(str(node.value))
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            return ops[type(node.op)](value(node.left), value(node.right))
        raise ValueError()

    if not 2 <= len(expression) <= 18 or not set(expression) <= set("0123456789.+-*/="):
        return None
    try:
        return value(ast.parse(expression.removesuffix("="), mode="eval").body)
    except (SyntaxError, ValueError, DecimalException):
        return None


def labels(screen):
    return {e["label"] for e in screen["elements"] if e["role"] == "text"}


def number_in(text, answer):
    for word in text.replace("−", "-").replace(",", "").split():
        try:
            if Decimal(word) == answer:
                return True
        except DecimalException:
            pass
    return False


def sequence(agent, screen, expression, stop, progress, confirm):
    expr = "".join(expression.split()).replace("×", "*").replace("÷", "/")
    answer = expected(expr)
    if answer is None:
        return False, "I couldn’t verify that expression."
    if not expr.endswith("="):
        expr += "="
    buttons = [e["label"] for e in screen["elements"] if e["role"] == "button"]
    instruction = ("Transcribe each character in the input into its matching keypad button. "
                   "One label per character, preserve order exactly. Reply with button names separated by | only.")
    raw = agent.chat(instruction, "Buttons: " + ", ".join(buttons) + "\nInput: " + expr, tokens=128)
    keys = [s.strip().strip('"') for s in raw.strip().split("|")]
    if (len(keys) != len(expr) or any(not by_label(screen, key) for key in keys)
            or any(len(k) > 36 or not k.isprintable() for k in keys)):
        return False, "I couldn’t match all the buttons. Nothing pressed."
    if not confirm("Press in " + screen["window"][:55] + "?\n" + " → ".join(keys)):
        return False, "No buttons pressed."
    host = agent.desktop
    focus(host, screen, stop)
    for i, key in enumerate(keys, 1):
        t = by_label(screen, key)
        if not t:
            return False, "The available buttons changed."
        progress(f"{i}/{len(keys)}  ·  {key}")
        agent.point(t, stop)
        result = host.act(screen, "press", t["id"])
        if result["status"] != "dispatched":
            return False, result["reason"]
        before = screen
        end = monotonic() + 1.35
        while monotonic() < end:
            stop.cancelled.wait(.07)
            stop.check()
            screen = host.snapshot()
            if screen.get("hwnd") != before["hwnd"]:
                return False, "The active window changed."
            if labels(screen) != labels(before):
                break
        else:
            return False, "No display change after " + key + ". I stopped."
    for label in labels(screen) - labels(before):
        if number_in(label, answer):
            return True, f"{expr} {answer}  ·  Display verified"
    return False, "I couldn’t verify the displayed result."


def paths_for(agent, subject):
    # A small path language only. Never evaluate SVG, XML, scripts or file references.
    prompt = """Design a minimal, instantly recognizable silhouette icon using a single SVG path on a 100x100 canvas. The origin is top left, y grows down. Use only absolute M, L and Z commands, integer coordinates between 5 and 95, at most 15 vertices total. Add a few lines of detail with M. Output only the path data, no tags or other text."""
    raw = agent.chat(prompt, "Icon: " + subject, tokens=240)
    shape = parse_paths(raw)
    if shape and sum(map(len, shape)) <= 7:
        # Thin outlines benefit from a second pass with the original geometry in view.
        detail = ("The outer contour is already drawn. Design one or two short interior lines that show "
                  "the distinctive features of the subject. Stay inside the outline. Use absolute SVG "
                  "M and L, integer coordinates on the same 100 by 100 grid. Reply with path data only.")
        try:
            extra = parse_paths(agent.chat(detail, "Subject: " + subject + "\nOutline: " + raw, tokens=120))
        except ProbeError as error:
            if str(error) != "incomplete_turn":
                raise
            extra = []
        if len(extra) <= 2:
            shape.extend(line for line in extra if line not in shape)
    return shape


def parse_paths(raw):
    tokens = raw.strip().replace(",", " ")
    for cmd in "MLZ":
        tokens = tokens.replace(cmd, " "+cmd+" ")
    parts = iter(tokens.split())
    paths, line = [], None
    for item in parts:
        if item == "Z" and line and len(line) >= 2:
            if line[-1] != line[0]:
                line.append(line[0])
            line = None
            continue
        if item == "M":
            line = []
            paths.append(line)
        if line is None:
            return []
        x = next(parts, "") if item in ("M", "L") else item
        y = next(parts, "")
        if any(not s.isascii() or not s.isdigit() or len(s) > 3 or int(s)>100 for s in (x, y)):
            return []
        pt = [int(x)*10, int(y)*10]
        if not line or pt != line[-1]:
            line.append(pt)
    if len(paths) > 5 or any(not 2 <= len(line) <= 24 for line in paths):
        return []
    return paths


def sketch(agent, screen, subject, stop, progress, confirm):
    surfaces = [e for e in screen["elements"] if e.get("surface")]
    if len(surfaces) != 1:
        return False, "Please bring a single visible drawing canvas to the front."
    surface = surfaces[0]
    progress("Planning strokes…")
    paths = paths_for(agent, subject)
    if not paths:
        return False, "I could not produce a usable stroke path."
    if not confirm(f"Draw {subject[:64]} on {surface['label'][:74]} in {screen['window'][:48]}?"):
        return False, "Drawing cancelled."
    host = agent.desktop
    focus(host, screen, stop)
    for i, path in enumerate(paths):
        stop.check()
        matches = [e for e in screen["elements"] if e.get("surface") and
                   e["label"] == surface["label"] and e["role"] == surface["role"]]
        if len(matches) != 1:
            return False, "The canvas changed."
        progress(f"Drawing stroke {i+1} of {len(paths)}…")
        result = host.request("stroke", revision=screen["revision"], id=str(matches[0]["id"]),
                              value=json.dumps(path))
        if not result.get("verified"):
            return False, result.get("reason", "Stroke not verified.")
        stop.check()
        fresh = host.snapshot()
        if fresh.get("hwnd") != screen["hwnd"]:
            return False, "The active window changed."
        screen = fresh
    return True, f"{len(paths)} strokes verified on the canvas"


def perform(agent, action, goal, screen, stop, progress, confirm, named):
    host, text = agent.desktop, action.text
    if not screen.get("revision"):
        return False, "Bring the target window to the front."
    if action.kind == "sequence":
        return sequence(agent, screen, text, stop, progress, confirm)
    if not named(text, goal):
        return False, "Please include the exact subject, app name or query."
    if action.kind == "draw":
        return sketch(agent, screen, text, stop, progress, confirm)
    if action.kind == "search":
        if not screen.get("browser"):
            return False, "I couldn’t identify a browser toolbar."
        if not confirm("Search the web in a new tab for “" + text + "”?"):
            return False, "Search cancelled."
        progress("Searching in a new tab…")
        bar = next((e for e in screen["elements"] if e["role"] == "edit"), None)
        if bar:
            agent.point(bar, stop)
    elif action.kind == "close":
        progress("Closing " + text + "…")
    else:
        return False, "Unknown action."
    focus(host, screen, stop)
    result = host.request(action.kind, revision=screen["revision"], value=text)
    if not result.get("verified"):
        return False, result.get("reason", "Could not verify the action.")
    return True, "Search query verified" if action.kind == "search" else text + " closed"

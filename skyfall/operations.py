"""Plan from the user's words alone. Bind operations against live controls at dispatch."""
import ast
import json
import operator
from decimal import Decimal, DecimalException
from time import monotonic

from .ollama import ProbeError

from .interaction import sensitive
from .session import tab_scope
from .sketch import compose

PLAN = """Convert the spoken request to an ordered list of operations. Output one command per line, with no descriptions, markup or comments. Include all requested steps in order. Resolve pronouns to the named apps. Preserve the user's wording for names, queries, labels and typed text.
Launch or switch to an explicitly named app: open "name"
Evaluate arithmetic with digits and infix operators. Use * for multiplication including the word into: sequence "formula"
Draw on a canvas: draw "subject"
Act on an active browser tab: tab "close" or tab "next" or tab "previous". Only append a browser name INSIDE the quotes if the user literally spoke that browser name. Never use close or open for an active tab.
Close an entire named running application window only: close "name"
Navigate to a Windows preference page: settings "page heading"
Start a NEW web search in a new tab: search "query". Never use search to click or open a result already on screen.
List currently open windows only when asked for a list: windows
Visit a literal website: goto "address"
Type verbatim text: write "text"
Activate a control, link, or search result already visible on screen by name, description or position: use "target description". Preserve the ordinal and control type (e.g. use "first link", use "second result").
Scroll the content: scroll "up" or scroll "down"
Use judgement to complete a visible task, solve a challenge, or choose an answer on screen: decide
For other requests use interact
Do not add tasks. Never invent app names. Stop after the last requested operation."""

def plan(agent, goal, parse, screen=None):
    prompt = agent.memory.prompt(goal, screen) if screen else goal
    raw = agent.chat(PLAN, prompt, first=True, tokens=160)
    commands = []
    for line in raw.strip().splitlines():
        line = line.strip()
        verb, _, arg = line.partition(" ")
        if line == "interact":
            return []
        if verb not in {"windows", "tab", "decide", "open", "write", "close", "goto", "search", "draw", "sequence", "scroll", "settings", "use"}:
            return []
        if verb != 'tab' and arg and not arg.startswith(('"', '“')):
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

    if not 2 <= len(expression) <= 32 or not set(expression) <= set("0123456789.+-*/="):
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


def standard_keys(screen, expression="+-*/."):
    """Require a numeric keypad and unique controls for the requested operation."""
    if (screen.get("browser") or screen.get("protectedContent") or screen.get("fileDialog")
            or not any(any(c.isdecimal() for c in t) for t in labels(screen))
            or any(e.get("focused") and e["role"] in ("edit", "document") for e in screen["elements"])):
        return None
    names = "zero one two three four five six seven eight nine plus minus multiply divide decimal equals"
    alternatives = {"*": {"×", "multiply by"}, "/": {"÷", "divide by"},
                    "-": {"−"}, ".": {"decimal separator"}}
    bound = {}
    for symbol, name in zip("0123456789+-*/.=", names.split()):
        if symbol not in "0123456789=" and symbol not in expression:
            continue
        allowed = {symbol, name}.union(alternatives.get(symbol, ()))
        matches = [e for e in screen["elements"] if e["role"] == "button"
                   and e["label"].strip().casefold() in allowed]
        if len(matches) != 1:
            return None
        bound[symbol] = matches[0]["label"]
    return bound


def keypad(agent, screen, expr):
    standard = standard_keys(screen, expr)
    if standard:
        return [standard[c] for c in expr]
    # Bind once per observed button set. The model cannot drop or reorder repeated characters.
    buttons = [e["label"] for e in screen["elements"] if e["role"] == "button" and e["label"]]
    signature = tuple(sorted(set(buttons)))
    symbols = "0123456789+-*/.="
    if (len(signature) < len(symbols) or len(signature) > 80 or screen.get("protectedContent")
            or screen.get("browser") or not any(any(c.isdecimal() for c in text) for text in labels(screen))
            or any(e.get("focused") and e["role"] in ("edit", "document") for e in screen["elements"])):
        return None
    if signature not in agent.key_maps:
        schema = dict(type="object", additionalProperties=False, required=list(symbols),
                      properties={c:dict(type="string", enum=buttons) for c in symbols})
        raw = agent.chat("Translate each independent mathematical symbol into its exact label on this keypad. "
                         "Output a JSON object. Every key is a single symbol. Each value must be a different button label.",
                         "Buttons: "+json.dumps(buttons)+"\nSymbols: "+json.dumps(list(symbols)),
                         tokens=240, schema=schema)
        try:
            mapped = json.loads(raw)
        except ValueError:
            return None
        if (not isinstance(mapped, dict) or set(mapped) != set(symbols) or
                any(not isinstance(x, str) or not x or len(x)>28 or not x.isprintable()
                    or sensitive(x) or not by_label(screen, x) for x in mapped.values()) or
                len(set(mapped.values())) != len(symbols)):
            return None
        if len(agent.key_maps) >= 4:
            agent.key_maps.clear()
        agent.key_maps[signature] = mapped
    return [agent.key_maps[signature][c] for c in expr]


def sequence(agent, screen, expression, stop, progress, confirm, *, displayed=""):
    expr = "".join(expression.split()).replace("×", "*").replace("÷", "/")
    answer = expected(expr)
    if answer is None:
        return False, "I couldn’t verify that expression."
    if not expr.endswith("="):
        expr += "="
    progress("Matching visible buttons…")
    keys = keypad(agent, screen, expr)
    if displayed:
        from .transfer import read_number
        if (not keys or not expr.startswith(displayed) or expr[len(displayed):][:1] not in {"+","-","*","/"}
                or read_number(screen, displayed) != displayed):
            return False, "Calculator's displayed operand changed."
        keys = keys[len(displayed):]
    if keys is None:
        # On a smaller panel check that every character maps to a unique, consistent button.
        buttons = [e["label"] for e in screen["elements"] if e["role"] == "button"]
        raw = agent.chat("Transcribe one exact button label per input character. Preserve order. Separate labels with |.",
                         "Buttons: " + ", ".join(buttons) + "\nInput: " + expr, tokens=150)
        keys = [s.strip().strip('"') for s in raw.strip().split("|")]
        if (len(keys) != len(expr) or any(not by_label(screen, key) for key in keys)
                or any(len(k)>36 or not k.isprintable() for k in keys)):
            return False, "I couldn’t match all the buttons. Nothing pressed."
        if agent.hands_free:
            if (screen.get("protectedContent") or screen.get("browser") or
                    not any(any(c.isdecimal() for c in t) for t in labels(screen)) or
                    any(sensitive(k) for k in keys) or len(set(zip(expr, keys))) != len(set(expr))
                    or len(set(keys)) != len(set(expr))):
                return False, "I couldn’t verify this keypad. Nothing pressed."
        elif not confirm("Press in " + screen["window"][:55] + "?\n" + " → ".join(keys)):
            return False, "No buttons pressed."
    host = agent.desktop
    focus(host, screen, stop)
    for i, key in enumerate(keys, 1):
        t = by_label(screen, key)
        if not t:
            return False, "The available buttons changed."
        progress(f"{i}/{len(keys)}  ·  {key}")
        agent.point(t, stop)
        if displayed and i == 1:
            fresh = host.snapshot()
            if (any(fresh.get(k) != screen[k] for k in ("hwnd", "pid"))
                    or read_number(fresh, displayed) != displayed or not by_label(fresh, key)):
                return False, "Calculator changed before the operation."
            screen, t = fresh, by_label(fresh, key)
        stop.check()
        result = host.act(screen, "press", t["id"])
        if result["status"] != "dispatched":
            return False, result["reason"]
        before = screen
        end = monotonic() + 1.35
        while monotonic() < end:
            stop.cancelled.wait(.07)
            stop.check()
            screen = host.snapshot()
            if (screen.get("hwnd") != before["hwnd"] or screen.get("protectedContent")
                    or screen.get("pid") != before.get("pid")):
                return False, "The active window changed."
            if labels(screen) != labels(before):
                break
        else:
            return False, "No display change after " + key + ". I stopped."
    for label in labels(screen) - labels(before):
        if not label.rstrip().endswith("=") and number_in(label, answer):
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
    if len(surfaces) > 1:
        surfaces = [e for e in surfaces if "canvas" in e["label"].casefold()]
    if len(surfaces) != 1:
        return False, "Please bring a single visible drawing canvas to the front."
    surface = surfaces[0]
    progress("Planning strokes…")
    paths = compose(agent, subject) or paths_for(agent, subject)
    if not paths:
        return False, "I could not produce a usable stroke path."
    host = agent.desktop
    focus(host, screen, stop)
    area = host.request("blank", revision=screen["revision"], id=str(surface["id"]))
    if agent.hands_free:
        if area.get("status") != "ok":
            return False, area.get("reason", "I couldn’t verify the drawing area.")
    elif not area.get("blank"):
        if not confirm(f"Draw over the current surface in {screen['window'][:48]}? Existing marks may overlap."):
            return False, "Drawing cancelled."
        focus(host, screen, stop)
    for i, path in enumerate(paths):
        stop.check()
        matches = [e for e in screen["elements"] if e.get("surface") and
                   e["label"] == surface["label"] and e["role"] == surface["role"]]
        if len(matches) != 1 or any(surface.get(k) != matches[0].get(k) for k in ("x", "y", "width", "height")):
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
    if action.kind == "close":
        if tab_scope(goal):
            return False, "A tab request can’t close an application window."
        if not named(text, goal):
            return False, "Please name the app to close."
        progress("Finding " + text + "…")
        stop.check()
        selected = host.request("switch", value=text)
        if selected["status"] != "ok":
            return False, selected["reason"]
        stop.check()
        screen = host.snapshot()
        if screen.get("hwnd") != selected["hwnd"]:
            return False, "The window changed before closing."
        if agent.pointer:
            anchor = host.request("anchor")
            if anchor.get("hwnd") == selected["hwnd"]:
                agent.point(anchor, stop)
    if not screen.get("revision"):
        return False, "Bring the target window to the front."
    if action.kind == "sequence":
        return sequence(agent, screen, text, stop, progress, confirm)
    if action.kind == "scroll":
        focus(host, screen, stop)
        result = host.request("scroll", revision=screen["revision"], value=text.casefold())
        return bool(result.get("verified")), result.get("reason", "Scroll verified")
    if not named(text, goal):
        return False, "Please include the exact subject, app name or query."
    if action.kind == "draw":
        return sketch(agent, screen, text, stop, progress, confirm)
    if action.kind == "search":
        if not screen.get("browser"):
            return False, "I couldn’t identify a browser toolbar."
        # The query was matched against this turn above. It is data, not the
        # label of a proposed UI action. The host uses browser search mode.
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
    if action.kind == "search":
        if result.get("offline"):
            return False, "Search submitted, but Windows is offline. Results unavailable."
        return True, "Search submitted. I verified the address only."
    return True, text + " closed"

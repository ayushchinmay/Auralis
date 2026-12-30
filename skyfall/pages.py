"""Render a bounded outline. Neither the model nor the editor supplies markup."""

from base64 import b64encode
import ctypes
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import re
import sys

from .advice import SENSITIVE
from .config import unique_keys
from .ollama import ProbeError

STYLE = """* {box-sizing:border-box}
body {margin:0;background:#f8f6ef;color:#173736;font:normal 1.16rem/1.6 system-ui,sans-serif}
main {max-width:45rem;margin:clamp(2rem,10vh,7rem) auto;padding:0 1.5rem;overflow-wrap:anywhere}
main::before {content:"";display:block;width:3.6rem;border-top:.45rem solid #c14b2e}
h1 {font:normal clamp(2.3rem,7vw,4.8rem)/1.05 Georgia,serif;letter-spacing:-.035em;margin:.42em 0 .66em}
ul {margin:0;padding:0;border-top:2px solid;list-style:disc}
li {margin:0 0 0 1.3rem;padding:1.2rem 0 1.2rem .5rem;border-bottom:1px solid #b0c3b9}
li::marker {color:#bf4228}
@media print {body {background:white;color:black} main {margin:0 auto} li {break-inside:avoid}}"""
STYLE_HASH = b64encode(sha256(STYLE.encode("ascii")).digest()).decode("ascii")
WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()
COUNT = re.compile(r"\b(" + "|".join(WORDS) + r"|\d+)\s+(?:bullets?|bulleted\s+points?|"
                   r"(?:list\s+)?items?|points?|facts?|tips?)\b", re.I)
HEADING = re.compile(r"""\b(?:heading|title|headed|titled)(?:\s+(?:of|is))?\s*:?\s*"""
                     r"""(?:"([^"]+)"|'(.+?)'(?!\w)|“([^”]+)”|‘(.+?)’(?!\w))""", re.I)


def outline(text):
    if (type(text) is not str or len(text) > 4000 or SENSITIVE.search(text)
            or any(c != "\n" and not c.isprintable() for c in text)):
        raise ProbeError("document_text")
    heading, *items = text.split("\n")
    if (not 1 <= len(items) <= 8 or len(heading) > 96 or any(len(item) > 320 for item in items)
            or any(not line or line.strip() != line for line in [heading, *items])
            or len({item.casefold() for item in items}) != len(items)):
        raise ProbeError("page_outline")
    return heading, items


def render(text):
    title, items = outline(text)
    title = escape(title)
    bullets = "\n".join(f"<li>{escape(line)}</li>" for line in items)
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'sha256-{STYLE_HASH}'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{STYLE}</style>
</head><body>
<main>
<h1>{title}</h1>
<ul>
{bullets}
</ul>
</main>
</body></html>
""".encode("utf-8")


def constraints(task):
    headings = [next(filter(bool, groups)) for groups in HEADING.findall(task)]
    numbers = [WORDS.index(s.lower()) if s.lower() in WORDS else int(s) for s in COUNT.findall(task)]
    if (len(set(headings)) > 1 or any(len(s) > 96 for s in headings)
            or len(set(numbers)) > 1 or any(not 1 <= n <= 8 for n in numbers)):
        raise ProbeError("page_outline")
    return headings[0] if headings else None, numbers[0] if numbers else None


def suggest_name(task):
    """Suggest one simple stem only from an explicit save instruction. Never resolve paths."""
    matches = re.findall(r"""\b(?:save(?:\s+it)?\s+as|named?|filename)\s+['"]?([a-z0-9][a-z0-9_-]{0,47})\.html(?=$|[\s,'"]|\.$)""",
                         task, re.I | re.ASCII)
    if len(matches) == 1 and not re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[0-9]", matches[0], re.I):
        return matches[0]


def compose(router, task, heading, count):
    fields = {
        "heading": {"type": "string", "maxLength": 96},
        "items": {"type": "array", "minItems": count or 1, "maxItems": count or 8,
                  "items": {"type": "string", "maxLength": 320}},
    }
    schema = {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
    prompt = ("Write a short informational page as JSON. Output plain text only. "
              "Copy the requested heading exactly. Write distinct, specific list items of one short sentence each. "
              "Prefer basic, well-established observations about the main subject. Be precise about exceptions. "
              "Avoid trivia, records, absolutes, named examples or quantities unless supplied in the brief. "
              "If unsure about a claim, choose a simpler one you are confident is accurate. "
              "Omit bullet markers, numbering, URLs, markup, file names and app instructions. "
              "When no count is given use three items. Never perform actions. Brief: " + json.dumps(task))
    request = {**router.request, "options": {**router.request["options"], "num_predict": 384}}
    reply, _ = router._generate(prompt, schema, request)
    try:
        data = json.loads(reply["response"], object_pairs_hook=unique_keys)
        title, items = data["heading"], data["items"]
    except (ValueError, TypeError, KeyError, RecursionError):
        raise ProbeError("invalid_decision") from None
    if (reply.get("done") is not True or reply.get("done_reason") == "length" or set(data) != set(fields)
            or type(items) is not list or (count is not None and len(items) != count)
            or (heading is not None and title != heading)
            or any(type(line) is not str or "\n" in line or re.search(r"[<>]|https?://|^\s*(?:[-*•]|\d+[.)])\s", line, re.I)
                   for line in [title, *items])):
        raise ProbeError("invalid_decision")
    text = "\n".join([title, *items])
    outline(text)
    return text


def browser():
    """An absolute, fixed browser path. No shell or registered file associations."""
    if sys.platform == "linux":
        path = Path("/usr/bin/firefox")
        if path.is_file() and os.access(path, os.X_OK):
            return str(path), "--private-window"
    elif os.name == "nt":
        folder = ctypes.create_unicode_buffer(260)
        for code in (0x2A, 0x26):  # Program Files (x86), Program Files
            if not ctypes.windll.shell32.SHGetFolderPathW(None, code, None, 0, folder):
                path = Path(folder.value) / "Microsoft/Edge/Application/msedge.exe"
                if path.is_absolute() and path.is_file():
                    return str(path), "--inprivate", "--new-window"
    return None

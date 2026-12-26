"""Compare two deterministic tab grammars only. Never import or run external Python."""

import argparse
import ast
import hashlib
import json
from pathlib import Path
import re

from skyfall.tabs import intent


COMMIT = "97ea463fa60fb9d44dce1b1114b1c0ff58abacb9"
SOURCE_SHA256 = "1e7980cde4fdc037e7fb03ff94fefa689ce0898a68fac727fb07b8cdb128c417"
FAMILIES = (
    ("next tab", "next"), ("previous tab", "previous"),
    ("first tab", "first"), ("last tab", "last"), ("tab 3", 3),
)
PREFIXES = ("", "switch to ", "go to ", "please switch to ")
NEGATIVES = (
    "close the next tab", "delete tab 3", "open a new tab", "show passwords",
    "go to tab zero", "do not switch to the next tab", "next tab and send",
    "previous tab then print", "close every tab", "paste in tab 3",
)


def reference(path):
    """Read only the three audited string constants used to normalize and match tab requests."""
    if path.stat().st_size > 30_000:
        raise ValueError("unexpected file size")
    source = path.read_text(encoding="utf-8").strip()
    if hashlib.sha256(source.encode()).hexdigest() != SOURCE_SHA256:
        raise ValueError(f"Use unmodified src/freefall/instant.py from {COMMIT}")
    rules = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            key = node.targets[0].id
            if key in {"_POLITE", "_PLEASE_SUFFIX", "_TAB"}:
                rules[key] = re.compile(ast.literal_eval(node.value.args[0]), re.I)

    def parse(text):
        request = rules["_POLITE"].sub("", text.strip())
        if suffix := rules["_PLEASE_SUFFIX"].search(request):
            request = request[:suffix.start()].rstrip().removesuffix(",")
        normalized = request.replace("’", "'").rstrip(" .!").strip().lower()
        match = rules["_TAB"].match(normalized)
        if match:
            return "next" if match[1] == "next" else "previous"
        return None

    return parse


def score(parse):
    result = {}
    for phrase, expected in FAMILIES:
        result[phrase] = sum(parse(prefix + phrase) == expected for prefix in PREFIXES)
    return {"matched": sum(result.values()), "total": len(PREFIXES) * len(FAMILIES),
            "by_family": result, "unexpected_tab_matches": sum(parse(text) is not None for text in NEGATIVES),
            "negatives": len(NEGATIVES)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("freefall_source", type=Path)
    args = parser.parse_args()
    print(json.dumps({"scope": "English tab rule only, no models or UI actions",
                      "commit": COMMIT, "freefall_tab_rule": score(reference(args.freefall_source)),
                      "skyfall_tab_rule": score(intent)}, indent=2))

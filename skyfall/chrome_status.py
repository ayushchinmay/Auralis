"""Read-only Chrome switch questions. Never turn a page visit into a settings read."""
import re
from types import MappingProxyType


# These IDs can be saved in routines. Only the requested control is observed
# on replay. The resulting on/off values never become part of the command.
CHECKS = MappingProxyType({
    "readmemory": ("performance", "Memory Saver", ()),
    "readenergy": ("performance", "Energy Saver", ("battery saver",)),
    "readalerts": ("performance", "Performance issue alerts", ("performance alerts",)),
    "readinactive": ("performance", "Inactive tabs appearance", ("inactive tab appearance",)),
    "readgraphics": ("system", "Graphics acceleration", ("hardware acceleration", "gpu acceleration")),
    "readbackground": ("system", "Background apps", ("background applications",)),
    "readtips": ("system", "Feature notifications", ("feature tips",)),
    "readprompt": ("downloadprefs", "Download prompt", ("download prompts", "ask where to save downloads")),
    "readdownloads": ("downloadprefs", "Show completed downloads", ("download notifications",)),
    "readhome": ("appearance", "Home button", ("show home button",)),
    "readtabsearch": ("appearance", "Tab search button", ("show tab search button",)),
    "readgroups": ("appearance", "Tab groups in bookmarks bar", ("tab groups in the bookmarks bar",)),
    "readrecent": ("appearance", "Recent tab switching", ("recent tab switching with ctrl tab",)),
})
_NAMES = {alias: key for key, (_, name, aliases) in CHECKS.items() for alias in (name.lower(), *aliases)}
_QUESTION = re.compile(
    r"(?:(?:check|read|review) (.+)|(?:is|are) (.+?) (?:turned |switched )?(?:on|off|enabled|disabled))")
SPOKEN = ("Is Memory Saver on", "Is Energy Saver on", "Is hardware acceleration enabled",
          "Is the Home button on", "Check Memory Saver and Energy Saver",
          "Check Memory Saver and graphics acceleration", "Check download prompts")
FOLLOWUPS = ("What about Memory Saver", "What about Energy Saver", "What about hardware acceleration",
             "What about the Home button", "What about download prompts")
CONDITIONAL_SPOKEN = (
    "Check Memory Saver in Chrome then if off open Task Manager in Chrome",
    "Check Memory Saver in Chrome then if off show top three Chrome tabs by memory",
    "Check Energy Saver in Chrome then if off show the top three Chrome tabs by CPU",
    "Check download prompts in Chrome then if off open download settings in Edge",
)


def condition(text):
    """Only an explicitly named Chrome switch can gate a second action."""
    if type(text) is not str or not text.isprintable() or len(text) > 240:
        return None
    phrase = " ".join(text.lower().replace("’", "'").split()).removeprefix("please ")
    match = re.fullmatch(
        r"check (.+?) in (?:google )?chrome,? then if (?:it's |it is )?(on|off|enabled|disabled) (.+)", phrase)
    if not match:
        match = re.fullmatch(
            r"if (?:the )?(.+?) is (on|off|enabled|disabled) in (?:google )?chrome(?:, |,? then )(.+)", phrase)
    if not match:
        match = re.fullmatch(
            r"if (?:google )?chrome's (.+?) is (on|off|enabled|disabled)(?:, |,? then )(.+)", phrase)
    if not match:
        match = re.fullmatch(
            r"if (.+?) in (?:google )?chrome is (on|off|enabled|disabled)(?:, |,? then )(.+)", phrase)
    if not match:
        return None
    key = _NAMES.get(match[1].removeprefix("the "))
    target = re.sub(r"[?.!]$", "", match[3])
    if not key or not re.fullmatch(r"[a-z0-9 ]+", target) or re.search(r"\b(?:if|then|else|otherwise)\b", target):
        return None
    return key, "on" if match[2] in ("on", "enabled") else "off", target


def request(text):
    if type(text) is not str or not text.isascii() or not text.isprintable() or len(text) > 140:
        return ()
    phrase = " ".join(text.lower().split()).removeprefix("please ")
    phrase = re.sub(r"[.?!]$", "", phrase)
    if phrase == "does chrome ask where to save downloads":
        return ("readprompt",)
    if phrase == "does chrome keep running in the background":
        return ("readbackground",)
    if phrase.count("chrome") > 1:
        return ()
    phrase = phrase.removesuffix(" in google chrome").removesuffix(" in chrome")
    match = _QUESTION.fullmatch(phrase)
    if not match:
        return ()
    topics = re.sub(r"^(?:google )?chrome(?:'s)? ", "", match[1] or match[2])
    ids = tuple(_NAMES.get(t.removeprefix("the ")) for t in topics.split(" and "))
    return ids if 1 <= len(ids) <= 2 and None not in ids and len(set(ids)) == len(ids) else ()


def routes(keys):
    """Visit each required page once in request order, even for two switches."""
    if (type(keys) is not tuple or not 1 <= len(keys) <= 2 or
            any(type(k) is not str or k not in CHECKS for k in keys) or len(set(keys)) != len(keys)):
        return ()
    return tuple(dict.fromkeys(("chrome", CHECKS[k][0]) for k in keys))


def followup(text):
    if type(text) is str and len(text) <= 80 and text.isascii() and text.isprintable():
        phrase = re.sub(r"[?.]$", "", " ".join(text.lower().split()))
        if phrase.startswith("what about "):
            command = "Check " + phrase[11:]
            if len(request(command)) == 1 and "chrome" not in phrase:
                return command


def describe(readings):
    if not valid(readings):
        raise ValueError("Unverified Chrome settings")
    return "  ·  ".join(f"{CHECKS[k][1]} {value.capitalize()}" for k, value in readings.items())


def report(text, plan):
    keys = request(text)
    return keys if keys and routes(keys) == plan else ()


def preview(keys):
    names = " and ".join(CHECKS[key][1] for key in keys)
    note = " The page may show your download folder." if ("chrome", "downloadprefs") in routes(keys) else ""
    return f"Read {names} in Chrome Settings. No settings will change.{note}"


def valid(readings):
    return (type(readings) is dict and bool(routes(tuple(readings))) and
            all(type(v) is str and v in ("on", "off") for v in readings.values()))


def parse(state, keys):
    """A partial result, unexpected ID, reordered pair or extra output is a failed read."""
    if not routes(keys) or type(state) is not str:
        return None
    status, *parts = state.split(" ")
    if status not in ("opened", "present") or tuple(parts[::2]) != keys or len(parts) != 2 * len(keys):
        return None
    readings = dict(zip(keys, parts[1::2], strict=True))
    if valid(readings):
        return status, readings

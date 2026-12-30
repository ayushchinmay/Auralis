"""Resolve descriptions of Chrome switches. Only the browser can supply their values."""
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import re

from . import chrome_status as status
from .interruption import DispatchGuard


# A clause must fit a single vocabulary. The second check on each option
# prevents a plausible but unrelated model choice from authorizing a read.
_COMMON = frozenset("""a an the any each every my me i it its they to on for as when while after if how where
    about with at by from of in out into this that all up down less more much are is be can do does
    will still automatically always enabled active set configured using use uses used keep keeps
    make let lets show shows showing tell tells get give see have has need new different
    time before whenever once now even""".split())
_DOMAINS = (
    ("""tabs tab energy power battery charge plugged unplugged running save saves saving reduce limit
        preserve conserve mode saver life laptop drain ram memory free freeing usage space pause
        suspend sleep put inactive unused idle old discard sleeping deactivate background resources
        slow slowing computer performance issues problems alert alerts warn warnings taking too
        many visually appearance mark indicate highlight look dim grey gray circle ring around haven't
        touched visited been recently work working apps applications window windows last close
        closed closing quit exit graphics hardware gpu card acceleration accelerate faster available
        rendering video pages processor load going gone""", {
        "readmemory": ("memory ram pause suspend sleep sleeping discard deactivate resources unused idle inactive",
                       "free RAM by deactivating unused tabs"),
        "readenergy": ("battery energy power unplugged charge plugged drain", "limit activity to save battery power"),
        "readalerts": ("alert alerts warn warnings slow slowing issues problems",
                       "warn about tabs slowing the computer down"),
        "readinactive": ("mark indicate highlight dim grey gray circle ring appearance look",
                         "visually mark inactive tabs"),
        "readgraphics": ("graphics hardware gpu rendering acceleration", "use GPU hardware acceleration"),
        "readbackground": ("background close closed closing quit exit", "keep apps running after closing the last window"),
    }),
    ("""save saved saving ask asks pick choose folder location file files goes go put destination
        download downloads downloading downloaded done complete completed finishes finished finish
        notify notification notifications prompt prompts alert panel bubble list
        toolbar opens bar popup pop""", {
        "readprompt": ("ask asks pick choose folder location goes go destination prompt prompts where",
                       "ask where to save each file before downloading"),
        "readdownloads": ("notify notification notifications done complete completed finish finishes finished panel bubble list bar popup",
                          "show completed downloads automatically"),
    }),
    ("""tab tabs search find button buttons toolbar bar icon shortcut homepage home page back
        jump go return look through quickly recent recently two between last cycle switch switching
        previous ctrl control key pair most groups grouped saved bookmarks bookmark features tips
        feature notifications notification hints system suggestions address next""", {
        "readhome": ("home homepage", "show a Home button on the toolbar"),
        "readtabsearch": ("search find", "show a button to search open tabs"),
        "readgroups": ("groups grouped bookmarks bookmark", "show tab groups in the bookmarks bar"),
        "readrecent": ("ctrl control recent recently previous between cycle switching switch",
                       "switch between the two most recently used tabs with Ctrl Tab"),
        "readtips": ("tips features hints feature suggestions", "system notifications about features and tips"),
    }),
)
_GROUPS = tuple((frozenset(words.split()) | _COMMON, entries) for words, entries in _DOMAINS)
_PREFIX = re.compile(r"(?:does|will|is|check (?:if|whether)|tell me (?:if|whether)) "
                     r"(?:google )?chrome (?:set to |configured to )?(.+)")
SPOKEN = ("Does Chrome put unused tabs to sleep", "Does Chrome save power on battery",
          "Does Chrome use hardware acceleration", "Will Chrome ask me where to save each download",
          "Will Chrome keep working after I close the last window", "Does Chrome show a home button")


@dataclass(frozen=True, repr=False)
class Clause:
    phrase: str
    options: tuple

    @property
    def digest(self):
        return sha256(self.phrase.encode("ascii")).digest()

    @property
    def supported(self):
        return tuple(k for k, _ in self.options)


def question(text, image):
    if type(image) is not str or image.lower() != "chrome.exe" or type(text) is not str or len(text) > 180:
        return ()
    text = text.replace("’", "'")
    if not text.isascii() or not text.isprintable() or status.request(text):
        return ()
    words = " ".join(text.lower().split()).removeprefix("please ")
    match = _PREFIX.fullmatch(re.sub(r"[?.]$", "", words))
    if not match:
        return ()
    parts = match[1].split(" and ")
    if len(parts) > 2 or len(set(parts)) != len(parts):
        return ()
    clauses = []
    for phrase in parts:
        tokens = phrase.split()
        if not 2 <= len(tokens) <= 18:
            return ()
        terms = set(tokens)
        groups = [group for vocabulary, group in _GROUPS if terms <= vocabulary]
        if len(groups) != 1:
            return ()
        group, = groups
        if "readprompt" in group and not (terms.intersection({"download", "downloads", "downloaded", "downloading"})
                                           or terms.intersection({"file", "files"}) and "save" in terms):
            return ()
        options = tuple((k, note) for k, (anchors, note) in group.items() if terms.intersection(anchors.split()))
        if not options:
            return ()
        clauses.append(Clause(phrase, options))
    return tuple(clauses)


def possible_routes(clauses):
    """Exclude duplicate switches and coalesce two controls on one page."""
    for pair in product(*(clause.supported for clause in clauses)):
        if routes := status.routes(pair):
            yield routes


def preview(clauses):
    names = " and ".join(" or ".join(status.CHECKS[k][1] for k in c.supported) for c in clauses)
    downloads = any(status.CHECKS[k][0] == "downloadprefs" for c in clauses for k in c.supported)
    note = " The page may show your download folder." if downloads else ""
    return f"Use local AI to identify the switch for each question. Check {names} in Chrome. No settings will change.{note}"


def offline_hint(clauses):
    names = list(dict.fromkeys(status.CHECKS[k][1] for c in clauses for k in c.supported))
    example = " and ".join(names[:2])
    return f'Enable local AI to interpret the question, or name the switches directly. Try “Check {example} in Chrome”.'


def _choose(router, clauses):
    lines = ["Match each question to the Chrome setting that controls the described behavior. "
             "Return one listed setting name per step. Choose abstain for an unclear or unsupported question. "
             "Do not guess whether the switch is on."]
    menus = []
    for i, clause in enumerate(clauses, 1):
        lines.append(f"step{i}: Does Chrome {clause.phrase}?")
        lines.extend(f"{status.CHECKS[k][1]}: {note}" for k, note in clause.options)
        menus.append({status.CHECKS[k][1]: k for k in clause.supported})
    result = router.choose_views("\n".join(lines), [list(menu) for menu in menus])
    if type(result) is not tuple or len(result) != len(menus):
        return ()
    return tuple(menu.get(label) if type(label) is str else None for menu, label in zip(menus, result))


@dataclass(frozen=True, repr=False)
class Selection:
    clauses: tuple
    keys: tuple
    inferred: bool

    @property
    def command(self):
        return "Check " + " and ".join(status.CHECKS[k][1] for k in self.keys) + " in Chrome"

    def remember(self, cache):
        for clause, key in zip(self.clauses, self.keys, strict=True):
            cache[clause.digest] = key
        while len(cache) > 16:
            cache.pop(next(iter(cache)))


def resolve(session, clauses, cache, boundary, stop):
    """Consume hints before dispatch. Only a fully verified read can restore them."""
    saved = [cache.pop(c.digest, None) for c in clauses]
    missing = tuple(c for c, key in zip(clauses, saved) if key not in c.supported)
    if missing:
        with DispatchGuard(boundary, stop) as guard:
            answers = session.model_call(
                lambda: session._infer(lambda router: _choose(router, missing)), check=guard.check)
            guard.check()
        if (type(answers) is not tuple or len(answers) != len(missing)
                or any(type(key) is not str or key not in c.supported for c, key in zip(missing, answers))):
            return None
        fresh = iter(answers)
        saved = [key if key in c.supported else next(fresh) for c, key in zip(clauses, saved)]
    selection = Selection(clauses, tuple(saved), bool(missing))
    if status.routes(selection.keys) and status.request(selection.command) == selection.keys:
        return selection

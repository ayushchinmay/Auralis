"""Local routing for explicitly scoped Windows questions. No desktop data."""
from dataclasses import dataclass
from hashlib import sha256
import re

from . import meaning, powertoys
from .settings_pages import PAGES, request


# Every non-verb word must belong to the question template or one domain.
# The model sees no protocol strings, control labels or app names.
_QUERY = re.compile(
    r"(?:where (?:can|do|should|would) i|how (?:can|do) i|show me where to) "
    r"((?:make|use|switch|choose|adjust|change|set|customize|configure|reduce|increase|"
    r"decrease|control|pick|select|find|see|check|view|manage|move|slow|speed) "
    r"[a-z]+(?: [a-z]+){1,15}) (?:in|on) windows(?: settings)?[?.!]?")
_COMMON = frozenset("""a an the my this to at by of with for from between per each individual single one
different all more less much how which what is are can i be when using used use uses
up down than other default main available device devices app apps application applications
program programs settings options set change adjust make""".split())
_GROUPS = (
    ("""disk drive space capacity free storage left remaining taking take takes most largest large
        installed list software temporary files cleanup automatic automatically often sense how much
        ram memory processor cpu pc computer specifications specs hardware model version edition build""", {
        "storage": "free disk space and categories of storage used on drives",
        "storagesense": "how often Storage Sense performs automatic cleanup of temporary files",
        "installed": "list of installed software, including app sizes and largest programs",
        "about": "PC hardware specifications, installed RAM, processor and Windows version or edition",
    }),
    ("""network internet local connections connection wired wireless wifi wi fi ethernet adapter
        adapters status connected list properties speed link hardware details""", {
        "network": "overview of internet connectivity and network status",
        "wifi": "wireless Wi-Fi network and connection properties",
        "ethernet": "wired Ethernet connection and properties",
        "advancednetwork": "all network adapters and advanced network settings",
    }),
    ("""sound sounds audio volume louder quieter loud quiet lower higher output input
        levels balance headphones headset speakers speaker microphone mic music plays
        playback recording recorded listen hear listening""", {
        "sound": "default speakers, microphone, system output or input and master volume",
        "mixer": "separate volume levels and audio devices for individual apps",
        "sounddevices": "list all sound input and output devices",
    }),
    ("""screen screens monitor monitors display displays resolution layout brightness brighter
        darker scale scaling size larger smaller refresh rate frequency hertz smoother
        graphics gpu performance adapter video card blue light warmer night colors""", {
        "display": "brightness, scaling, resolution and arranging monitors",
        "advanceddisplay": "monitor refresh rate, frequency in hertz and display information",
        "nightlight": "reduce blue light or make colors warmer at night",
        "graphics": "graphics card and GPU performance preference for an application",
    }),
    ("""pointer mouse cursor speed size color colour shape larger smaller easier visible visibility
        bigger brighter track see moves moving movement faster slower wheel scroll scrolling
        lines buttons clicks primary touchpad gestures taps sensitivity fingers swipe""", {
        "mouse": "pointer movement speed, buttons and wheel scrolling",
        "pointer": "pointer visibility, size, shape or color",
        "touchpad": "touchpad gestures, taps and sensitivity",
    }),
)
_DOMAINS = tuple((frozenset(words.split()), choices) for words, choices in _GROUPS)
_ANCHORS = frozenset("""audio sound sounds volume playback music speakers speaker microphone mic headset
headphones screen screens monitor monitors display displays graphics gpu refresh brightness blue
pointer mouse touchpad wheel cursor storage disk drive space installed software cleanup
ram processor cpu specifications specs edition network internet wired wireless wifi ethernet adapters""".split())

# A PowerToys question never widens the Windows Settings catalog. The
# model sees a few descriptions, without executable names or runner flags.
_TOOLS = (
    ("""window windows screens screen desktop desktops side zones zone layouts layout grid
        grids snap snapping divide split arrange organize positions placement pinned
        pin above top always stays stay keep visible others workspace group groups together
        open sets restore tiles tiling""", {
        "FancyZones": "snap windows into custom layouts, grids and zones on a screen",
        "AlwaysOnTop": "pin a window above other windows",
        "Workspaces": "launch groups of applications in saved positions",
    }),
    ("""key keys keyboard shortcuts shortcut mapping mappings remapping remap map swap
        reassign replace another letter letters show list guide combinations combination
        available caps lock escape hint hints help actions functions binding bindings act like""", {
        "KBM": "remap a key to another key or change a keyboard shortcut",
        "ShortcutGuide": "see a list of available Windows keyboard shortcuts",
    }),
    ("""screen region pixel pixels dimensions length size distance width height measure ruler
        colour colours color colors sample value values code codes hex point image images
        picture pictures text extract recognize read words visible copy grab select""", {
        "ColorPicker": "sample a color on screen and see its hex code",
        "MeasureTool": "measure screen dimensions or distances between pixels",
        "PowerOcr": "extract visible text from a picture or a screen region",
    }),
    ("""image images size sizes smaller larger resize dimensions photo photos picture pictures
        names name replace rename batch bulk multiple many files file once together pattern
        folder explorer quick preview previews see contents shrinking shrink""", {
        "ImageResizer": "change dimensions of photos and images in batches",
        "PowerRename": "change many file names using a search pattern",
        "Peek": "quickly preview a file from File Explorer",
    }),
)
_TOOL_GROUPS = tuple((frozenset(words.split()), group) for words, group in _TOOLS)
_TOOL_QUERY = re.compile(
    r"(?:where (?:can|do|should|would) i|how (?:can|do) i|show me where to) "
    r"((?:arrange|organize|snap|pin|keep|restore|split|divide|make|map|remap|swap|replace|"
    r"change|configure|customize|adjust|choose|find|see|view|check|measure|pick|sample|"
    r"extract|read|resize|preview|rename|shrink) [a-z]+(?: [a-z]+){1,15}) "
    r"in (?:microsoft )?power ?toys(?: settings)?[?.!]?")
_TOOL_ANCHORS = frozenset("""windows window layouts screen desktop keyboard key keys shortcut shortcuts
    pixel pixels color colour text photo photos image images pictures files file""".split())


@dataclass(frozen=True, repr=False)
class Question:
    phrase: str
    choices: tuple[str, ...]
    tools: bool = False

    @property
    def key(self):
        return sha256((b"powertoys:" if self.tools else b"windows:") + self.phrase.encode("ascii")).digest()


def question(text):
    if (type(text) is not str or len(text) > 140 or not text.isascii()
            or not text.isprintable() or request(text)):
        return None
    phrase = " ".join(text.lower().split()).removeprefix("please ")
    if match := _TOOL_QUERY.fullmatch(phrase):
        if powertoys.request(text) or not meaning.permitted(match[1]):
            return None
        terms = set(match[1].split()[1:]) - _COMMON - {"on", "in", "into", "it"}
        groups = [group for words, group in _TOOL_GROUPS if terms <= words]
        if terms.intersection(_TOOL_ANCHORS) and len(groups) == 1:
            return Question(match[1], tuple(groups[0]), tools=True)
        return None
    match = _QUERY.fullmatch(phrase)
    if not match or not meaning.permitted(match[1]):
        return None
    words = set(match[1].split()[1:]) - _COMMON
    if not words.intersection(_ANCHORS):
        return None
    groups = [group for terms, group in _DOMAINS if words <= terms]
    if len(groups) == 1:
        return Question(match[1], tuple(groups[0]))


def choose(session, goal, guard):
    source = _TOOL_GROUPS if goal.tools else _DOMAINS
    descriptions, = (group for _, group in source if tuple(group) == goal.choices)
    pages = powertoys.MODULES if goal.tools else PAGES
    product = "PowerToys" if goal.tools else "Windows"
    keys = {("page" + str(i) if goal.tools else key): key for i, key in enumerate(goal.choices, 1)}
    prompt = (f"Choose the {product} Settings page for the question. Return one listed target ID. "
              "Use abstain for unclear or unrelated questions.\n"
              + "\n".join(k + ": " + pages[v].heading + " - " + descriptions[v] for k, v in keys.items())
              + "\nabstain: unclear\nQuestion: Where can I " + goal.phrase + f" in {product}?")
    key, _ = session.model_call(
        lambda: session._infer(lambda router: router.choose(prompt, [*keys, "abstain"])),
        check=guard.check)
    guard.check()
    return keys.get(key) if type(key) is str else None

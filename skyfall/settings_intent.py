"""Local routing for explicitly scoped Windows questions. No desktop data."""
from dataclasses import dataclass
from hashlib import sha256
import re

from . import meaning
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


@dataclass(frozen=True, repr=False)
class Question:
    phrase: str
    choices: tuple[str, ...]

    @property
    def key(self):
        return sha256(self.phrase.encode("ascii")).digest()


def question(text):
    if (type(text) is not str or len(text) > 140 or not text.isascii()
            or not text.isprintable() or request(text)):
        return None
    match = _QUERY.fullmatch(" ".join(text.lower().split()).removeprefix("please "))
    if not match or not meaning.permitted(match[1]):
        return None
    words = set(match[1].split()[1:]) - _COMMON
    if not words.intersection(_ANCHORS):
        return None
    groups = [group for terms, group in _DOMAINS if words <= terms]
    if len(groups) == 1:
        return Question(match[1], tuple(groups[0]))


def choose(session, goal, guard):
    descriptions, = (group for _, group in _DOMAINS if tuple(group) == goal.choices)
    prompt = ("Choose the Windows Settings page for the question. Return one listed target ID. "
              "Use abstain for unclear or unrelated questions.\n"
              + "\n".join(k + ": " + PAGES[k].heading + " - " + v for k, v in descriptions.items())
              + "\nabstain: unclear\nQuestion: Where can I " + goal.phrase + " in Windows?")
    key, _ = session.model_call(
        lambda: session._infer(lambda router: router.choose(prompt, [*goal.choices, "abstain"])),
        check=guard.check)
    guard.check()
    return key if type(key) is str and key in goal.choices else None

"""Look for a preferences page by one exact title or a small set of equivalent titles."""
from dataclasses import dataclass
import re

from .audio_phrases import LATENCY, LATENCY_SETTINGS
from .settings_pages import request as windows_request
from .tree_goals import _label, eligible


# Alternatives for one leaf, never a route through multiple controls.
_GROUPS = (
    ("hotkeys", "keyboard shortcuts", "keyboard bindings", "keybindings"),
    ("units", "measurement units", "units of measure"),
    ("mouse", "mouse settings", "mouse controls", "mouse preferences"),
    ("colors", "colours", "color settings", "colour settings"),
    ("fonts", "font", "font settings", "typefaces"),
    ("language", "interface language", "ui language", "languages"),
    ("audio", "audio settings", "audio preferences"),
    ("audio devices", "audio device", "audio hardware", "sound devices"),
    ("audio output", "output device", "playback device", "audio output device"),
    ("audio input", "input device", "recording device", "audio input device"),
    ("layout", "layouts", "window layout", "workspace layout"),
    ("themes", "theme", "color theme", "colour theme"),
    ("display options", "display", "display settings"),
    ("grid", "grids", "grid settings", "grid options"),
    ("snapping", "snap settings", "snap options"),
    ("dimensions", "dimension settings", "dimension defaults"),
    ("routing", "routing settings", "routing options"),
    ("hardware acceleration", "gpu acceleration", "graphics acceleration", "hardware graphics acceleration"),
    ("frame rate", "frames per second", "framerate", "fps"),
    ("rendering backend", "graphics backend", "rendering engine", "renderer"),
    ("vertical sync", "vertical synchronization", "vsync", "v-sync"),
    ("midi", "midi settings", "midi devices"),
    ("playback", "audio playback", "playback settings"),
    ("sample rate", "sample rates", "audio sample rate"),
    ("buffer size", "audio buffer", "audio buffer size", "buffer settings"),
)
_TOPICS = {title: group for group in _GROUPS for title in group}
# Passive control names only. Page synonyms (e.g. "buffer settings")
# are broader and cannot establish that a particular field was found.
_CONTROL_GROUPS = (
    ("sample rate", "sampling rate", "sampling frequency", "audio sample rate"),
    ("buffer size", "buffer length", "audio buffer size", "audio buffer length"),
    ("input device", "recording device", "audio input device"),
    ("output device", "playback device", "audio output device"),
    ("font size", "text size"),
    ("color theme", "colour theme"),
    ("frame rate", "frames per second"),
    ("hardware acceleration", "hardware graphics acceleration"),
)
_CONTROL_NAMES = {name: group for group in _CONTROL_GROUPS for name in group}
# Only these fixed pairs can imply opening preferences from a picked app.
_CONTROL_PAIRS = (("playback offset", "playback volume"), ("input device", "output device"),
                  ("sample rate", "buffer size"), ("font size", "line spacing"))
# A control search must prove a visible selector, even if a page with
# exactly the right title exists. Only these single targets may imply
# entering app preferences from the main window.
_CONTROL_TARGETS = {
    "font size": "size of letters or text",
    "line spacing": "vertical distance between lines of text",
    "color theme": "light or dark appearance and color scheme",
    "input device": "choose the microphone or recording source",
    "output device": "choose the speakers, headphones or playback destination",
    "playback volume": "loudness of audio playback",
    "sample rate": "number of audio samples per second",
    "buffer size": "buffer length for audio dropout or latency issues",
    "frame rate": "limit the number of graphics frames per second",
    "hardware acceleration": "use the GPU to accelerate rendering",
    "scroll speed": "how fast the view scrolls",
    "mouse sensitivity": "how much the pointer moves with the mouse",
}
_LOCATE_CONTROL = re.compile(r"(?:find|show(?: me)?|where is) (?:the )?(.+) control")
_CONTROL_PURPOSE = re.compile(r"(?:find|show(?: me)?) (?:the )?control to (.+)")
_DIRECT_CONTROLS = {
    "font size": re.compile(
        r"(?:(?:make (?:the )?(?:text|letters|font|lettering) (?:larger|bigger|smaller))|"
        r"(?:increase|reduce|decrease) (?:the )?(?:text|font) size)"),
    "line spacing": re.compile(
        r"(?:increase|decrease|reduce|change|adjust) (?:the )?(?:line spacing|(?:space|gap) between lines)"),
    "color theme": re.compile(r"(?:use|choose|switch to) (?:a |the )?(?:light|dark) (?:theme|mode)"),
    "playback volume": re.compile(r"make (?:the )?(?:playback|music|audio playback) (?:louder|quieter)"),
    "scroll speed": re.compile(r"make (?:the )?(?:mouse wheel )?scroll(?:ing)? (?:faster|slower)"),
}
_PAIR_QUESTION = re.compile(r"where (?:are|can i find|can i adjust|do i change) (?:my |the )?(.+?) and (?:the )?(.+)")


def _known_pair(labels):
    return labels in _CONTROL_PAIRS or labels[::-1] in _CONTROL_PAIRS


def control_names(label):
    """Preserve the requested spelling first and keep each target independent."""
    return (label,) + tuple(name for name in _CONTROL_NAMES.get(label, ()) if name != label)


_ALIASES = {
    "keyboard shortcut": "hotkeys", "shortcut bindings": "hotkeys", "key bindings": "hotkeys",
    "unit of measurement": "units", "units of measurement": "units", "drawing units": "units",
    "mouse behavior": "mouse", "mouse sensitivity": "mouse", "mouse speed": "mouse",
    "color scheme": "colors", "colour scheme": "colors", "font size": "fonts",
    "user interface language": "language", "application language": "language",
    "sound device": "audio devices", "audio interface": "audio devices",
    "sound output": "audio output", "sound input": "audio input", "microphone": "audio input",
    "a microphone": "audio input",
    "workspace layouts": "layout", "window layouts": "layout", "grid spacing": "grid",
    "midi device": "midi", "audio buffers": "buffer size",
}
_EXACT = re.compile(r"(?:find|open|show(?: me)?|where is) (?:the )?(.+) page")
_PAIR = re.compile(
    r"(?:find|show(?: me)?|where are) both (?:the )?(.+?) and (?:the )?(.+) settings")
_CONTROL = re.compile(r"(?:find|open|show(?: me)?|where is|where can i find|where (?:can|do) i (?:adjust|change)) (?:the )?(.+) setting")
_SCOPED_TOPIC = re.compile(
    r"(?:where (?:is|are)|where can i find|take me to|go to|find|open|show(?: me)?) (?:the |my )?(.+)")
_PURPOSE = re.compile(
    r"(?:where (?:can|do|should) i|how (?:can|do) i|show me where to) "
    r"(?:change|adjust|configure|customize|choose|select|pick|set|edit) (?:my |the )?(.+)")
# These names identify settings even without the words "in preferences".
# A bare "Open ..." still needs explicit scope. Keep app guides separate.
_PICKED_QUESTION = re.compile(
    r"where (?:is|are|can i find|do i find) (?:(?:the|my) )?"
    r"(audio buffer(?: size)?|buffer size|sample rate|audio devices?|midi (?:devices|settings)|"
    r"audio (?:input|output)(?: device)?|(?:input|output|playback|recording) device|"
    r"keyboard shortcuts|key bindings|hotkeys|grid spacing|measurement units|interface language|"
    r"hardware acceleration|gpu acceleration|graphics acceleration|frame rate|framerate|fps|"
    r"rendering backend|graphics backend|vertical sync|vsync|v-sync|font size|snap settings)")
# A few common user goals have a single established settings destination.
# Match the entire question. Never infer a value or authorize editing it.
_LATENCY_LOOKUP = re.compile(
    rf"(?:where are|where can i find|show me|open|find) (?:the |my )?{LATENCY_SETTINGS}")
_AUDIO_GOAL = re.compile(
    r"(?:where (?:can|do|should) i|how (?:can|do) i|show me where to) "
    rf"(?:{LATENCY}|"
    r"(?:choose|select|pick|change) (?:my |the )?(headphones|speakers|microphone))")
# Only complete questions with one known destination bypass the model.
# Never normalize "card" outside the graphics phrase or strip extra clauses.
_DEVICE = r"(?:my |the )?(?:graphics (?:card|processor|processing unit)|gpu)"
_GOAL_PREFIX = re.compile(r"(?:where (?:can|do|should|would) i|how (?:can|do) i|show me where to) (.+)")
_DIRECT_GOALS = (
    ("hardware acceleration", re.compile(
        rf"(?:use {_DEVICE} (?:to (?:speed up|accelerate)|for) rendering|"
        rf"(?:speed up|accelerate) rendering (?:with|using) {_DEVICE})")),
    ("frame rate", re.compile(
        r"(?:limit|cap|increase|decrease|lower|reduce|adjust|set|change) (?:the |my )?"
        r"(?:frame rate|framerate|fps|frames per second)")),
    ("rendering backend", re.compile(
        r"(?:switch|choose|select|change) (?:the |my )?(?:rendering engine|graphics api|renderer|graphics backend)")),
    ("sample rate", re.compile(
        r"(?:adjust|set|change|choose|select|increase|lower) (?:the |my )?(?:audio )?sampling (?:frequency|rate)")),
    ("buffer size", re.compile(
        r"(?:adjust|set|change|increase|lower|reduce|decrease) (?:the |my )?(?:audio )?buffer (?:length|size)")),
    ("hotkeys", re.compile(
        r"(?:assign|remap|customize|change|edit) (?:the |my )?(?:keyboard shortcuts|shortcut keys|hotkeys|key bindings)"
        r"(?: for (?:commands|tools))?")),
)
_AUDIO_DESTINATIONS = {"headphones": "audio output", "speakers": "audio output", "microphone": "audio input"}
_RESERVED = re.compile(r"\b(?:windows|hotkeys? list|keyboard shortcuts list)\b")


@dataclass(frozen=True, repr=False)
class Search:
    labels: tuple[str, ...]
    control: bool = False
    read_audio: bool = False
    locate_controls: bool = False

    def __post_init__(self):
        if (type(self.labels) is not tuple or not 1 <= len(self.labels) <= 4 or type(self.control) is not bool
                or type(self.read_audio) is not bool or type(self.locate_controls) is not bool
                or not all(_label(label) and not _RESERVED.search(label) for label in self.labels)
                or (self.locate_controls and (not self.control or self.read_audio or not (
                    _known_pair(self.labels) or len(self.labels) == 1 and self.labels[0] in _CONTROL_TARGETS)))
                or (self.read_audio and (not self.control or self.labels != ("sample rate", "buffer size")))
                or (self.control and len(self.labels) > 2)
                or (self.control and len(self.labels) == 2 and self.labels[1] in control_names(self.labels[0]))
                or (not self.control and len(self.labels) > 1 and self.labels not in _GROUPS)):
            raise ValueError("Invalid settings page search")

    @property
    def can_locate(self):
        """Catalog searches that can enter settings from a picked app window."""
        return self.locate_controls or (not self.control and len(self.labels) > 1)

    @property
    def pair(self):
        return self.control and len(self.labels) == 2

    def command(self) -> str:
        if self.locate_controls:
            if not self.pair:
                return f"Find the {self.labels[0]} control in preferences"
            return f"Where are my {self.labels[0]} and {self.labels[1]} in preferences?"
        if self.read_audio:
            return "Read sample rate and buffer size in preferences"
        if self.pair:
            return f"Find both {self.labels[0].title()} and {self.labels[1].title()} settings in preferences"
        if self.control:
            return f"Find the {self.labels[0].title()} setting in preferences"
        if len(self.labels) == 1:
            return f"Find the {self.labels[0].title()} page in settings"
        return f"Where can I change {self.labels[0]} in preferences?"

    @property
    def preview(self) -> str:
        if self.control:
            def describe(label):
                variants = control_names(label)
                title = label.title().replace("Ui ", "UI ").replace("Midi", "MIDI")
                if len(variants) == 1:
                    return title
                return title + " (or " + ", ".join(variants[1:]) + ")"
            return " and ".join(map(describe, self.labels))
        if self.labels == _TOPICS["hardware acceleration"]:
            return "Hardware Acceleration, GPU Acceleration or Graphics Acceleration variants"
        names = [label.title().replace("Ui ", "UI ").replace("Midi", "MIDI").replace("Fps", "FPS")
                 for label in self.labels]
        return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]


def _question_body(text):
    phrase = re.sub(r"[.?!]$", "", " ".join(text.lower().split()).removeprefix("please "))
    body, _, scope = phrase.rpartition(" in ")
    return (body, True) if scope in ("settings", "preferences") else (phrase, False)


def previous_purpose(text):
    """Recover a former AI shortcut key for archival only, after a direct match."""
    from .page_intent import question
    body, _ = _question_body(text)
    return question(body)


def request(text, image=None, *, literal=True):
    if (type(text) is not str or not 1 <= len(text) <= 140 or not text.isascii() or not text.isprintable()
            or (image is not None and not eligible(image)) or windows_request(text)):
        return None
    body, scoped = _question_body(text)
    if not scoped and image is None:
        return None
    controls_allowed = not image or image.lower() not in ("pcbnew.exe", "eeschema.exe", "audacity.exe")
    if (scoped and controls_allowed
            and re.fullmatch(r"(?:read|check|what are) (?:my |the )?(?:audio )?"
                             r"(?:sample rate and buffer size|buffer size and sample rate)", body)):
        return Search(("sample rate", "buffer size"), control=True, read_audio=True)
    if match := _LOCATE_CONTROL.fullmatch(body):
        if controls_allowed and match[1] in _CONTROL_TARGETS:
            return Search((match[1],), control=True, locate_controls=True)
        return None
    described = _CONTROL_PURPOSE.fullmatch(body)
    if intent := described or _GOAL_PREFIX.fullmatch(body):
        for label, pattern in _DIRECT_CONTROLS.items():
            if pattern.fullmatch(intent[1]):
                return Search((label,), control=True, locate_controls=True) if controls_allowed else None
    if described:
        from .page_intent import control_question
        return control_question(described[1]) if controls_allowed else None
    if controls_allowed and (match := _PAIR_QUESTION.fullmatch(body)) and _known_pair(match.groups()):
        return Search(match.groups(), control=True, locate_controls=True)
    if match := _PAIR.fullmatch(body) or _CONTROL.fullmatch(body):
        if not controls_allowed:
            return None
        try:
            return Search(match.groups(), control=True)
        except ValueError:
            return None
    if scoped and (match := _EXACT.fullmatch(body)):
        label = match[1]
        return Search((label,)) if _label(label) and not _RESERVED.search(label) else None
    picked = image is not None and image.lower() not in ("pcbnew.exe", "eeschema.exe")
    if match := (_PURPOSE.fullmatch(body) or (scoped and _SCOPED_TOPIC.fullmatch(body)) or
                 (picked and _PICKED_QUESTION.fullmatch(body))):
        labels = _TOPICS.get(_ALIASES.get(match[1], match[1]))
        if labels:
            return Search(labels)
    if controls_allowed and (purpose := _GOAL_PREFIX.fullmatch(body)):
        for topic, pattern in _DIRECT_GOALS:
            if pattern.fullmatch(purpose[1]):
                return Search(_TOPICS[topic])
    if controls_allowed and _LATENCY_LOOKUP.fullmatch(body):
        return Search(_TOPICS["buffer size"])
    if controls_allowed and (match := _AUDIO_GOAL.fullmatch(body)):
        topic = _AUDIO_DESTINATIONS[match[1]] if match[1] else "buffer size"
        return Search(_TOPICS[topic])
    # An explicit preferences scope allows a literal caption even if the user
    # omits "setting". Preserve all known topics and action exclusions above.
    if literal and scoped and controls_allowed:
        pair = re.fullmatch(r"(?:where are|where can i find|find) (?:the )?([a-z][a-z -]+?) and "
                            r"(?:the )?([a-z][a-z -]+)", body)
        match = pair or re.fullmatch(r"(?:find|where is|where can i find) (?:the )?([a-z][a-z -]+)", body)
        if match and not re.search(r"\b(?:settings?|preferences?|options?|menu|dialog|my|your|find|how|"
                                   r"read|make|set|adjust|configure|use|launch|please|check|toggle|switch)\b",
                                   " ".join(match.groups())):
            try:
                return Search(match.groups(), control=True)
            except ValueError:
                return None
    from .page_intent import question
    return question(body)


def vocabulary(image) -> dict[str, str]:
    if image != "desktop-tabs" and not eligible(image):
        return {}
    phrases = ["Find the Units page in settings", "Find the Colors page in settings",
               "Find the Fonts page in settings", "Find the Channels page in settings",
               "Where can I change keyboard shortcuts", "Where can I change the units",
               "Where can I adjust the mouse", "Where can I change the grid",
               "Where can I change the fonts", "Where can I change the language",
               "Where can I change the theme", "Where can I change the layout",
               "Where do I switch from inches to millimeters",
               "How do I remap shortcuts for tools", "Where can I change the font size"]
    if image.lower() not in ("pcbnew.exe", "eeschema.exe"):
        if image.lower() != "audacity.exe":
            for labels in _CONTROL_PAIRS:
                pair = " and ".join(labels)
                phrases.extend((f"Where are my {pair}", f"Find both {pair} settings in preferences",
                                f"Open preferences and find both {pair} settings"))
            phrases.extend(("Where is hardware acceleration", "Where is the frame rate",
                            "Where can I make the text bigger", "Where can I make text smaller",
                            "Where can I increase the font size", "Where can I change the line spacing",
                            "How do I switch to dark mode", "How do I switch to light mode",
                            "Where can I make scrolling faster", "Where can I make scrolling slower",
                            "Open preferences to make the text bigger", "Now where can I make the text bigger",
                            "Where can I change the rendering backend", "Where is vertical sync",
                            "Where can I use my graphics card to speed up rendering",
                            "Where can I use my graphics processor to speed up rendering",
                            "How do I cap my frame rate", "Where can I switch the renderer",
                            "Where can I adjust the audio buffer length", "Where can I change the sampling frequency",
                            "Where can I remap keyboard shortcuts",
                            "Now where can I adjust buffering for audio recordings",
                            "Now where do I switch from inches to millimeters",
                            "Now where is the buffer size", "Now where is the sample rate",
                            "Now where are the keyboard shortcuts", "Now where are the audio devices",
                            "Now where can I reduce audio latency",
                            "Read sample rate and buffer size in preferences",
                            "Open preferences and read sample rate and buffer size",
                            "Find the playback offset setting in preferences",
                            "Open preferences and find the playback offset setting",
                            "Open preferences and find the scroll speed setting",
                            "Find the line spacing setting in preferences"))
        phrases.extend(("Where is the buffer size", "Where is the sample rate", "Where are the audio devices",
                        "Where are the keyboard shortcuts", "Where are the midi settings",
                        "Where can I find the grid spacing", "Where can I find the interface language",
                        "Open preferences and find the buffer size", "Open preferences to reduce audio latency",
                        "Open settings and find keyboard shortcuts", "Open preferences and find audio devices",
                        "Open settings and find the language", "Open preferences and find the sample rate",
                        "Where can I change the audio device", "Where can I adjust the buffer size",
                        "Where do I choose the audio output", "Where do I choose the audio input",
                        "Where is the output device", "Where is the input device",
                        "Open preferences and find the playback device", "Open preferences and find the recording device",
                        "Where is the buffer size in settings", "Open audio devices in preferences",
                        "Where is the sample rate in settings", "Show me where to adjust the sample rate",
                        "Where can I reduce audio latency", "Where can I choose a microphone",
                        "Where can I lower audio latency", "Where can I choose my headphones",
                        "Where can I choose my microphone",
                        "Where can I reduce latency for audio recordings",
                        "Open preferences to reduce latency for audio recordings",
                        "Where can I lower recording latency", "Where can I reduce playback latency",
                        "Where can I reduce audio latency while recording",
                        "Where can I adjust buffering for audio recordings",
                        "Open preferences to adjust buffering for audio recordings",
                        "Where do I change the sample rate", "Where can I change the midi settings",
                        "Where can I adjust the playback settings"))
    return {text.lower(): text for text in phrases}

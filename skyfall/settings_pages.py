"""Fixed Windows 11 Settings destinations. User text never becomes a URI or parameter.

URI reference https://learn.microsoft.com/windows/apps/develop/launch/launch-settings
The native helper must verify the requested heading. Some Windows builds redirect
display-advanced to its parent, and hardware-dependent pages may be unavailable.
"""
from dataclasses import dataclass
import re
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class Page:
    uri: str
    heading: str
    path: str


def _page(uri, path):
    return Page(uri, path.rsplit(" → ", 1)[-1], path)


PAGES = MappingProxyType({
    "home": _page("ms-settings:", "Windows Settings → Home"),
    "about": _page("ms-settings:about", "System → About"),
    "troubleshoot": _page("ms-settings:troubleshoot", "System → Troubleshoot"),
    "storagesense": _page("ms-settings:storagepolicies", "System → Storage → Storage Sense"),
    "usb": _page("ms-settings:usb", "Bluetooth & devices → USB"),
    "autoplay": _page("ms-settings:autoplay", "Bluetooth & devices → AutoPlay"),
    "ethernet": _page("ms-settings:network-ethernet", "Network & internet → Ethernet"),
    "advancednetwork": _page("ms-settings:network-advancedsettings", "Network & internet → Advanced network settings"),
    "installed": _page("ms-settings:appsfeatures", "Apps → Installed apps"),
    "gamebar": _page("ms-settings:gaming-gamebar", "Gaming → Game Bar"),
    "captures": _page("ms-settings:gaming-gamedvr", "Gaming → Captures"),
    "display": _page("ms-settings:display", "System → Display"),
    "advanceddisplay": _page("ms-settings:display-advanced", "System → Display → Advanced display"),
    "graphics": _page("ms-settings:display-advancedgraphics", "System → Display → Graphics"),
    "nightlight": _page("ms-settings:nightlight", "System → Display → Night light"),
    "sound": _page("ms-settings:sound", "System → Sound"),
    "mixer": _page("ms-settings:apps-volume", "System → Sound → Volume mixer"),
    "sounddevices": _page("ms-settings:sound-devices", "System → Sound → All sound devices"),
    "notifications": _page("ms-settings:notifications", "System → Notifications"),
    "power": _page("ms-settings:powersleep", "System → Power & battery"),
    "storage": _page("ms-settings:storagesense", "System → Storage"),
    "multitasking": _page("ms-settings:multitasking", "System → Multitasking"),
    "bluetooth": _page("ms-settings:bluetooth", "Bluetooth & devices"),
    "printers": _page("ms-settings:printers", "Bluetooth & devices → Printers & scanners"),
    "mouse": _page("ms-settings:mousetouchpad", "Bluetooth & devices → Mouse"),
    "touchpad": _page("ms-settings:devices-touchpad", "Bluetooth & devices → Touchpad"),
    "wifi": _page("ms-settings:network-wifi", "Network & internet → Wi-Fi"),
    "network": _page("ms-settings:network-status", "Network & internet"),
    "background": _page("ms-settings:personalization-background", "Personalization → Background"),
    "colors": _page("ms-settings:personalization-colors", "Personalization → Colors"),
    "themes": _page("ms-settings:themes", "Personalization → Themes"),
    "fonts": _page("ms-settings:fonts", "Personalization → Fonts"),
    "start": _page("ms-settings:personalization-start", "Personalization → Start"),
    "taskbar": _page("ms-settings:taskbar", "Personalization → Taskbar"),
    "defaults": _page("ms-settings:defaultapps", "Apps → Default apps"),
    "startup": _page("ms-settings:startupapps", "Apps → Startup"),
    "video": _page("ms-settings:videoplayback", "Apps → Video playback"),
    "datetime": _page("ms-settings:dateandtime", "Time & language → Date & time"),
    "language": _page("ms-settings:regionlanguage", "Time & language → Language & region"),
    "typing": _page("ms-settings:typing", "Time & language → Typing"),
    "gamemode": _page("ms-settings:gaming-gamemode", "Gaming → Game Mode"),
    "textsize": _page("ms-settings:easeofaccess-display", "Accessibility → Text size"),
    "effects": _page("ms-settings:easeofaccess-visualeffects", "Accessibility → Visual effects"),
    "pointer": _page("ms-settings:easeofaccess-mousepointer", "Accessibility → Mouse pointer and touch"),
    "magnifier": _page("ms-settings:easeofaccess-magnifier", "Accessibility → Magnifier"),
    "contrast": _page("ms-settings:easeofaccess-highcontrast", "Accessibility → Contrast themes"),
    "filters": _page("ms-settings:easeofaccess-colorfilter", "Accessibility → Color filters"),
    "captions": _page("ms-settings:easeofaccess-closedcaptioning", "Accessibility → Captions"),
    "keyboard": _page("ms-settings:easeofaccess-keyboard", "Accessibility → Keyboard"),
    "cursor": _page("ms-settings:easeofaccess-cursor", "Accessibility → Text cursor"),
    "narrator": _page("ms-settings:easeofaccess-narrator", "Accessibility → Narrator"),
})


# Only these pages may take a second step from their exact parent.
CHILD_PAGES = tuple(PAGES[key] for key in ("advanceddisplay", "graphics", "mixer", "sounddevices"))


def catalog_resource() -> bytes:
    return ("\n".join(sorted({page.uri for page in PAGES.values()})) + "\n").encode("ascii")


# Full subjects only. A subject with an app-specific meaning needs an explicit Windows scope.
_ALIASES = {
    "about": ("device specifications", "system specifications", "pc specs",
              "windows version", "windows specifications", "installed ram", "processor model"),
    "troubleshoot": ("troubleshooting", "troubleshooters"),
    "usb": ("usb devices", "u s b"),
    "autoplay": ("auto play",),
    "ethernet": ("wired network", "wired connection"),
    "advancednetwork": ("advanced network", "network adapters", "network adapter"),
    "installed": ("installed applications", "installed programs", "apps and features"),
    "gamebar": ("xbox game bar",),
    "captures": ("capture", "game captures", "game recording", "game recordings"),
    "display": ("screen resolution", "display resolution", "display scaling", "screen brightness",
                "screen orientation", "multiple displays", "monitor layout", "primary monitor", "brightness"),
    "advanceddisplay": ("refresh rate", "screen refresh rate", "monitor refresh rate", "display refresh rate"),
    "graphics": ("graphics preferences", "gpu preferences"),
    "sound": ("speakers", "default speakers", "microphone", "default microphone", "speaker", "audio",
              "audio output", "sound output", "output device", "audio input", "input device", "sound input",
              "audio output device", "audio input device", "default audio output", "microphone volume"),
    "mixer": ("app volume", "volume for each app", "volume per app"),
    "sounddevices": ("sound devices", "audio devices"),
    "notifications": ("notification", "do not disturb"),
    "power": ("power", "battery", "power mode", "power and sleep", "sleep timer", "screen timeout"),
    "storage": ("disk space", "storage space"),
    "multitasking": ("snap windows", "snap layouts"),
    "bluetooth": ("bluetooth",),
    "printers": ("printer", "printers", "scanners", "default printer"),
    "mouse": ("mouse speed", "mouse pointer speed", "mouse wheel"),
    "touchpad": ("touchpad gestures", "touchpad sensitivity"),
    "wifi": ("wifi", "wi fi", "wireless network"),
    "network": ("network", "internet"),
    "background": ("desktop background", "wallpaper", "desktop wallpaper"),
    "colors": ("color", "dark mode", "accent color", "light mode"),
    "themes": ("theme", "desktop theme"),
    "start": ("start menu",),
    "defaults": ("default applications", "default browser"),
    "startup": ("startup apps", "startup programs"),
    "datetime": ("time zone", "date", "time"),
    "language": ("language", "region", "display language"),
    "effects": ("animations", "transparency effects"),
    "pointer": ("mouse pointer", "mouse pointer size", "mouse pointer color"),
    "contrast": ("high contrast",),
    "captions": ("closed captions",),
    "keyboard": ("sticky keys", "filter keys", "on screen keyboard"),
    "cursor": ("text cursor thickness", "text cursor indicator"),
}
_DIRECT = frozenset({
    "advanced display", "volume mixer", "night light", "startup apps", "default apps",
    "installed apps", "installed programs", "installed applications", "apps and features",
    "storage sense", "advanced network", "network adapters", "pc specs", "device specifications",
})
_UNSCOPED = _DIRECT | frozenset({
    "ethernet", "wired network", "installed ram", "troubleshooters",
    "display", "screen resolution", "display resolution", "display scaling", "screen brightness",
    "screen orientation", "multiple displays", "monitor layout", "primary monitor",
    "refresh rate", "screen refresh rate", "monitor refresh rate", "display refresh rate",
    "sound", "speakers", "default speakers", "speaker", "volume for each app",
    "volume per app", "bluetooth", "bluetooth and devices", "wi-fi", "wi fi", "wifi",
    "printers and scanners", "default printer", "touchpad", "touchpad gestures", "touchpad sensitivity",
    "mouse pointer speed", "mouse pointer size", "mouse pointer color", "power and battery", "power and sleep",
    "screen timeout", "disk space", "snap layouts", "desktop background", "desktop wallpaper",
    "taskbar", "start menu", "time zone", "sticky keys", "filter keys",
})
_PURPOSES = {
    "see which apps are installed": "installed",
    "see which programs are installed": "installed",
    "check how much ram i have": "about",
    "see how much ram i have": "about",
    "see which version of windows i have": "about",
    "check my windows version": "about",
    "see my windows version": "about",
    "check my windows specifications": "about",
    "find my network adapters": "advancednetwork",
    "see my network adapters": "advancednetwork",
    "manage automatic storage cleanup": "storagesense",
    "find the windows troubleshooters": "troubleshoot",
    "change which speakers windows uses": "sound",
    "choose which speakers windows uses": "sound",
    "choose which speakers my computer uses": "sound",
    "change which speakers my pc uses": "sound",
    "change which microphone windows uses": "sound",
    "choose which microphone windows uses": "sound",
    "choose where sound plays": "sound",
    "change where sound plays": "sound",
    "adjust volume for individual apps": "mixer",
    "make one app quieter": "mixer",
    "change the volume of one app": "mixer",
    "reduce blue light on my screen": "nightlight",
    "make my mouse pointer bigger": "pointer",
    "change the volume of individual apps": "mixer",
    "pair bluetooth headphones": "bluetooth",
    "pair a bluetooth device": "bluetooth",
    "add a printer": "printers",
    "change which apps start with windows": "startup",
    "choose which apps start with windows": "startup",
    "change how long my screen stays on": "power",
    "see how much disk space i have": "storage",
}


def _subjects():
    # If two destinations acquire the same name, decline the ambiguous request.
    index = {}
    for key, page in PAGES.items():
        heading = page.heading.lower().replace(" & ", " and ")
        for term in (heading, *_ALIASES.get(key, ())):
            index[term] = page if index.get(term, page) == page else None
    return MappingProxyType(index)


_SUBJECTS = _subjects()


def search_terms(key):
    """Search terms only. The guide always dispatches its fixed command."""
    return " ".join(("windows settings", PAGES[key].path, *_ALIASES.get(key, ()),
                     *(phrase for phrase, destination in _PURPOSES.items() if destination == key))).casefold()


_NAV = re.compile(r"(?:open|show(?: me)?|go to|take me to|where (?:is|are)|help me find) (?:(?:the|my) )?(.+)")
_QUESTION = re.compile(r"(?:where (?:can|do|should) i|how (?:can|do) i) (.+)")
_PURPOSE = re.compile(r"(?:change|adjust|choose|select|set|manage|find|check|see|view|customize|open) (?:the |my )?(.+)")
_SCOPE = re.compile(r"(.+) (?:in|on) windows( settings)?")


def request(text) -> Page | None:
    if type(text) is not str or not 1 <= len(text) <= 140 or not text.isascii() or not text.isprintable():
        return None
    words = " ".join(text.lower().split()).removeprefix("please ").replace(" & ", " and ")
    if not re.fullmatch(r"[a-z -]+[.?!]?", words):
        return None
    words = words.rstrip(".?!")
    question = _QUESTION.fullmatch(words)
    intent = question or _NAV.fullmatch(words)
    if not intent:
        return None
    subject = intent[1]
    if not question and subject in ("windows settings", "windows settings app"):
        return PAGES["home"]
    scope = _SCOPE.fullmatch(subject)
    if scope:
        subject = scope[1]
    if question:
        if scope and subject in ("make text bigger", "make text larger"):
            return PAGES["textsize"]
        if subject in _PURPOSES:
            if scope and "windows" in subject.split():
                return None
            return PAGES[_PURPOSES[subject]]
        purpose = _PURPOSE.fullmatch(subject)
        if not purpose:
            return None
        subject = purpose[1]
    prefix = subject.startswith("windows ")
    if prefix and scope:
        return None
    subject = subject.removeprefix("windows ")
    if (prefix or scope) and subject.startswith("settings for "):
        return _SUBJECTS.get(subject.removeprefix("settings for "))
    topic = subject.removesuffix(" settings")
    if not prefix and not scope and topic not in _UNSCOPED:
        return None
    if (not question and not subject.endswith(" settings") and not (scope and scope[2])
            and topic not in _DIRECT):
        return None
    return _SUBJECTS.get(topic)


def vocabulary() -> tuple[str, ...]:
    """Short public forms shared by the named and puzzle speech contexts."""
    return (
        "open installed apps", "open storage sense", "open advanced network settings",
        "open windows ethernet settings", "open windows game bar settings", "open windows capture settings",
        "open windows auto play settings", "open windows u s b settings",
        "where can i check how much ram i have", "where can i find the windows troubleshooters",
        "open windows settings", "open volume mixer", "open startup apps", "open default apps",
        "where can i change my refresh rate", "where can i choose my speakers in windows",
        "where can i change which speakers windows uses", "open bluetooth settings in windows",
        "open windows bluetooth settings", "open windows sound settings", "open windows display settings",
        "open windows volume mixer settings", "open windows night light settings",
        "open windows mouse settings", "open windows touchpad settings", "open windows printer settings",
        "open windows wi fi settings", "open windows notifications settings", "open windows taskbar settings",
        "open windows power settings", "open windows startup apps settings", "open windows storage settings",
        "where can i change my screen resolution", "where can i change my desktop background",
        "where can i make one app quieter in windows", "where can i reduce blue light on my screen",
        "where can i make my mouse pointer bigger",
        "where can i change my time zone", "where can i make text bigger in windows",
    )

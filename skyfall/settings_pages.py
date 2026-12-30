"""Fixed Windows 11 Settings destinations. User text never becomes a URI or parameter.

URI reference https://learn.microsoft.com/windows/apps/develop/launch/launch-settings
The native helper must verify the requested heading. Some Windows builds redirect
display-advanced to its parent, and hardware-dependent pages may be unavailable.
"""
from dataclasses import dataclass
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

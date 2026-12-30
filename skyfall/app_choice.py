"""Use a user-named alternative only while the entire request is still pending."""
import re

from . import app_sequence, launch, navigation
from .ollama import ProbeError


_names = "|".join(re.escape(name) for name, app in launch.ALIASES.items()
                  if app in navigation.APP_NAMES)
_pair = re.compile(rf"\bin ({_names}) or ({_names})(?=,? (?:and )?then |$)")


def plans(text):
    if not isinstance(text, str) or len(text) > 240 or not text.isprintable():
        return ()
    text = " ".join(text.lower().split()).removesuffix(".")
    if text.count(" or ") != 1 or not (match := _pair.search(text)):
        return ()
    options = []
    for name in match.groups():
        command = text[:match.start(1)] + name + text[match.end():]
        steps = app_sequence.parse(command)
        if not steps and (app := navigation.named_app(command)):
            steps = (app_sequence.Step(app, command),)
        if not steps or any(not s.command or s != app_sequence.Step(s.app, s.command)
                            or not s.routes() for s in steps):
            return ()
        options.append(steps)
    first, second = options
    if len(first) != len(second):
        return ()
    changed = [(a.app, b.app) for a, b in zip(first, second) if a.app != b.app]
    if changed != [tuple(launch.ALIASES[name] for name in match.groups())]:
        return ()

    def keys(steps):
        return tuple(tuple(key for _, key in step.routes()) for step in steps)
    return tuple(options) if keys(first) == keys(second) else ()


def preview(panel):
    choices = [" • ".join(step.describe(False) for step in steps)
               for steps in plans(panel.text.get())]
    panel.message("Use running apps only", "\nIf unavailable, try ".join(choices))


def run(work, options, boundary, stop, progress):
    from .ask import Review
    work.discard()
    work.last_menu = work.tool_context = work.tab_context = work.app_replay = None
    for steps in options:
        if stop.is_set():
            raise ProbeError("tabs_cancelled")
        try:
            return app_sequence.execute(work, steps, boundary, stop, ai=False, startup=False,
                                        explicit=False, progress=progress)
        except app_sequence.Unavailable:
            continue
        finally:
            # A fixed replay would silently discard the original preference.
            work.app_replay = None
    return Review("navigation", "Required windows missing",
                  "Open the apps for either option and try again.", "abstain")

"""Search public, fixed navigation routes without interpreting the search text."""
from dataclasses import dataclass
from functools import cache

from . import chrome_status, editors, launch, navigation, powertoys, settings_pages


@dataclass(frozen=True)
class Tool:
    app: str
    key: str
    title: str
    path: str
    command: str
    keywords: str


@cache
def catalog():
    groups = []
    for app, name in navigation.APP_NAMES.items():
        destinations = editors.DESTINATIONS.get(app)
        if destinations:
            keys = destinations.keys()
        elif app in ("chrome", "msedge"):
            library = ("bookmarks", "history") if app == "chrome" else ("favorites", "history")
            keys = ("tasks", "downloads", "extensions", "settings", "findpage", *library, *navigation.SECTIONS)
        else:
            continue
        tools = []
        for key in keys:
            title = navigation.LABELS[key]
            command = f"Open {title} in {name}"
            if navigation.fixed_plan(command, app + ".exe") != ((app, key),):
                continue
            path = navigation.preview_path(app, key)
            aliases = destinations[key].aliases if destinations else ()
            keywords = " ".join((name, title, path, *launch.CATALOG[app].aliases, *aliases))
            tools.append(Tool(app, key, title, path, command, keywords.casefold()))
        if tools:
            groups.append((name, tuple(tools)))
        if app == "chrome":
            checks = []
            for key, (page, title, aliases) in chrome_status.CHECKS.items():
                path = navigation.preview_path(app, page)
                keywords = " ".join(("chrome check read", path, title, *aliases)).casefold()
                checks.append(Tool(app, key, title, path, f"Check {title} in Chrome", keywords))
            groups.append(("Chrome settings checks", tuple(checks)))
    pages = []
    for key, page in settings_pages.PAGES.items():
        command = f"Open Windows {page.heading.removesuffix(' settings')} settings"
        if settings_pages.request(command) == page:
            pages.append(Tool("windows", key, page.heading, page.path, command, settings_pages.search_terms(key)))
    groups.append(("Windows Settings", tuple(pages)))
    groups.append(("PowerToys", tuple(
        Tool("powertoys", key, module.heading, f"PowerToys → {module.heading}", module.command,
             " ".join(("powertoys power toys settings", module.heading, module.spoken, *module.topics)).casefold())
        for key, module in powertoys.MODULES.items())))
    return tuple(groups)


def browse(query):
    terms = query[:120].casefold().split()
    return [(name, found) for name, rows in catalog()
            if (found := tuple(row for row in rows if all(t in row.keywords for t in terms)))]

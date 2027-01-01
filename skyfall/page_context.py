"""Bind in-page actions to browser-owned evidence, never just a title."""
import re
from urllib.parse import parse_qs, urlsplit


def address(view):
    bars = [e["value"] for e in view.get("elements", ()) if e.get("toolbar")
            and not e.get("content") and not e.get("focused") and e.get("value")]
    return bars[0] if len(bars) == 1 else ""


def url(raw):
    try:
        if re.match(r"^127\.0\.0\.1:\d+(?:/|$)", raw):
            raw = "http://" + raw
        parsed = urlsplit(raw if "://" in raw else "https://" + raw)
        if (parsed.scheme == "http" and parsed.hostname == "127.0.0.1" and parsed.port
                and parsed.username is None):
            return parsed
        if (parsed.scheme == "https" and parsed.hostname and "." in parsed.hostname
                and not parsed.username and not parsed.password and parsed.port in (None, 443)):
            return parsed
    except ValueError:
        pass


def selected(view):
    tabs = [e.get("runtime") for e in view.get("elements", ()) if e["role"] == "tabitem"
            and not e.get("content") and e.get("state") == "selected"]
    return tabs[0] if len(tabs) == 1 else None


def link_arrived(before, after, item):
    dest, actual = url(item.get("link", "")), url(address(after))
    return bool(dest and actual and address(before) != address(after) and dest.port == actual.port
                and dest.scheme == actual.scheme
                and dest.hostname.removeprefix("www.") == actual.hostname.removeprefix("www.")
                and dest.path.rstrip("/") == actual.path.rstrip("/")
                and (not dest.query or dest.query == actual.query))


def search(agent, view, query, stop, progress):
    raw, tab = address(view), selected(view)
    page = url(raw)
    fields = [e for e in view["elements"] if e.get("content") and e["role"] in ("edit", "combobox")
              and re.match(r"^search\b", e["label"], re.I)]
    qualifier = re.fullmatch(r"(.+?) (?:on|in) ([\w.-]+)", query, re.I)
    if qualifier:
        query, site = qualifier.groups()
        name = page.hostname.removeprefix("www.") if page else ""
        if site.casefold() not in (name, name.split(".")[0] if name.count(".")==1 else ""):
            return False, "The requested site isn't verified in this tab."
    if not page or not tab or len(fields) != 1 or fields[0].get("value") != "":
        return False, "No unique empty page search field. Try an explicit web search."
    field = fields[0]
    progress("Searching on " + page.hostname + "…")
    agent.point(field, stop)
    stop.check()
    result = agent.desktop.request("pageSearch", revision=view["revision"], id=str(field["id"]),
                                   value=query, address=raw, tab=tab)
    if result.get("status") != "dispatched":
        return False, result.get("reason", "Search stopped.")
    for _ in range(8):
        stop.cancelled.wait(.2)
        stop.check()
        after = agent.desktop.snapshot()
        if (after.get("status") != "ok" or after.get("protectedContent") or selected(after) != tab
                or any(after.get(k) != view[k] for k in ("pid", "hwnd"))):
            break
        new = url(address(after))
        if new and (new.scheme,new.hostname,new.port) == (page.scheme,page.hostname,page.port) and address(after) != raw:
            if any(query in values for values in parse_qs(new.query).values()):
                return True, f"Search address verified on {page.hostname}."
    return False, "Page search sent once. Results unconfirmed."

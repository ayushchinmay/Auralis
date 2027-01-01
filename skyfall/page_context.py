"""Bind in-page actions to browser-owned evidence, never just a title."""
import re
import time
from urllib.parse import parse_qs, urlsplit
from .interaction import sensitive
from .websites import SITES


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
    return bool(dest and actual and same_tab(before, after) and address(before) != address(after) and dest.port == actual.port
                and dest.scheme == actual.scheme
                and dest.hostname.removeprefix("www.") == actual.hostname.removeprefix("www.")
                and dest.path.rstrip("/") == actual.path.rstrip("/")
                and dest.query == actual.query and dest.fragment == actual.fragment)


def same_tab(before, after):
    return bool(after.get("status") == "ok" and after.get("browser") and not after.get("protectedContent")
                and selected(before) and selected(before) == selected(after)
                and all(before.get(k) and before[k] == after.get(k) for k in ("hwnd", "pid")))


def link_request(text):
    return re.fullmatch(r"(?:please )?(?:click|open|follow) (?:on )?(?:the )?"
                        r"(?:(first|second|third|leftmost|rightmost|left|right|top|bottom) )?"
                        r"(link|result)(?: (?:named|called) (.+?)| to open (.+))?",
                        text.strip().rstrip(".!?"), re.I)


def choose(view, match):
    order, role, name, site = (s.casefold() if s else "" for s in match.groups())
    links = [e for e in view["elements"] if e["role"] == "hyperlink" and e.get("content")
             and not e.get("nav") and e.get("width", 0)>0 and e.get("height", 0)>0]
    headings = [e for e in links if e.get("heading")]
    if role == "result" or (order in ("first","second","third") and headings):
        links = headings
    if name:
        links = [e for e in links if e["label"].strip().casefold() == name.strip('"“”')]
    if not links or (not order and len(links) != 1):
        return None
    if order in ("first", "second", "third"):
        links.sort(key=lambda e:(e["y"]-e["height"]//2, e["x"]-e["width"]//2))
        index = ("first","second","third").index(order)
        if index >= len(links):
            return None
        item = links[index]
        if sum((e["x"],e["y"]) == (item["x"],item["y"]) for e in links) != 1:
            return None
    else:
        axis = "x" if order.startswith(("left","right")) else "y"
        links.sort(key=lambda e:e[axis], reverse=order.startswith(("right","bottom")))
        item = links[0]
        if len(links)>1 and item[axis] == links[1][axis]:
            return None
    dest = url(item.get("link", ""))
    if not dest or not item.get("runtime") or sensitive(item["label"]):
        return None
    if site:
        expected = next((url(v) for k,v in SITES.items() if k.casefold() == site), None)
        if (not expected or dest.hostname.removeprefix("www.") != expected.hostname.removeprefix("www.")
                or (expected.path and dest.path.rstrip("/") != expected.path.rstrip("/"))):
            return None
    return item


def dispatch(host, view, item):
    raw, tab = address(view), selected(view)
    if (not tab or not url(raw) or not url(item.get("link","")) or not item.get("content")
            or sensitive(item["label"]) or view.get("protectedContent")):
        return dict(status="blocked", reason="Could not verify the tab or link.")
    return host.request("pageLink", revision=view["revision"], id=str(item["id"]),
                        value=item["link"], address=raw, tab=tab)


def follow(agent, before, request, stop, progress):
    match = link_request(request)
    item = choose(before, match) if match else None
    if not item or not same_tab(before, before) or not url(address(before)):
        return False, "No unambiguous link matches in this tab."
    progress("Checking the link…")
    agent.point(item, stop)
    stop.check()
    current = agent.desktop.snapshot()
    if not same_tab(before, current) or address(current) != address(before):
        return False, "The page changed. Nothing clicked."
    target = choose(current, match)
    if not target or any(item[k] != target[k] for k in ("runtime","label","link")):
        return False, "The requested link changed. Nothing clicked."
    stop.check()
    result = dispatch(agent.desktop, current, target)
    if result.get("status") != "dispatched":
        return False, result.get("reason", "Link activation unconfirmed.")
    return verify_navigation(agent.desktop, current, target, stop)


def navigation_observations(host, before, stop):
    """Poll after a single dispatch. A loading renderer can omit the tab."""
    deadline = time.monotonic() + 12
    for attempt in range(24):
        stop.cancelled.wait(min(.15 + attempt * .1, .6))
        stop.check()
        after = host.snapshot()
        stop.check()
        if same_tab(before, after):
            yield after
        elif (after.get("protectedContent") or
              any(after.get(k) is not None and after[k] != before.get(k) for k in ("hwnd", "pid")) or
              (selected(after) and selected(after) != selected(before))):
            return
        if time.monotonic() >= deadline:
            break


def verify_navigation(host, current, target, stop):
    for after in navigation_observations(host, current, stop):
        if link_arrived(current, after, target):
            return True, "Link destination verified in this tab."
    return False, "Link activated once. Destination unconfirmed."


def history(host, view, direction, stop):
    raw = address(view)
    if not same_tab(view, view) or not url(raw):
        return False, "I couldn't verify the active page."
    stop.check()
    result = host.request("pageHistory", revision=view["revision"], value=direction,
                          address=raw, tab=selected(view))
    if result.get("status") != "dispatched":
        return False, result.get("reason", "Browser history unavailable.")
    for after in navigation_observations(host, view, stop):
        new = address(after)
        if url(new) and url(new) != url(raw):
            return True, f"Browser {direction} invoked. Address changed in this tab."
    return False, "History action sent once. Page change unconfirmed."


def search(agent, view, query, stop, progress):
    raw, tab = address(view), selected(view)
    page = url(raw)
    qualifier = re.fullmatch(r"(.+?) (?:on|in) ([\w.-]+)", query, re.I)
    if qualifier:
        query, site = qualifier.groups()
        name = page.hostname.removeprefix("www.") if page else ""
        if site.casefold() not in (name, name.split(".")[0] if name.count(".")==1 else ""):
            return False, "The requested site isn't verified in this tab."
    if not page or not tab:
        return False, "I couldn't verify the active page."
    # A new renderer can expose the toolbar before its controls. Only wait
    # for absence. Never retry an ambiguous field or an action.
    for attempt in range(3):
        fields = [e for e in view["elements"] if e.get("content") and e["role"] in ("edit", "combobox")
                  and re.match(r"^search\b", e["label"], re.I)]
        if fields or attempt == 2:
            break
        stop.cancelled.wait(.15)
        stop.check()
        fresh = agent.desktop.snapshot()
        if not same_tab(view, fresh) or address(fresh) != raw:
            return False, "Page changed before search. Nothing submitted."
        view = fresh
    if len(fields) != 1 or fields[0].get("value") != "":
        return False, "No unique empty page search field. Try an explicit web search."
    field = fields[0]
    progress("Searching on " + page.hostname + "…")
    agent.point(field, stop)
    stop.check()
    result = agent.desktop.request("pageSearch", revision=view["revision"], id=str(field["id"]),
                                   value=query, address=raw, tab=tab)
    if result.get("status") != "ready" or not result.get("grant"):
        return False, result.get("reason", "Search entry unconfirmed.")
    stop.check()
    result = agent.desktop.request("pageSubmit", value=result["grant"])
    if result.get("status") != "dispatched":
        return False, result.get("reason", "Search stopped.")
    for after in navigation_observations(agent.desktop, view, stop):
        new = url(address(after))
        if new and (new.scheme,new.hostname,new.port) == (page.scheme,page.hostname,page.port) and address(after) != raw:
            if any(query in values for values in parse_qs(new.query).values()):
                return True, f"Search address verified on {page.hostname}."
    return False, "Page search sent once. Results unconfirmed."

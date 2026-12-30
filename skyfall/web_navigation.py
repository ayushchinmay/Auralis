"""Open a literal user-supplied HTTPS destination and check the foreground address."""
import os
from string import ascii_letters, digits
from time import monotonic
from urllib.parse import urlsplit

HOST_CHARS = frozenset(ascii_letters + digits + "-")
PATH_CHARS = HOST_CHARS | frozenset("._~/")


def canonical(value):
    """One plain DNS name and an optional simple path. No credentials, ports or query data."""
    if not value or len(value) > 500 or not value.isascii() or not value.isprintable():
        return None
    if not value.lower().startswith("https://"):
        value = "https://" + value
    if any(c in value for c in "?#\\"):
        return None
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    host = parsed.netloc.lower()
    names = host.split(".")
    if (len(names) < 2 or len(host) > 253 or len(names[-1]) < 2 or not names[-1].isalpha()
            or any(not (1 <= len(label) <= 63) or label.startswith("-") or label.endswith("-")
                   or not set(label) <= HOST_CHARS for label in names)):
        return None
    if not set(parsed.path) <= PATH_CHARS or set(parsed.path.split("/")) & {".", ".."}:
        return None
    return "https://" + host + (parsed.path or "/")


def requested_url(goal, proposal):
    url = canonical(proposal)
    if url:
        for word in goal.split():
            if canonical(word.strip("“”\"'").rstrip(",.!")) == url:
                return url
    return None


def navigate(host, url, cancelled, *, launch=None, timeout=8):
    # The only value passed to ShellExecute is the validated URL, never a command or a model argument.
    if canonical(url) != url or not url or cancelled.is_set():
        return dict(status="blocked", reason="No confirmed address to open.")
    try:
        (launch or os.startfile)(url)
    except OSError:
        return dict(status="failed", reason="Windows could not open the default browser.")
    deadline = monotonic() + timeout
    while monotonic() < deadline and not cancelled.is_set():
        result = host.request("address", value=url)
        if result["status"] == "ok":
            if not cancelled.is_set() and host.request("front")["hwnd"] == result["hwnd"]:
                return result
            break
        if result["status"] != "pending":
            return result
        cancelled.wait(.2)
    return dict(status="failed", reason="I couldn’t verify the address in the foreground browser.")

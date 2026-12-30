"""Local drafting and single-use approval to create one Word document or static page."""

from collections import Counter
from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from . import pages
from .advice import SENSITIVE
from .config import unique_keys
from .ollama import ProbeError
from .photo_store import Folder, regular

WRITER = "/usr/bin/libreoffice"
WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9 _-]{0,47}", re.ASCII)
TYPES = b"""<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Override PartName="/word/document.xml"
 ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
LINKS = f"""<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="{REL}/officeDocument" Target="word/document.xml"/>
</Relationships>""".encode()


def validate(text):
    if (type(text) is not str or not text.strip() or len(text) > 4000 or text.count("\n") >= 48
            or any(c != "\n" and not c.isprintable() for c in text) or SENSITIVE.search(text)):
        raise ProbeError("document_text")
    return text


_DETAIL = re.compile(
    r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|tomorrow|yesterday|"
    r"january|february|march|april|may(?=\s+\d)|(?<=\d\s)may|june|july|august|september|october|"
    r"november|december)\b|\d+(?:[:./-]\d+)*(?:\s*[ap]\.?m\b\.?)?", re.I)


def _details(text):
    return Counter(re.sub(r"\s*([ap])\.?m\.?$", r"\1m", m[0].lower()) for m in _DETAIL.finditer(text))


def _brief(task):
    validate(task)
    if len(task) > 480 or len(task.encode("utf-8")) > 1024 or "\n" in task:
        raise ProbeError("document_text")


_NAME = r"(?P<name>[^\W\d_]{1,40}(?:[’'-][^\W\d_]{1,24})?)"
_WRITE = (r"(?:create a new (?:(?:pages|word|writer) )?document and )?"
          r"(?:write|draft|compose) (?:a|an) (?:(?:short|brief|polite) )?")
_NOTE = _WRITE + r"(?:letter|note|message) (?:to|for) " + _NAME
_FORMS = (
    (r"invite " + _NAME + r" to ", "invite"),
    (_NOTE + r" inviting (?:them|him|her) to ", "invite"),
    (_WRITE + r"invitation to " + _NAME + r" for ", "invite"),
    (r"remind " + _NAME + r" about ", "remind"),
    (_WRITE + r"reminder (?:to|for) " + _NAME + r" about ", "remind"),
    (r"thank " + _NAME + r" for ", "thank"),
    (_NOTE + r" thanking (?:them|him|her) for ", "thank"),
    (_WRITE + r"thank[ -]you note to " + _NAME + r" for ", "thank"),
)
_QUICK = tuple((re.compile(form + r"(?P<topic>[^\W_][\w ’'&,:-]{0,158}[\w’'])\.?", re.I), kind)
               for form, kind in _FORMS)


def quick_draft(task):
    """User-selected templates only. Never open a model, editor or file here."""
    _brief(task)
    for pattern, kind in _QUICK:
        match = pattern.fullmatch(task.strip())
        if not match:
            continue
        name, topic = match.group("name", "topic")
        if (not name[0].isupper() or name.casefold() in {"me", "us", "them", "him", "her", "everyone"}
                or not any(c.isalpha() for c in topic)
                or re.search(r"\b(?:then|also|instead|send|email|save|delete|attach|include|mention|forward|"
                             r"ignore|download|upload|sign|cc|bcc)\b", topic, re.I)):
            return None
        if kind == "invite":
            body = f"Please join me for {topic}. Let me know if you can make it."
        elif kind == "remind":
            body = f"Just a reminder about {topic}. Let me know if you have any questions."
        else:
            body = f"Thank you for {topic}. I really appreciate it."
        text = validate(f"Hi {name},\n{body}")
        if _details(text) == _details(task):
            return text
    return None


def compose(router, task):
    """Only the user's brief crosses the loopback boundary. The reply can supply text alone."""
    _brief(task)
    prompt = (
        "You are a concise writer. Return JSON with a single text field containing the final document. "
        "Write 2 to 4 short sentences. Use newline escapes between paragraphs. "
        "For a letter or note start with a greeting on its own line and end with the last sentence. "
        "Omit signatures, placeholders and metadata. Copy names, numbers, days and times exactly. "
        "Use only facts in the request. Never perform actions. User request: "
        + json.dumps(task, ensure_ascii=False))
    # Quantities and identifiers lack a clock suffix and are easy to drop or turn into dates.
    details = [m[0] for m in _DETAIL.finditer(task)]
    if any(value.isdecimal() for value in details):
        prompt += ("\nRequired details to include exactly: " + json.dumps(details)
                   + ". Do not add dates, times, deadlines, quantities or relative dates such as today. "
                   "Do not sign the document.")
    schema = {"type": "object", "required": ["text"], "additionalProperties": False,
              "properties": {"text": {"type": "string", "maxLength": 1600}}}
    request = {**router.request, "options": {**router.request["options"], "num_predict": 256}}
    reply, _ = router._generate(prompt, schema, request)
    try:
        obj = json.loads(reply["response"], object_pairs_hook=unique_keys)
        text = obj["text"]
    except (ValueError, TypeError, KeyError, RecursionError):
        raise ProbeError("invalid_decision") from None
    if (reply.get("done") is not True or reply.get("done_reason") == "length"
            or set(obj) != {"text"} or type(text) is not str or len(text) > 1600
            or _details(text) != _details(task) or re.search(r"[\[\]{}]|https?://", text, re.I)):
        raise ProbeError("invalid_decision")
    return validate(text).strip(" \n")


def draft(session, task, stop):
    _brief(task)
    return session.model_call(lambda: session._infer(lambda router: compose(router, task)), stop)


def draft_page(session, task, stop):
    _brief(task)
    heading, count = pages.constraints(task)
    return session.model_call(lambda: session._infer(lambda router: pages.compose(router, task, heading, count)), stop)


def package(text):
    """One text run per line. No embedded objects, hyperlinks, fields, metadata or macros."""
    root = ET.Element("w:document", {"xmlns:w": WORD})
    body = ET.SubElement(root, "w:body")
    for line in validate(text).split("\n"):
        paragraph = ET.SubElement(body, "w:p")
        props = ET.SubElement(paragraph, "w:pPr")
        ET.SubElement(props, "w:spacing", {"w:after": "160", "w:line": "300", "w:lineRule": "auto"})
        run = ET.SubElement(paragraph, "w:r")
        ET.SubElement(ET.SubElement(run, "w:rPr"), "w:sz", {"w:val": "24"})
        ET.SubElement(run, "w:t", {"xml:space": "preserve"}).text = line
    section = ET.SubElement(body, "w:sectPr")
    ET.SubElement(section, "w:pgMar", {"w:" + k: str(v) for k, v in
                  dict(top=1440, left=1440, right=1440, bottom=1440, header=720, footer=720, gutter=0).items()})
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", TYPES)
        archive.writestr("_rels/.rels", LINKS)
        archive.writestr("word/document.xml", ET.tostring(root, encoding="utf-8", xml_declaration=True))
    return buffer.getvalue()


@dataclass(frozen=True, repr=False)
class Review:
    risk = "file_write"
    folder: Path
    name: str
    text: str
    key: tuple
    writer: bool
    expires: float
    page: bool = False
    browser: tuple | None = None


def _location(store, name):
    return store.path / name if store.directory is None else name


def _absent(store, name):
    try:
        os.stat(_location(store, name), dir_fd=store.directory, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise ProbeError("document_exists")


def _verified(store, name, stamp, data):
    store.verify()
    path = _location(store, name)
    info = os.stat(path, dir_fd=store.directory, follow_symlinks=False)
    if regular(info, len(data)) != stamp:
        raise ProbeError("document_unverified")
    flags = os.O_RDONLY | (os.O_BINARY if os.name == "nt" else os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(os.open(path, flags, dir_fd=store.directory), "rb") as check:
        if (regular(os.fstat(check.fileno()), len(data)) != stamp or check.read(len(data) + 1) != data
                or regular(os.fstat(check.fileno()), len(data)) != stamp):
            raise ProbeError("document_unverified")
    store.verify()


class Documents:
    """A reviewed path can only transition from absent to created, never replace or unlink."""
    def __init__(self):
        self.pending = None
        self.created = self.verified = False
        self.process = None

    def discard(self):
        self.pending = None

    def preview(self, folder, name, text, *, writer=False, page=False, browser=False):
        self.discard()
        self.created = self.verified = False
        validate(text)
        if (type(name) is not str or type(page) is not bool or type(browser) is not bool
                or not name.endswith(".html" if page else ".docx")
                or not NAME.fullmatch(name[:-5]) or name[:-5].endswith(" ")
                or re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[0-9]", name[:-5], re.I)
                or type(writer) is not bool or (page and writer) or (browser and not page)):
            raise ProbeError("document_name")
        if page:
            pages.outline(text)
        viewer = pages.browser() if browser else None
        if browser and not viewer:
            raise ProbeError("page_browser")
        if writer and (sys.platform != "linux" or not os.access(WRITER, os.X_OK)):
            raise ProbeError("document_writer")
        try:
            with Folder(folder) as store:
                _absent(store, name)
                store.verify()
                self.pending = Review(store.path, name, text, (store.parent_key, store.key),
                                      writer, time.monotonic() + 60, page, viewer)
        except (OSError, ValueError):
            raise ProbeError("document_folder") from None
        return self.pending

    def confirm(self, review, guard):
        pending, self.pending = self.pending, None
        if pending is None or review is not pending or guard is None:
            raise ProbeError("document_stale")

        def ready():
            guard.check()
            if time.monotonic() >= review.expires:
                raise ProbeError("document_stale")

        ready()
        data = pages.render(review.text) if review.page else package(review.text)
        try:
            with Folder(review.folder) as store:
                if review.key != (store.parent_key, store.key):
                    raise ProbeError("document_stale")
                _absent(store, review.name)
                flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
                flags |= os.O_BINARY if os.name == "nt" else os.O_NOFOLLOW
                store.verify()
                ready()
                fd = os.open(_location(store, review.name), flags, 0o600, dir_fd=store.directory)
                self.created = True
                with os.fdopen(fd, "wb") as handle:
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
                    stamp = regular(os.fstat(handle.fileno()), len(data))
                _verified(store, review.name, stamp, data)
                self.verified = True
                if review.browser:
                    if pages.browser() != review.browser:
                        raise ProbeError("page_browser")
                    command = [*review.browser, (review.folder / review.name).as_uri()]
                    # Browser discovery can take time. Reject a changed file before handoff.
                    self.verified = False
                    _verified(store, review.name, stamp, data)
                    self.verified = True
                    ready()
                    self.process = subprocess.Popen(
                        command, cwd=str(Path(command[0]).parent), stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                if review.writer:
                    ready()
                    self.process = subprocess.Popen(
                        [WRITER, "--writer", str(review.folder / review.name)], cwd="/",
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        start_new_session=True)
        except FileExistsError:
            raise ProbeError("document_exists") from None
        except (OSError, ValueError):
            failure = "page_browser" if review.browser else "document_writer"
            raise ProbeError(failure if self.verified else "document_unverified") from None
        return review.folder / review.name

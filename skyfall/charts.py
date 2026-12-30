"""Bounded, offline PowerPoint chart conversion. Never extract or launch a deck."""
from dataclasses import dataclass
import io
import math
import os
from pathlib import Path
import posixpath
import re
import time
from xml.etree import ElementTree as ET
import zipfile
import zlib

from .documents import NAME, REL, _absent, _location, _verified
from .photo_store import Folder, regular
from .ollama import ProbeError

TASK = re.compile(r"(?:turn|convert|change) (?:this|the|a) pie chart (?:into|to) a (?:horizontal )?"
                  r"bar chart and (?:hide|remove) (?:its|the) legend[.!]?", re.I)
C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{" + REL + "}"
LINK = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"
LIMIT = 8 * 1024 * 1024


def require(ok):
    if not ok:
        raise ProbeError("chart_format")


def xml(raw):
    require(len(raw) <= 2 * 1024 * 1024 and b"\0" not in raw and b"<!" not in raw)
    text = raw.decode("utf-8-sig")
    require("<?" not in text.removeprefix("<?xml "))
    if text.startswith("<?xml "):
        encoding = re.search(r"""encoding\s*=\s*["']([^"']+)""", text.partition("?>")[0], re.I)
        require(not encoding or encoding[1].lower() in ("utf-8", "utf8"))
    depth = count = 0
    reader = ET.iterparse(io.StringIO(text), events=("start", "end"))
    for event, node in reader:
        if event == "start":
            depth += 1
            count += 1
            require(depth <= 64 and count <= 30000)
        else:
            depth -= 1
    return reader.root


def contents(data, workbook=False):
    require(0 < len(data) <= LIMIT and data.startswith(b"PK\x03\x04") and data.count(b"PK\x01\x02") <= 512)
    parts, seen = {}, set()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        require(len(archive.filelist) <= 512 and sum(z.file_size for z in archive.filelist) <= LIMIT * 3)
        for z in archive.filelist:
            key = z.filename
            lower = key.casefold()
            require(key == z.orig_filename and lower not in seen and len(key) <= 200
                    and z.compress_type in (0, 8) and not z.flag_bits & 1 and 0 < z.file_size <= LIMIT
                    and (key == "[Content_Types].xml" or re.fullmatch(r"[\w ./-]+", key, re.ASCII))
                    and all(part not in ("", ".", "..") for part in key.split("/"))
                    and not any(bad in lower for bad in ("_xmlsignatures", "activex", "vbaproject", "externallinks")))
            seen.add(lower)
            raw = archive.read(z)
            if lower.endswith((".xml", ".rels")):
                root = xml(raw)
                if lower.endswith(".rels"):
                    for edge in root:
                        target = edge.get("Target", "")
                        require(edge.tag == LINK and edge.get("TargetMode", "Internal") == "Internal"
                                and target and not target.startswith("//") and not re.search(r"[:\\%?#]", target)
                                and edge.get("Type", "").rsplit("/", 1)[-1].lower()
                                not in ("oleobject", "hyperlink", "control", "externallink"))
                if key == "[Content_Types].xml":
                    for item in root:
                        mime = item.get("ContentType", "").lower()
                        require(not any(x in mime for x in ("macroenabled", "activex", "vbaproject", "oleobject")))
                for node in root.iter():
                    require(not any(k.endswith("}link") for k in node.attrib))
                    if node.tag == C+"f":
                        require(re.fullmatch(r"(?:[\w]+|'[\w ]+')!\$?[A-Z]{1,3}\$?[0-9]{1,7}"
                                             r"(?::\$?[A-Z]{1,3}\$?[0-9]{1,7})?", node.text or ""))
                if workbook:
                    require(not any(n.tag.endswith("}f") for n in root.iter()))
            elif not workbook and re.fullmatch(r"ppt/printerSettings/printerSettings[0-9]+\.bin", key):
                require(len(raw) <= 65536)
            elif not workbook and re.fullmatch(r"ppt/embeddings/[\w .-]+\.xlsx", key):
                require(len(raw) <= 1024 * 1024 and "xl/workbook.xml" in contents(raw, True))
            else:
                require(not workbook and lower.endswith((".png", ".jpg", ".jpeg")))
            parts[key] = raw
    require("[Content_Types].xml" in parts and "_rels/.rels" in parts)
    return parts


def linked(parts, parent, element, kind):
    folder, name = posixpath.split(parent)
    edges = xml(parts[posixpath.join(folder, "_rels", name + ".rels")])
    matches = [edge for edge in edges if edge.get("Id") == element.get(R+"id") and edge.get("Id")]
    require(len(matches) == 1 and matches[0].get("Type") == REL + "/" + kind)
    return posixpath.normpath(posixpath.join(folder, matches[0].get("Target"))).lstrip("/")


def locate(parts):
    deck = "ppt/presentation.xml"
    targets = [edge.get("Target", "").lstrip("/") for edge in xml(parts["_rels/.rels"])
               if edge.get("Type") == REL + "/officeDocument"]
    require(targets == [deck])
    root = xml(parts[deck])
    require(root.tag == P+"presentation")
    charts = [k for k in parts if re.fullmatch(r"ppt/charts/chart\d+\.xml", k)]
    require(len(charts) == 1)
    types = xml(parts["[Content_Types].xml"])
    for path, expected in ((deck, "presentationml.presentation.main+xml"), (charts[0], "drawingml.chart+xml")):
        matches = [item.get("ContentType") for item in types if item.get("PartName") == "/" + path]
        require(matches == ["application/vnd.openxmlformats-officedocument." + expected])
    owners = []
    refs = root.findall(P+"sldIdLst/"+P+"sldId")
    require(1 <= len(refs) <= 100 and len(parts["ppt/_rels/presentation.xml.rels"]) <= 65536)
    seen = set()
    for number, ref in enumerate(refs, 1):
        slide = linked(parts, deck, ref, "slide")
        require(slide not in seen and re.fullmatch(r"ppt/slides/slide\d+\.xml", slide))
        seen.add(slide)
        for shape in xml(parts[slide]).iter(C+"chart"):
            require(not owners and linked(parts, slide, shape, "chart") == charts[0])
            owners.append(number)
    require(len(owners) == 1)
    return charts[0], owners[0]


def points(parent):
    cached = parent.findall(".//"+C+"pt")
    require(1 <= len(cached) <= 64)
    require([p.get("idx") for p in cached] == [str(i) for i in range(len(cached))])
    values = [p.findtext(C+"v") for p in cached]
    require(all(v and v.isprintable() and len(v) <= 96 for v in values))
    return values


def axis(plot, kind, number, cross, position):
    node = ET.Element(C+kind)
    ET.SubElement(node, C+"axId", val=number)
    ET.SubElement(ET.SubElement(node, C+"scaling"), C+"orientation", val="minMax")
    for tag, value in (("delete", "0"), ("axPos", position), ("tickLblPos", "nextTo"),
                       ("crossAx", cross), ("crosses", "autoZero")):
        ET.SubElement(node, C+tag, val=value)
    if kind == "valAx":
        ET.SubElement(node, C+"crossBetween", val="between")
    plot.insert(list(plot).index(plot.find(C+"barChart")) + (1 if kind == "catAx" else 2), node)


def convert(data):
    try:
        parts = contents(data)
        key, slide = locate(parts)
        root = xml(parts[key])
        # Prefix-valued attributes in compatibility extensions would no longer
        # be reliable when ElementTree assigns new namespace prefixes.
        for alternate in list(root):
            if alternate.tag == "{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent":
                fallback = alternate.find("{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback")
                require(fallback is not None and len(fallback) == 1 and fallback[0].tag == C+"style")
                root.insert(list(root).index(alternate), fallback[0])
                root.remove(alternate)
        chart = root.find(C+"chart")
        plot = chart.find(C+"plotArea")
        pie = plot.find(C+"pieChart")
        require(root.tag == C+"chartSpace" and pie is not None
                and len([n for n in plot if n.tag.endswith("Chart")]) == 1
                and len(pie.findall(C+"ser")) == 1 and len(chart.findall(C+"legend")) == 1
                and all(n.tag not in (C+"catAx", C+"valAx", C+"dateAx") for n in plot)
                and not any(n.tag.endswith("}AlternateContent") for n in root.iter())
                and not any(k.endswith("}Ignorable") for n in root.iter() for k in n.attrib))
        series = pie.find(C+"ser")
        labels = points(series.find(C+"cat"))
        values = points(series.find(C+"val"))
        require(len(labels) == len(values) and all(re.fullmatch(r"[+]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?", v)
                                                  and math.isfinite(float(v)) for v in values))
        # Reuse the category and value nodes, including workbook references.
        bar = ET.Element(C+"barChart")
        for tag, value in (("barDir", "bar"), ("grouping", "clustered"), ("varyColors", "0")):
            ET.SubElement(bar, C+tag, val=value)
        for parent in (series, *series.findall(C+"dPt")):
            for item in list(parent):
                if item.tag in (C+"explosion", C+"dLbls"):
                    parent.remove(item)
        bar.append(series)
        for value in ("101", "102"):
            ET.SubElement(bar, C+"axId", val=value)
        plot.insert(list(plot).index(pie), bar)
        plot.remove(pie)
        axis(plot, "catAx", "101", "102", "l")
        axis(plot, "valAx", "102", "101", "b")
        chart.remove(chart.find(C+"legend"))
        parts[key] = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, raw in parts.items():
                archive.writestr(name, raw)
        result = out.getvalue()
        require(len(result) <= LIMIT)
        return result, slide, tuple(zip(labels, values))
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError, ET.ParseError, zipfile.BadZipFile,
            NotImplementedError, zlib.error, RuntimeError) as exc:
        raise ProbeError("chart_format") from exc


def source(store, name):
    path = _location(store, name)
    if os.name == "nt":
        # A new file would lose Windows' download warning. Refuse marked files.
        try:
            mark = os.open(str(path) + ":Zone.Identifier", os.O_RDONLY | os.O_BINARY)
        except FileNotFoundError:
            pass
        else:
            os.close(mark)
            raise ProbeError("chart_source")
    stamp = regular(os.stat(path, dir_fd=store.directory, follow_symlinks=False), LIMIT)
    flags = os.O_RDONLY | (os.O_BINARY if os.name == "nt" else os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(os.open(path, flags, dir_fd=store.directory), "rb") as file:
        if regular(os.fstat(file.fileno()), LIMIT) != stamp:
            raise ProbeError("document_stale")
        data = file.read(LIMIT + 1)
        if len(data) != stamp[2] or regular(os.fstat(file.fileno()), LIMIT) != stamp:
            raise ProbeError("document_stale")
    store.verify()
    return stamp, data


@dataclass(frozen=True, repr=False)
class Review:
    risk = "file_write"
    path: Path
    target: str
    folder: tuple
    original: tuple
    payload: bytes
    slide: int
    rows: tuple
    expires: float


class ReviewedCopy:
    pending = None
    created = False

    def preview(self, path):
        self.pending = None
        self.created = False
        path = Path(path)
        if (path.suffix.lower() != self.extension or not NAME.fullmatch(path.stem) or path.stem.endswith(" ")
                or re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[0-9]", path.stem, re.I)):
            raise ProbeError("chart_source")
        target = path.stem + self.output
        with Folder(path.parent) as store:
            _absent(store, target)
            original = source(store, path.name)
            data, number, rows = self.convert(original[1])
            self.pending = Review(path, target, (store.parent_key, store.key), original, data,
                                  number, rows, time.monotonic() + 60)
        return self.pending

    def confirm(self, review, guard):
        current, self.pending = self.pending, None
        if current is None or current is not review or guard is None:
            raise ProbeError("document_stale")

        def ready():
            guard.check()
            if time.monotonic() >= review.expires:
                raise ProbeError("document_stale")
        ready()
        with Folder(review.path.parent) as store:
            if (store.parent_key, store.key) != review.folder or source(store, review.path.name) != review.original:
                raise ProbeError("document_stale")
            _absent(store, review.target)
            store.verify()
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | (os.O_BINARY if os.name == "nt" else os.O_NOFOLLOW)
            ready()
            fd = os.open(_location(store, review.target), flags, 0o600, dir_fd=store.directory)
            self.created = True
            with os.fdopen(fd, "wb") as out:
                out.write(review.payload)
                out.flush()
                os.fsync(out.fileno())
                stamp = regular(os.fstat(out.fileno()), LIMIT)
            _verified(store, review.target, stamp, review.payload)
        return review.path.with_name(review.target)


class Charts(ReviewedCopy):
    extension = ".pptx"
    output = "-bars.pptx"
    convert = staticmethod(convert)

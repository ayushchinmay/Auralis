"""Synthetic presentation test. Never accept a user deck or open a personal profile."""
import io
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

from benchmarks.linux_lab import check, private_x11
from skyfall.audit import branch
from skyfall.charts import TASK


def fixture(labels=("East", "West", "North"), values=(13, 45, 27)):
    base = "http://schemas.openxmlformats.org/"
    rel = base + "officeDocument/2006/relationships"
    drawing = base + "drawingml/2006/"
    pres = base + "presentationml/2006/main"
    def links(kind, target):
        return (f'<Relationships xmlns="{base}package/2006/relationships">'
                f'<Relationship Id="rId1" Type="{rel}/{kind}" Target="{target}"/></Relationships>')
    def cache(kind, data):
        pts = "".join(f'<c:pt idx="{i}"><c:v>{v}</c:v></c:pt>' for i, v in enumerate(data))
        return f'<c:{kind}><c:ptCount val="{len(data)}"/>{pts}</c:{kind}>'
    mime = "application/vnd.openxmlformats-officedocument."
    parts = {
        "[Content_Types].xml": f"""<Types xmlns="{base}package/2006/content-types">
        <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
        <Default Extension="xml" ContentType="application/xml"/>
        <Override PartName="/ppt/presentation.xml" ContentType="{mime}presentationml.presentation.main+xml"/>
        <Override PartName="/ppt/slides/slide1.xml" ContentType="{mime}presentationml.slide+xml"/>
        <Override PartName="/ppt/charts/chart1.xml" ContentType="{mime}drawingml.chart+xml"/></Types>""",
        "_rels/.rels": links("officeDocument", "ppt/presentation.xml"),
        "ppt/_rels/presentation.xml.rels": links("slide", "slides/slide1.xml"),
        "ppt/slides/_rels/slide1.xml.rels": links("chart", "../charts/chart1.xml"),
        "ppt/presentation.xml": f"""<p:presentation xmlns:p="{pres}" xmlns:r="{rel}">
        <p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst>
        <p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>""",
        "ppt/slides/slide1.xml": f"""<p:sld xmlns:p="{pres}" xmlns:r="{rel}" xmlns:a="{drawing}main">
        <p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
        <p:grpSpPr/><p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="2" name="Sales"/>
        <p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr>
        <p:xfrm><a:off x="950000" y="950000"/><a:ext cx="9800000" cy="4750000"/></p:xfrm>
        <a:graphic><a:graphicData uri="{drawing}chart"><c:chart xmlns:c="{drawing}chart" r:id="rId1"/>
        </a:graphicData></a:graphic></p:graphicFrame></p:spTree></p:cSld></p:sld>""",
        "ppt/charts/chart1.xml": f"""<c:chartSpace xmlns:c="{drawing}chart"><c:chart>
        <c:plotArea><c:layout/><c:pieChart><c:varyColors val="1"/><c:ser><c:idx val="0"/><c:order val="0"/>
        <c:cat>{cache("strLit", labels)}</c:cat><c:val>{cache("numLit", values)}</c:val>
        </c:ser></c:pieChart></c:plotArea><c:legend><c:legendPos val="r"/></c:legend>
        <c:plotVisOnly val="1"/></c:chart></c:chartSpace>""",
    }
    stream = io.BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as out:
        for name, text in parts.items():
            out.writestr(name, text)
    return stream.getvalue()


def inspect(path, pie):
    chart = "{urn:oasis:names:tc:opendocument:xmlns:chart:1.0}"
    office = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
    with ZipFile(path) as archive:
        xml = ET.fromstring(archive.read("Object 1/content.xml"))
    node = xml.find(".//"+chart+"chart")
    check(node.get(chart+"class") == ("chart:circle" if pie else "chart:bar"), "chart class")
    check((node.find(chart+"legend") is not None) == pie, "legend")
    if not pie:
        check(any(n.get(chart+"vertical") == "true" for n in xml.iter()), "swapped axes")
    check([n.get(office+"value") for n in xml.iter() if n.get(office+"value")] == ["13", "45", "27"], "values")
    check([n.text for n in xml.iter() if n.text in ("East", "West", "North")] == ["East", "West", "North"], "labels")


def presentation(labels=("East", "West", "North"), values=(13, 45, 27)):
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    data = CategoryChartData()
    data.categories = labels
    data.add_series("Sales", values)
    chart = slide.shapes.add_chart(XL_CHART_TYPE.PIE, Inches(1), Inches(1), Inches(8), Inches(5), data).chart
    chart.has_legend = True
    stream = io.BytesIO()
    deck.save(stream)
    return stream.getvalue()


def reference(raw, scenario="keynote-chart", pattern=TASK):
    import json
    from hashlib import sha1
    from benchmarks.compare_directions import RESULTS_BLOB
    check(sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == RESULTS_BLOB, "reference")
    rows = [r for r in json.loads(raw)["results"] if r["scenario_id"] == scenario
            and r["tool"] in ("skydive", "freefall")]
    check(len(rows) == 2 and rows[0]["instruction"] == rows[1]["instruction"]
          and pattern.fullmatch(rows[0]["instruction"]), "instruction")
    return rows[0]["instruction"], {r["tool"]: [r["pass"], r["ms"], r["input_mode"]] for r in rows}


def trial(panel, root, raw, task):
    from unittest.mock import patch
    from pptx import Presentation
    from pptx.enum.chart import XL_CHART_TYPE
    source = root/"before.pptx"
    source.write_bytes(raw)
    output = root/"before-bars.pptx"
    start = time.monotonic()

    def ms():
        return round(1000*(time.monotonic()-start), 3)

    def pump():
        while dialog.busy:
            check(ms() < 20000, "timeout")
            panel.root.update()
            time.sleep(.002)
        panel.root.update()

    panel.text.set(task)
    dialog = panel.preview_request()
    with patch("tkinter.filedialog.askopenfilename", return_value=str(source)):
        dialog.pick.invoke()
    pump()
    check(dialog.review and not output.exists() and dialog.save["state"] == "disabled", dialog.status["text"])
    row = {"preview_ms": ms()}
    dialog.consent.invoke()
    dialog.win.focus_force()
    panel.root.update()
    dialog.save.invoke()
    pump()
    check(dialog.title["text"] == "Copy verified" and output.is_file(), dialog.status["text"])
    row["save_ms"] = ms()
    check(source.read_bytes() == raw, "source changed")
    chart = Presentation(str(output)).slides[0].shapes[0].chart
    check(chart.chart_type == XL_CHART_TYPE.BAR_CLUSTERED and not chart.has_legend, "native chart")
    check(list(chart.series[0].values) == [13, 45, 27], "values")
    row["readback_ms"] = ms()
    dialog.close()
    subprocess.run(["/usr/bin/libreoffice", "-env:UserInstallation="+(root/"profile").as_uri(),
                    "--headless", "--convert-to", "odp", "--outdir", str(root), str(output)],
                   timeout=35, check=True)
    inspect(output.with_suffix(".odp"), False)
    row["export_ms"] = ms()
    return row


def windows_smoke():
    import tkinter as tk
    from unittest.mock import patch
    from skyfall.audit import Run
    from skyfall.config import load_config
    from skyfall.session import Session
    from skyfall.interruption import DispatchGuard
    from skyfall.panel import Panel
    with TemporaryDirectory() as folder:
        home = Path(folder)/"lab"
        home.mkdir()
        original = home/"Example.pptx"
        original.write_bytes(fixture())
        target = home/"Example-bars.pptx"
        session = Session(load_config(Path("config.yaml")), Run())
        root = tk.Tk()
        root.withdraw()
        panel = Panel(root, session)
        panel.text.set("Turn this pie chart into a bar chart and hide its legend.")
        dialog = panel.preview_request()

        def wait():
            deadline = time.monotonic()+10
            while dialog.busy:
                root.update()
                time.sleep(.004)
                check(time.monotonic() < deadline, "timeout")
            check(not dialog.win.winfo_ismapped(), "offscreen")

        with patch("tkinter.filedialog.askopenfilename", return_value=str(original)):
            dialog.pick.invoke()
            wait()
            check(dialog.review and dialog.save["state"] == "disabled", "preview")
            dialog.consent.invoke()
            dialog.cancel()
            dialog.confirm()
            check(not target.exists() and not dialog.store.pending, "cancel")
            dialog.pick.invoke()
            wait()
            dialog.consent.invoke()
            # A hidden test window cannot own foreground input. No native injection.
            with patch("skyfall.chart_dialog.input_boundary", return_value=(0, 17)), patch.object(
                    dialog.win, "wm_frame", return_value="17"), patch(
                    "skyfall.chart_dialog.DispatchGuard", side_effect=lambda _, stop: DispatchGuard(None, stop)):
                dialog.save.invoke()
                wait()
            check(dialog.title["text"] == "Copy verified" and target.exists(), dialog.status["text"])
            check(not any("Example" in str(e) for e in session.run.events), "filename leak")
            dialog.close()
        panel.close()
        session.close()
        print("Verified hidden chart dialog, cancellation, approval, new file and redaction.")


def main():
    import os
    import json
    import tkinter as tk
    from skyfall.config import load_config
    from skyfall.session import Session
    from skyfall.audit import Run
    from skyfall.panel import Panel
    check(branch().startswith("lab/"), "lab branch required")
    if os.name == "nt":
        return windows_smoke()
    task, refs = reference(Path("everyday.json").read_bytes())
    with private_x11(), TemporaryDirectory() as folder:
        root = Path(folder)
        raw = presentation()
        (root/"original.pptx").write_bytes(raw)
        subprocess.run(["/usr/bin/libreoffice", "-env:UserInstallation="+(root/"profile").as_uri(),
                        "--headless", "--convert-to", "odp", "--outdir", folder,
                        str(root/"original.pptx")], timeout=35, check=True)
        inspect(root/"original.odp", True)
        session = Session(load_config(Path("config.yaml")), Run())
        session.config["ollama"]["panel_inventory"] = False
        panel = Panel(tk.Tk(), session)
        panel.root.update()
        rows = []
        for index in range(5):
            work = root/str(index)
            work.mkdir(mode=0o700)
            rows.append(trial(panel, work, raw, task))
        panel.close()
        session.close()
        (root/"reopen").mkdir()
        subprocess.run(["/usr/bin/libreoffice", "-env:UserInstallation="+(root/"profile").as_uri(),
                        "--headless", "--convert-to", "pptx", "--outdir", str(root/"reopen"),
                        str(work/"before-bars.odp")], timeout=35, check=True)
        with ZipFile(root/"reopen"/"before-bars.pptx") as output:
            chart = ET.fromstring(output.read("ppt/charts/chart1.xml"))
            check(chart.find(".//{*}barChart/{*}barDir").get("val") == "bar"
                  and chart.find(".//{*}legend") is None, "round trip")
        print(json.dumps(dict(reference=refs, runs=rows, round_trip=True)))


if __name__ == "__main__":
    main()

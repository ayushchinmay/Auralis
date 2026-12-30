"""Fixed English requests with expected command names, independent of alias order."""
QUESTIONS = (
    ("Where is the DRC?", "Design Rules Checker"),
    ("Where is the 3D viewer?", "3D Viewer"),
    ("Where is the net inspector?", "Net Inspector"),
    ("Where is the ruler?", "Measure Tool"),
    ("Where are the footprint libraries?", "Manage Footprint Libraries"),
    ("Where is the differential pair router?", "Route Differential Pair"),
    ("Which menu lets me see all shortcuts?", "Hotkey list"),
    ("Where can I search the board?", "Search panel"),
    ("Where do I see object properties in KiCad?", "Properties panel"),
    ("Where can I change layer visibility?", "Appearance panel"),
    ("Where can I inspect nets?", "Net Inspector"),
    ("Which menu contains Design Blocks?", "Design Blocks"),
    ("Where can I view my board in 3D?", "3D Viewer"),
    ("In KiCad, where can I browse footprints?", "Footprint Library Browser"),
    ("Where can I fit the board on screen?", "Zoom to Fit"),
    ("Which menu lets me flip the board view?", "Flip Board View"),
    ("Where do I check design rules?", "Design Rules Checker"),
    ("Where can I see board statistics?", "Board statistics"),
    ("Where can I measure distances in KiCad?", "Measure Tool"),
    ("In KiCad, where do I check clearance?", "Clearance Resolution"),
    ("Where can I route a trace?", "Route Single Track"),
    ("Which menu lets me route a differential pair?", "Route Differential Pair"),
    ("Where do I change router settings?", "Interactive Router Settings"),
    ("Where’s the calculator?", "Calculator Tools"),
    ("Where can I edit DRC rules?", "DRC Rule Editor"),
    ("Where can I edit a footprint?", "Footprint Editor"),
    ("How do I locate the Zone Manager?", "Zone Manager"),
    ("Where would I find Configure Paths?", "Configure Paths"),
    ("How can I find my footprint libraries in KiCad?", "Manage Footprint Libraries"),
    ("In KiCad, where are my design block libraries?", "Manage Design Block Libraries"),
)
AMBIGUOUS = ("Where is routing?", "In KiCad, where is the footprint tool?",
             "Which menu has design rules?", "Where are the libraries in KiCad?")


def score():
    from skyfall.app_guide import location, named_location, question

    def image():
        return "pcbnew.exe"

    correct = []
    for text, expected in QUESTIONS:
        topic = question(text)
        item = named_location(text, topic, image) if topic else location(text, image)
        correct.append(bool(item and item.menu_only and item.default[1] == expected))
    return correct


if __name__ == "__main__":
    import json
    from pathlib import Path
    import subprocess
    import sys
    from tempfile import TemporaryDirectory
    from benchmarks.edge_page_lab import wheel

    for version in ("0.59.0", "0.60.0"):
        with TemporaryDirectory() as tmp:
            digest = wheel(Path(tmp), version)
            script = ("import sys,json;sys.path.insert(0,sys.argv[1]);"
                      "from benchmarks.menu_phrases import score;print(json.dumps(score()))")
            results = json.loads(subprocess.check_output([sys.executable, "-B", "-c", script, tmp]))
            print(json.dumps(dict(version=version, wheel_sha256=digest, correct=results)))

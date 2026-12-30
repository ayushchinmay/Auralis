"""Compare the same six toolbar drawing requests on prior and current packages."""
import json
from pathlib import Path
from statistics import median

from benchmarks.linux_lab import check

DOCS = Path(__file__).resolve().parents[1]/"docs"
REPORT = DOCS/"browser-marks-evidence.json"
KEYS = ("Alt+D", "Alt+Left", "Alt+Right", "Ctrl+R", "Ctrl+J", "Ctrl+H")


def windows_box(trial, index, layer):
    # This 1.12x fixture uses cropped, click-through HWNDs. Check both axes
    # against the independently measured control and tool-specific path.
    address, = trial["address"]
    menu, = trial["toolbar"]
    back, forward, reload = (points[0] for points in trial["navigation"])
    x, y = (address[:2], back, forward, reload, menu, menu)[index]
    left, top, right, bottom = layer
    check(left <= x < right and top <= y < bottom < trial["decoy"][1], "outside toolbar")
    radius = address[3]-address[1]
    expected_right = (address[2]+627, x+radius+631, x+627, x+735, x+radius+631, x+radius+627)[index]
    expected_bottom = y + radius + (148, 143, 140, 226, 143, 148)[index]
    check(abs(right-expected_right) <= 3 and abs(bottom-expected_bottom) <= 3, "wrong tool or control")


def score(data):
    output = {}
    for version in ("0.82.8", "0.82.9"):
        old = version == "0.82.8"
        build = data[version]
        sums = (DOCS/f"SHA256SUMS-{version}.txt").read_text().splitlines()
        check(build["wheel"]+f"  open_computer_use-{version}-py3-none-any.whl" in sums, "wheel mismatch")
        check([(t["app"], t["compact"]) for t in build["windows"]] ==
              [("Chrome", False), ("Edge", False), ("Chrome", True)], "browser coverage")
        check([(t["wide"], t["compact"]) for t in build["linux"]] ==
              [(False, False), (True, False), (False, True)], "layout coverage")
        output[version] = {}
        for platform in ("windows", "linux"):
            hints, references, decoys, warm = 0, 0, 0, []
            for trial in build[platform]:
                compact = trial["compact"]
                windows = platform == "windows"
                if windows:
                    check(trial["installer"]+f"  Open-Computer-Use-{version}-Windows-x64-Setup.exe" in sums,
                          "installer mismatch")
                    check(len(trial["timings"]) == 6, "timing count")
                for i, (key, row) in enumerate(zip(KEYS, trial["rows"], strict=True)):
                    if windows:
                        kind, state, queued, layers, shortcut = row
                        shown, cleared = trial["timings"][i]
                        check(len(layers) == int(state == "scheduled"), "unexpected layer count")
                        box = layers[0] if layers else None
                    else:
                        check(row[0] == key, "wrong task")
                        state, box = row[1:3]
                        if not old:
                            queued, shown, cleared = row[3:]
                    if old:
                        if state == "scheduled":
                            check(box[1] > (250 if windows else 90), "unexpected baseline target")
                            decoys += 1
                        else:
                            check(state in ("missing", "ambiguous") and box is None, "baseline state")
                        continue
                    if windows:
                        check(shortcut == key and kind == ("reference" if compact else "find"), "wrong guide")
                    if compact:
                        check(state == "preview" and box is None, "toolbar-free window got ink")
                        references += 1
                        continue
                    check(state == "scheduled" and 0 < queued <= shown and 0 < cleared < 800, "bad completion")
                    if windows:
                        windows_box(trial, i, box)
                    else:
                        wide = trial["wide"]
                        menu = [1635, 0, 1920, 186] if wide else [835, 0, 1024, 186]
                        check(box == ([0, 0, 1866 if wide else 1024, 186], [0, 0, 189, 186],
                                      [0, 0, 225, 186], [0, 0, 261, 186], menu, menu)[i], "wrong X11 target")
                    hints += 1
                    if i:
                        warm.append(shown)
            output[version][platform] = dict(hints=hints, references=references, decoys=decoys,
                                            warm_ms=round(median(warm), 3) if warm else None)
    return output


if __name__ == "__main__":
    print(json.dumps(score(json.loads(REPORT.read_bytes())), indent=2))

import json
import unittest

from benchmarks.compare_everyday import REPORT, score


class EverydayTests(unittest.TestCase):
    def test_scope_and_clocks(self):
        report = score(json.loads(REPORT.read_bytes()))
        self.assertEqual(report["same_fixture_ms"], {"game-2048": 4253.739})
        self.assertEqual(report["similar_outcome_ms"],
                         {"pages-letter": 1015.928, "html-page": 8599.419, "rename-files": 3260.281})
        self.assertEqual(len(report["substitute_ms"]), 6)
        self.assertIsNone(report["published_ms"]["rename-files"]["skydive"])
        self.assertIsNone(report["published_ms"]["html-page"]["freefall"])
        for key, value in report["warm_ms"].items():
            self.assertLess(value, report["similar_outcome_ms"][key])
            self.assertLess(report["similar_outcome_ms"][key], report["cold_read_ms"][key])

    def test_invalid_evidence(self):
        for change in (
            lambda d: d.update(wheel_sha256="0" * 64),
            lambda d: d["reference"]["rename-files"]["skydive"].__setitem__(0, True),
            lambda d: d["arrows"]["runs"].pop(),
            lambda d: d["photos"]["direct"][0].update(restored=False),
            lambda d: d["pages"][1]["probes"][0].update(vram_spill=True),
            lambda d: d["letters"][2][6].update(editable=False),
            lambda d: d["chart"].update(round_trip=False),
            lambda d: d["table"]["runs"][0].update(calc_ms=1),
            lambda d: d["appearance"].update(restored=9),
            lambda d: d["shortcut"]["runs"][2].update(replay=False),
            lambda d: d["reminder"]["runs"][7].update(restart=False),
            lambda d: d["movie"].update(frame_index=361),
        ):
            data = json.loads(REPORT.read_bytes())
            change(data)
            with self.subTest(line=change.__code__.co_firstlineno), self.assertRaises(RuntimeError):
                score(data)

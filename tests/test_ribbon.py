from threading import Event
import unittest
from unittest.mock import Mock

from skyfall.finder import WindowsFinder, locate
from skyfall.ollama import ProbeError
from skyfall.requests import plan
from skyfall.session import Session


class RibbonTests(unittest.TestCase):
    def test_explicit_location_is_not_navigation(self):
        for request in ("Where is the Copy button in the Clipboard group?",
                        "Where is the Filter button on the Data tab?",
                        "Circle the Paste button on the Home tab", "Align button in Formatting toolbar",
                        "Next button on the previous tab", "Where is Grid checkbox under View group?"):
            with self.subTest(request=request):
                self.assertEqual(plan(request, windows=True, limit=6, infer=self.fail).kind, "find")
                self.assertIsNone(plan(request, windows=False, limit=6, infer=self.fail))

    def test_matching_wire(self):
        process = Mock()
        provider = WindowsFinder(process, iter(["found button Ctrl+C", "scheduled"]).__next__)
        result = locate(provider, "Where is the Copy button in the Clipboard group?", "ring", suggest=self.fail)
        self.assertEqual(result, dict(result="scheduled", scoped=True, kind="button", shortcut="Ctrl+C"))
        self.assertEqual([c.args[0] for c in process.stdin.write.call_args_list],
                         [b"within button Q29weQ== group Q2xpcGJvYXJk\n", b"show ring\n"])

    def test_misses_never_retry_globally_or_enable_crop(self):
        for state in ("missing", "ambiguous", "stale"):
            process = Mock()
            run = Mock()
            app = Session({}, run)
            self.addCleanup(app.close)
            app.finding, app.pid, app.backend = True, 9, WindowsFinder(process, lambda: state)
            app._suggest = self.fail
            result = app.preview("Circle the Copy button in the Layout group", True)
            self.assertEqual(result, dict(result=state, scoped=True))
            self.assertIsNone(app.pending)
            self.assertIsNone(app.fallback_request)
            self.assertIsNone(app.models.thread)
            self.assertEqual(process.stdin.write.call_count, 1)
            self.assertNotIn("Layout", str(run.emit.call_args))

    def test_protected_roles_and_cancellation(self):
        process = Mock()
        backend = WindowsFinder(process, self.fail)
        for text in ("Password button in File group", "Copy button in Recent group",
                     "Clipboard button in Home group", "Align button in Clipboard toolbar",
                     "Copy button in Account tab", "Copy button in 1234 group"):
            self.assertEqual(locate(backend, text, "ring", suggest=self.fail)["result"], "missing")
        process.stdin.write.assert_not_called()
        stop = Event()
        backend.receive = lambda: stop.set() or "found button -"
        with self.assertRaisesRegex(ProbeError, "control_cancelled"):
            locate(backend, "Align button on Formatting toolbar", "ring", cancelled=stop)
        self.assertEqual(process.stdin.write.call_count, 1)

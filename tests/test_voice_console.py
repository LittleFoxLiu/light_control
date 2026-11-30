"""Console diagnostic interval reports use recognition only, without a controller."""

import unittest
from scripts.test_voice_console import IntervalReport, monitor, positive_seconds
from argparse import ArgumentTypeError


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.report = IntervalReport()
        self.report.accept({"type": "ready"})

    def test_idle_and_partial_are_not_confirmed_commands(self):
        self.assertEqual(self.report.take(), "Nothing detected.")
        self.report.accept({"type": "partial", "text": "light on"})
        self.assertIn("No confirmed command", self.report.take())
        self.report.accept({"type": "partial", "text": ""})
        self.assertEqual(self.report.take(), "Nothing detected.")

    def test_all_completed_commands_are_reported_once(self):
        for text in ("light on", "red light", "unrelated speech"):
            self.report.accept({"type": "final", "text": text})
        result = self.report.take()
        self.assertIn("Command detected: light on", result)
        self.assertIn("Command detected: red light", result)
        self.assertIn('No command detected. Heard: "unrelated speech"', result)
        self.assertEqual(self.report.take(), "Nothing detected.")

    def test_positive_finite_intervals(self):
        for value in ("0", "-1", "nan", "inf"):
            with self.assertRaises(ArgumentTypeError):
                positive_seconds(value)
        self.assertEqual(positive_seconds("1.5"), 1.5)


class MonitorTests(unittest.IsolatedAsyncioTestCase):
    async def test_periodic_output_and_cleanup(self):
        class Source:
            def __init__(self):
                self.events = [{"type": "ready"}, {"type": "final", "text": "blue light"}]
                self.closed = False
            async def start(self): pass
            def read(self): return self.events.pop(0) if self.events else None
            def alive(self): return True
            async def close(self): self.closed = True
        source, lines = Source(), []
        await monitor(.01, .06, source_factory=lambda: source, emit=lines.append)
        self.assertIn("Command detected: blue light", lines[0])
        self.assertTrue(any("Nothing detected." in line for line in lines[1:]))
        self.assertTrue(source.closed)

    async def test_microphone_error_releases_source(self):
        class Source:
            closed = False
            async def start(self): pass
            def read(self): return {"type": "error", "error": "No microphone"}
            async def close(self): self.closed = True
        source = Source()
        with self.assertRaisesRegex(RuntimeError, "No microphone"):
            await monitor(source_factory=lambda: source)
        self.assertTrue(source.closed)

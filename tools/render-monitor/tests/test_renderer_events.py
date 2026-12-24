"""The renderer's event code against EVENTS.md and the collector's reader."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

TOOL = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOL))
from report import valid_event  # noqa: E402

SOURCE = TOOL.parent.parent / "Blackhole/Sources/Render/Support/RenderEvents.swift"


@unittest.skipUnless(shutil.which("swiftc") and SOURCE.exists(), "needs swiftc and the renderer's source")
class RendererEvents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.program = os.path.join(cls.folder.name, "events")
        main = os.path.join(cls.folder.name, "main.swift")
        shutil.copy(TOOL / "tests/renderer_events.swift", main)
        subprocess.run(["swiftc", "-swift-version", "5", "-o", cls.program, str(SOURCE), main], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def start(self, mode, fd=None):
        env = {k: v for k, v in os.environ.items() if k != "BH_RENDER_EVENT_FD"}
        if fd is not None:
            env["BH_RENDER_EVENT_FD"] = str(fd)
        return subprocess.Popen([self.program, mode], env=env, pass_fds=[] if fd is None else [fd],
                                stdout=subprocess.PIPE, text=True)

    def events(self, mode):
        reader, writer = os.pipe()
        process = self.start(mode, writer)
        os.close(writer)
        with open(reader, "rb") as pipe:
            lines = pipe.read().splitlines(keepends=True)
        self.assertEqual(process.wait(10), 0)
        process.stdout.close()
        return lines, [json.loads(line) for line in lines]

    def test_two_batches(self):
        lines, events = self.events("batches")
        self.assertTrue(all(valid_event(event) for event in events))
        self.assertLessEqual(max(map(len, lines)), 512)
        self.assertEqual([event["sequence"] for event in events], list(range(1, len(events) + 1)))
        done = [event for event in events if event["event"] == "frame.completed"]
        self.assertEqual([(e["frame"], e["file"], e["frames"]["done"]) for e in done],
                         [(24 + i, f"f0{24 + i}.png", i + 1) for i in range(4)])
        ends = [event for event in events if event["event"] == "batch.completed"]
        self.assertEqual([set(event["phaseMs"]) for event in ends],
                         [{"trace", "compose"}, {"trace", "refine", "compose"}])
        for event in ends:
            self.assertGreater(event["phaseMs"]["trace"], 0)
            self.assertLessEqual(sum(event["phaseMs"].values()), event["elapsedMs"])
        retry, = [event for event in events if event["event"] == "gpu.retry"]
        self.assertEqual((retry["phase"], retry["attempt"], retry["retries"]), ("trace", 1, 1))
        self.assertLessEqual(len(retry["message"].encode()), 160)

    def test_conditions_are_short_decimals(self):
        lines, events = self.events("batches")
        self.assertEqual(events[0]["values"], {"spin": 0.9, "solarMasses": 40000000000, "look": "cinema-film", "cameraUsed": True})
        self.assertIn(b'"spin":0.9,', lines[0].replace(b"}", b","))

    def test_progress_is_limited_but_keeps_both_ends(self):
        _, events = self.events("batches")
        for first in (24, 26):
            trace = [event for event in events if event["event"] == "batch.progress"
                     and event["phase"] == "trace" and event["batch"]["first"] == first]
            counts = [event["done"] for event in trace]
            self.assertEqual((counts[0], counts[-1]), (0, 40_000))
            self.assertEqual(counts, sorted(set(counts)))
            for a, b in zip(trace, trace[1:-1]):
                self.assertGreaterEqual(b["timeMs"] - a["timeMs"], 240)

    def test_without_a_monitor(self):
        with open(os.path.join(self.folder.name, "other"), "w+b") as other:
            for fd in (None, other.fileno()):
                self.assertEqual(self.start("batches", fd).communicate(timeout=10)[0], "no events\n")
            self.assertEqual(os.path.getsize(other.name), 0)

    def test_a_reader_that_stops_or_leaves(self):
        for leaves in (False, True):
            reader, writer = os.pipe()
            process = self.start("flood", writer)
            os.close(writer)
            if leaves:
                os.close(reader)
            started = time.monotonic()
            self.assertEqual(process.communicate(timeout=20)[0], "rendered\n")
            self.assertEqual(process.returncode, 0)
            self.assertLess(time.monotonic() - started, 10)
            if not leaves:
                os.close(reader)


if __name__ == "__main__":
    unittest.main()

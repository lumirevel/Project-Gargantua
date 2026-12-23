import unittest

from report import EventReader, LineReader, Run


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.run = Run({"id": "test", "name": "test", "kind": "mock", "cwd": "/tmp", "command": ["mock"],
                        "startedAt": "2026-01-01T00:00:00.000+00:00", "artifacts": ["/tmp/out.png"]})

    def test_tty_updates_ignore_prior_until_real_progress(self):
        reader = LineReader(self.run, "stderr")
        reader.feed(b"\r\x1b[2K[eta] swift   0.0% 00.0s<12.0s (12.0s)\r")
        self.assertIsNone(self.run.state["progress"])
        reader.feed(b"\x1b[2K[eta] trace  25.0% 02.4s<")
        reader.feed(b"01:10 (01:12) [trace 1/4]\r")
        progress = self.run.state["progress"]
        self.assertEqual((progress["phase"], progress["percent"], progress["etaSeconds"]), ("trace", 25, 70))
        reader.feed(b"[eta-phase] group=trace done 4/4 (tiles) elapsed=02.4s\r\n")
        self.assertIsNone(self.run.state["progress"])

    def test_stage_transition_and_raw_counts(self):
        self.run.line("stdout", "== Build ==")
        self.run.line("stdout", "  status           skipped (--no-build)")
        self.run.line("stdout", "== Stage 1/1 - Swift ==")
        self.run.line("stderr", "ETA_PROGRESS 40 800 swift_trace task=trace tile=2/8")
        self.assertEqual(self.run.state["stages"][1]["status"], "skipped")
        self.assertEqual(self.run.state["progress"]["percent"], 25)
        self.assertIsNone(self.run.state["progress"]["etaSeconds"])
        self.run.line("stdout", "== Stage 2/2 - Python ==")
        self.assertIsNone(self.run.state["progress"])
        self.run.line("stderr", "ETA_PROGRESS 3 5 python_compose task=compose")
        self.assertEqual(self.run.state["progress"]["percent"], 60)

    def test_stage_percentages_follow_local_tiles_not_cumulative_work(self):
        self.run.line("stdout", "== Stage 1/1 - Swift ==")
        self.run.line("stderr", "ETA_PROGRESS 0 100 swift_trace task=trace tile=0/4")
        self.run.line("stderr", "ETA_PROGRESS 40 100 swift_trace task=trace tile=4/4")
        self.run.line("stderr", "ETA_PROGRESS 45 100 gpu_prepass task=cloud_hist_full_frame")
        self.assertIsNone(self.run.state["progress"])
        self.run.line("stderr", "ETA_PROGRESS 70 100 gpu_compose task=compose_gpu_tile tile=1/3")
        phases = self.run.state["stages"][-1]["phases"]
        self.assertEqual([row["group"] for row in phases], ["trace", "light", "compose"])
        self.assertEqual(phases[0]["progress"]["percent"], 100)
        self.assertEqual(phases[0]["progress"]["firstPercent"], 0)
        self.assertNotIn("progress", phases[1])
        self.assertAlmostEqual(phases[2]["progress"]["percent"], 100 / 3)
        self.assertAlmostEqual(phases[2]["progress"]["firstPercent"], 100 / 3)
        self.run.finish(3, self.run.state["artifacts"], None)
        self.assertEqual([row["status"] for row in phases], ["completed", "completed", "failed"])

    def test_chunked_utf8_and_bounded_lines(self):
        reader = LineReader(self.run, "stdout")
        token = "완료".encode()
        reader.feed(token[:2])
        reader.feed(token[2:] + b"\n" + b"x" * 5000)
        reader.feed(b"\ngoodbye", final=True)
        logs = self.run.logs
        self.assertEqual(logs[0]["text"], "완료")
        self.assertTrue(logs[1]["text"].endswith("[truncated]"))
        self.assertEqual(logs[2]["text"], "goodbye")

    def test_events_count_gaps_and_skip_broken_lines(self):
        reader = EventReader(self.run)
        reader.feed(b'{"event":"render.progress","sequence":4}\nnot json\n[1]\n{"event":"render.pro')
        reader.feed(b'gress","sequence":7}\n')
        self.assertEqual(self.run.state["events"], {
            "received": 2, "missing": 2, "last": {"event": "render.progress", "sequence": 7}})

import json
import os
import plistlib
import subprocess
import unittest
from unittest import mock

from gpu import COMMAND, GpuMeter, parse
from report import EventReader, LineReader, Run, progress_curve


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
        self.assertNotIn("progress", phases[1])
        self.assertAlmostEqual(phases[2]["progress"]["percent"], 100 / 3)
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

    def feed(self, reader, *events):
        for event in events:
            reader.feed(json.dumps({"v": 1, "timeMs": 0, "frames": {"first": 8, "done": 0, "total": 12}, **event},
                                   ).encode() + b"\n")

    def test_events_build_the_render_state(self):
        reader = EventReader(self.run)
        batch = {"first": 8, "last": 19}
        self.feed(reader, {"event": "batch.started", "sequence": 1, "batch": batch},
                  {"event": "batch.progress", "sequence": 2, "batch": batch, "phase": "trace", "done": 3, "total": 300},
                  {"event": "gpu.retry", "sequence": 3, "phase": "trace", "attempt": 0, "retries": 1, "message": "lost"})
        render = self.run.state["render"]
        self.assertEqual((render["batch"], render["phase"]), (batch, {"name": "trace", "done": 3, "total": 300}))
        self.feed(reader, {"event": "batch.completed", "sequence": 6, "batch": batch, "elapsedMs": 655100,
                           "phaseMs": {"trace": 549800}, "frames": {"first": 8, "done": 12, "total": 12}})
        render = self.run.state["render"]
        self.assertEqual((render["batch"], render["phase"], render["retries"]), (None, None, 1))
        self.assertEqual(render["frames"]["done"], 12)
        self.assertEqual(render["batches"][0]["elapsedMs"], 655100)
        self.assertEqual(self.run.state["events"], {"received": 4, "missing": 2, "sequence": 6})

    def test_conditions_add_up(self):
        reader = EventReader(self.run)
        self.feed(reader, {"event": "run.conditions", "sequence": 1, "values": {"look": "cinema-film", "cameraUsed": True}},
                  {"event": "run.conditions", "sequence": 2, "values": {"ndStops": 26.5}},
                  {"event": "run.conditions", "sequence": 3, "values": {"look": ["no"]}},
                  {"event": "run.conditions", "sequence": 4, "values": {"ndStops": 26.96}})
        self.assertEqual(self.run.state["reported"], {"look": "cinema-film", "cameraUsed": True, "ndStops": 26.96})

    def test_a_batch_keeps_when_each_share_of_a_phase_was_done(self):
        reader = EventReader(self.run)
        batch = {"first": 8, "last": 19}
        progress = {"event": "batch.progress", "batch": batch, "phase": "trace", "total": 100}
        # Half of the rays take a fifth of the time; the last 10 % pass after the count is full.
        self.feed(reader, {"event": "batch.started", "sequence": 1, "batch": batch},
                  {**progress, "sequence": 2, "done": 0, "timeMs": 5000},
                  {**progress, "sequence": 3, "done": 50, "timeMs": 7000},
                  {**progress, "sequence": 9, "done": 100, "timeMs": 14000},
                  {"event": "batch.completed", "sequence": 10, "batch": batch, "elapsedMs": 11000,
                   "phaseMs": {"trace": 10000, "compose": 500}})
        curves = self.run.state["render"]["batches"][0]["curves"]
        self.assertEqual(list(curves), ["trace"])
        self.assertEqual([curves["trace"][i] for i in (0, 9, 14, 19)], [20, 200, 550, 900])
        # Clock steps and lost events still give a rising curve within the phase.
        odd = progress_curve([(0, 100), (0.4, 50), (0.4, 5000), (1, 900)], 1000)
        self.assertTrue(len(odd) == 20 and odd == sorted(odd) and 0 <= odd[0] and odd[-1] <= 1000)
        self.assertIsNone(progress_curve([(0, 100)], 1000))

    def test_gpu_load_is_smoothed(self):
        def client(pid, *times):
            return {"IOUserClientCreator": f"pid {pid}, Blackhole", "AppUsage": [{"accumulatedGPUTime": time} for time in times]}

        load = {"In use system memory (driver)": 0, "Device Utilization %": 31, "In use system memory": 571326464}
        data = plistlib.dumps([{"PerformanceStatistics": load, "IORegistryEntryChildren": [
            client(7, 5, 6), client(8), client(7, 1), {"AppUsage": []}]}])
        self.assertEqual(parse(data), (31, 571326464, {7: 12, 8: 0}))
        for broken in (b"", b"no accelerator", b"<?xml version='1.0'?><plist><array>", plistlib.dumps([{}])):
            self.assertIsNone(parse(broken))
        meter = GpuMeter(self.run, lambda: None)
        for at, value in enumerate((0, 100, 100, 100, 100, 100)):
            meter.add(value, 7, {}, at)
        self.assertEqual(self.run.state["gpu"], {"utilization": 100, "average": 83, "memoryBytes": 7, "ownUtilization": None})

    def test_gpu_time_is_read_from_this_mac(self):
        sample = parse(subprocess.run(COMMAND, capture_output=True, timeout=5).stdout)
        self.assertIsNotNone(sample)
        # Whatever draws the screen has used the GPU.
        self.assertGreater(max(sample[2].values(), default=0), 0)

    def test_gpu_share_counts_only_the_run_s_processes(self):
        own, other = os.getpid(), os.getppid()
        meter = GpuMeter(self.run, lambda: os.getpgid(0))
        second = 1_000_000_000
        with mock.patch("gpu.in_group", lambda pid, group: pid != other):
            shares = [meter.add_own(used, now) for now, used in [
                (0, {own: 90 * second, other: 0}),  # a restarted collector must not count the past
                (2, {own: 91 * second, other: 2 * second}),
                (4, {own: 91 * second, 1: second}),  # one more process of the run
                (6, {}),  # both ended
                (8, {own: 200 * second}),  # never above 100
            ]]
        self.assertEqual(shares, [None, 50, 50, 33, 100])

    def test_broken_and_unknown_events_are_ignored(self):
        reader = EventReader(self.run)
        good = {"event": "frame.completed", "sequence": 1, "frame": 8, "file": "f008.png"}
        reader.feed(b"not json\n[1]\nnull\n")
        self.feed(reader, {**good, "v": 2}, {**good, "sequence": True}, {**good, "event": "frame.exploded"},
                  {**good, "frames": {"first": 0, "done": 3, "total": 2}}, {**good, "frame": -1},
                  {"event": "batch.progress", "sequence": 1, "batch": {"first": 0, "last": 0},
                   "phase": "trace", "done": 2, "total": 1})
        self.assertIsNone(self.run.state["events"])
        text = json.dumps({"v": 1, "frames": {"first": 8, "done": 1, "total": 12}, "extra": 1, **good}).encode()
        reader.feed(text[:20])
        reader.feed(text[20:] + b"\n")
        self.feed(reader, good)  # the same event again
        self.assertEqual(self.run.state["events"]["received"], 1)

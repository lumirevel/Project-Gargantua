"""An attached render must behave as if the monitor were not there, and show up in it."""

import json
import os
from pathlib import Path
import pty
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest

TOOL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOL))

from outputs import outputs, title
from test_isolation import Api, wait_until

# Stands in for run_pipeline.sh: attaches itself, then runs the given Python code.
SCRIPT = f"""#!/bin/bash
set -euo pipefail
source "{TOOL}/attach.sh"
render_monitor_attach "${{BASH_SOURCE[0]}}" "$@"
python3 -u -c "$CODE"
"""
TALK = """
import os, sys
for i in range(3000):
    os.write(1, f"out {i}\\n".encode())
    os.write(2, f"err {i} \\u2026 x\\ry\\n".encode())
print(os.isatty(1), os.isatty(2))
open("a b.png", "wb").write(b"image")
sys.exit(7)
"""


class AttachTest(unittest.TestCase):
    def setUp(self):
        self.api = Api()
        self.addCleanup(self.api.close)
        scratch = tempfile.TemporaryDirectory(prefix="render-monitor-")
        self.addCleanup(scratch.cleanup)
        self.cwd = Path(scratch.name).resolve()
        (self.cwd / "run_pipeline.sh").write_text(SCRIPT)
        self.state = self.cwd / "state"

    def environment(self, code=TALK, **extra):
        clean = {key: value for key, value in os.environ.items() if not key.startswith("BH_")}
        return {**clean, "CODE": code, "RENDER_MONITOR_STATE_DIR": str(self.state),
                "BH_RENDER_MONITOR_PORT": str(self.api.port), **extra}

    def run_script(self, *arguments, merged=False, **extra):
        return subprocess.run(
            ["/bin/bash", "run_pipeline.sh", *arguments], cwd=self.cwd, env=self.environment(**extra),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT if merged else subprocess.PIPE, timeout=30)

    def final(self):
        """The state of the only run after its end."""
        self.assertTrue(wait_until(lambda: any(states[-1]["status"] != "running" for states in self.api.states.values())))
        self.assertEqual(len(self.api.states), 1)
        return next(iter(self.api.states.values()))[-1]

    def test_same_output_and_exit_status(self):
        alone = self.run_script("--output", "a b.png", BH_RENDER_MONITOR="0")
        self.assertFalse(self.state.exists())
        shown = self.run_script("--output", "a b.png")
        self.assertEqual((shown.returncode, shown.stdout), (alone.returncode, alone.stdout))
        self.assertEqual(alone.returncode, 7)
        notice, _, stderr = shown.stderr.partition(b"\n")
        self.assertIn(b"render monitor", notice)
        self.assertEqual(stderr, alone.stderr)
        run = self.final()
        self.assertEqual((run["name"], run["kind"], run["status"], run["exitCode"]), ("a b.png", "render", "failed", 7))
        self.assertEqual(run["artifacts"], [{"path": str(self.cwd / "a b.png"), "status": "verified", "bytes": 5}])
        self.assertEqual(run["command"], ["/bin/bash", "run_pipeline.sh", "--output", "a b.png"])

    def test_one_output_for_both_keeps_the_order(self):
        alone = self.run_script(merged=True, BH_RENDER_MONITOR="0")
        shown = self.run_script(merged=True)
        self.assertEqual(shown.stdout.partition(b"\n")[2], alone.stdout)

    def test_a_terminal_stays_a_terminal(self):
        def in_terminal(**extra):
            master, slave = pty.openpty()
            process = subprocess.Popen(["/bin/bash", "run_pipeline.sh"], cwd=self.cwd, stdout=slave, stderr=slave,
                                       env=self.environment(**extra), start_new_session=True)
            os.close(slave)
            text = b""
            try:
                while data := os.read(master, 65536):
                    text += data
            except OSError:
                pass
            os.close(master)
            return process.wait(timeout=10), text

        alone = in_terminal(BH_RENDER_MONITOR="0")
        shown = in_terminal()
        self.assertIn(b"True True", alone[1])
        # A full terminal queue can repeat a \r, with or without the monitor.
        plain = [re.sub(rb"\r+\n", b"\n", text) for text in (alone[1], shown[1].partition(b"\n")[2])]
        self.assertEqual((shown[0], plain[1]), (alone[0], plain[0]))

    def test_stopping_it_stops_the_render(self):
        code = "import os, time; open('pid', 'w').write(str(os.getpid())); time.sleep(60)"
        process = subprocess.Popen(["/bin/bash", "run_pipeline.sh"], cwd=self.cwd, env=self.environment(code),
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        pid = self.cwd / "pid"
        self.assertTrue(wait_until(lambda: pid.exists() and pid.read_text()))
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.wait(timeout=5), 143)
        with self.assertRaises(ProcessLookupError):
            os.kill(int(pid.read_text()), 0)
        self.assertEqual(self.final()["status"], "failed")

    def test_no_monitor_runs_it_directly(self):
        self.api.close()
        result = self.run_script()
        self.assertEqual(result.returncode, 7)
        self.assertNotIn(b"monitor", result.stderr)
        self.assertFalse(self.state.exists())

    def test_broken_monitor_runs_it_anyway(self):
        self.state.write_text("not a directory")
        result = self.run_script()
        self.assertEqual(result.returncode, 7)
        self.assertIn(b"rendering without it", result.stderr.partition(b"\n")[0])
        self.assertIn(b"out 2999\n", result.stdout)

    def test_a_silent_monitor_does_not_delay_it(self):
        with socket.create_server(("127.0.0.1", 0)) as silent:
            start = time.monotonic()
            result = self.run_script(code="print('done')", BH_RENDER_MONITOR_PORT=str(silent.getsockname()[1]))
            self.assertLess(time.monotonic() - start, 2)
        self.assertEqual((result.returncode, result.stdout), (0, b"done\n"))

    def test_only_renders_are_shown(self):
        for arguments, extra in ((["--help"], {}), (["--accretion", "classify"], {}), ([], {"BH_PRINT_CMD": "x"}),
                                 ([], {"BH_RENDER_EVENT_FD": "9"})):
            self.run_script(*arguments, code="", **extra)
        self.assertFalse(self.state.exists())

    def test_a_timed_render_only_says_that_it_runs(self):
        code = """
import os, sys, time
print("== Stage 1/1 - Swift ==")
print("ETA_PROGRESS 14 80 swift_trace task=trace tile=2/8", file=sys.stderr)
print(os.environ.get("BH_RENDER_EVENT_FD"), os.environ.get("BH_RENDER_MONITOR"), flush=True)
time.sleep(2.5)
open("timed.png", "wb").write(b"image")
"""
        alone = self.run_script("--output", "timed.png", code=code, BH_RENDER_MONITOR="0")
        shown = self.run_script("--output", "timed.png", code=code, BH_RENDER_MONITOR="timing")
        self.assertEqual((shown.returncode, shown.stdout), (0, alone.stdout))
        self.assertIn(b"None 0", shown.stdout)
        final = self.final()
        live = [state for state in next(iter(self.api.states.values())) if state["status"] == "running"]
        self.assertGreaterEqual(len(live), 2)
        for state in live:
            self.assertTrue(state["timing"])
            self.assertEqual((state["logs"], state["progress"], state["render"], state["gpu"]), ([], None, None, None))
        self.assertEqual((final["status"], final["timing"]), ("completed", True))
        self.assertEqual(final["stages"][-1]["phases"][0]["progress"]["percent"], 25)
        self.assertTrue(final["logs"])

    def test_events_give_the_progress_a_quiet_log_lacks(self):
        code = """
import json, os, time
steps = [("trace", 0), ("trace", 5), ("trace", 10), ("compose", 5)]
for sequence, (phase, done) in enumerate(steps, 1):
    os.write(int(os.environ["BH_RENDER_EVENT_FD"]), (json.dumps({"v": 1, "event": "batch.progress", "sequence": sequence,
        "timeMs": 0, "frames": {"first": 0, "done": 0, "total": 1}, "batch": {"first": 0, "last": 0},
        "phase": phase, "done": done, "total": 10}) + "\\n").encode())
    time.sleep(0.2)
print("[eta-phase] group=trace done 1/1 (tiles) elapsed=04.0s task=trace tile=1/1")
print("[eta-phase] group=compose done 10/10 (ops) elapsed=00.1s task=compose full frame")
"""
        self.assertEqual(self.run_script(code=code).returncode, 0)
        phases = self.final()["stages"][-1]["phases"]
        self.assertEqual([(phase["group"], phase["progress"]["percent"]) for phase in phases],
                         [("trace", 100), ("compose", 50)])


class OutputsTest(unittest.TestCase):
    def check(self, command, *expected):
        self.assertEqual(outputs(["/bin/bash", *command], Path("/work")), [Path(path) for path in expected])

    def test_pipeline_image(self):
        script = "/repo/Blackhole/run_pipeline.sh"
        self.check([script, "--output", "a.png", "--image-out", "b.png", "--output", "rays.bin"], "/work/b.png")
        self.check([script, "--spin", "0.9"], "/repo/blackhole_gpu.png")

    def test_title(self):
        self.assertEqual(title(["run_scene.sh", "--disk-time-sweep-dir", "/x/film"], []), "film")
        self.assertEqual(title(["run_scene.sh", "--disk-time-sweep-dir", "/x/film"], [Path("/x/film.mov")]), "film.mov")
        self.assertEqual(title(["run_scene.sh"], []), "렌더")

    def test_scene_outputs(self):
        script = "/repo/tools/GargantuaLauncher/run_scene.sh"
        self.check([script, "--build", "--", "--output", "x.bin", "--image-out", "a.png", "--image-out", "b.png"], "/repo/a.png")
        self.check([script, "--", "--disk-time-sweep-seconds", "1", "--video-out", "/v/a.mp4", "--image-out", "/v/a.png"], "/v/a.mp4")
        self.check([script, "--", "--disk-time-sweep", "0:5:1", "--image-out", "/v/a.png"])

    def test_other_commands(self):
        self.check(["other.sh", "--output", "a.png"])


if __name__ == "__main__":
    unittest.main()

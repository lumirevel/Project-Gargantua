"""The render must run to its end whatever happens to the monitor."""

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest


TOOL = Path(__file__).resolve().parent.parent
# Prints far more than a pipe holds (64 KiB) and floods the event pipe, like a
# renderer that knows nothing about the monitor: SIGPIPE keeps its default.
RENDER = """
import json, os, signal, sys, time
from pathlib import Path
signal.signal(signal.SIGPIPE, signal.SIG_DFL)
seconds = float(sys.argv[1])
events = int(os.environ["BH_RENDER_EVENT_FD"])
start = time.monotonic()
dropped = step = 0
slowest = 0.0
while time.monotonic() - start < seconds:
    before = time.monotonic()
    for _ in range(20):
        step += 1
        print(f"ETA_PROGRESS {step % 100} 100 swift_trace task=trace tile={step % 100}/100", file=sys.stderr)
        try:
            os.write(events, (json.dumps({
                "v": 1, "event": "batch.progress", "sequence": step, "timeMs": 0,
                "frames": {"first": 0, "done": 0, "total": 4}, "batch": {"first": 0, "last": 3},
                "phase": "trace", "done": step % 100, "total": 100}) + "\\n").encode())
        except (BlockingIOError, BrokenPipeError):
            dropped += 1
    slowest = max(slowest, time.monotonic() - before)
    time.sleep(0.005)
print("last line")
Path("result.part").write_text(json.dumps({"steps": step, "dropped": dropped, "slowest": slowest}))
Path("result.part").replace("result.json")  # never seen half written
"""


class Api:
    """Stands in for the Nest server; keeps the last state of each run."""

    def __init__(self, port=0):
        states = self.states = {}

        class Handler(BaseHTTPRequestHandler):
            def do_PUT(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                states.setdefault(self.path.rsplit("/", 1)[1], []).append(body)
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Launch:
    def __init__(self, port, seconds=2.0):
        self.scratch = tempfile.TemporaryDirectory(prefix="render-monitor-")
        self.cwd = Path(self.scratch.name)
        self.process = subprocess.Popen(
            [sys.executable, str(TOOL / "launch.py"), "--name", "mock", "--kind", "mock", "--port", str(port),
             "--cwd", str(self.cwd), "--artifact", "result.json", "--",
             sys.executable, "-c", RENDER, str(seconds)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            env={**os.environ, "RENDER_MONITOR_STATE_DIR": str(self.cwd / "state")})
        self.directory = None

    def pid(self, name):
        """Wait for a process of this run to start."""
        for _ in range(200):
            found = list((self.cwd / "state/runs").glob(f"*/{name}"))
            if found:
                self.directory = found[0].parent
                text = found[0].read_text()
                if text:
                    return json.loads(text)["pid"] if name.endswith(".json") else int(text)
            time.sleep(0.02)
        raise AssertionError(f"{name} never appeared")

    def finish(self):
        output = self.process.communicate(timeout=40)[0]
        return self.process.returncode, output

    def result(self):
        return json.loads((self.cwd / "result.json").read_text())


def wait_until(check, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.05)
    return False


class IsolationTest(unittest.TestCase):
    def setUp(self):
        self.api = Api()
        self.addCleanup(self.api.close)

    def start(self, port=None, seconds=2.0):
        launch = Launch(port or self.api.port, seconds)
        self.addCleanup(launch.scratch.cleanup)
        return launch

    def last(self, launch):
        return self.api.states[launch.directory.name][-1]

    def assert_render_unharmed(self, launch):
        result = launch.result()
        self.assertGreater(result["steps"], 2000)  # over 128 KiB of log
        self.assertLess(result["slowest"], 0.5)
        return result

    def test_collector_killed(self):
        launch = self.start()
        launch.pid("started.json")
        first = launch.pid("collector.pid")
        time.sleep(0.6)
        os.kill(first, signal.SIGKILL)
        code, output = launch.finish()
        self.assertEqual(code, 0, output)
        self.assertIn("starting it again", output)
        self.assertNotEqual(launch.pid("collector.pid"), first)
        self.assert_render_unharmed(launch)
        final = self.last(launch)
        self.assertEqual(final["status"], "completed")
        self.assertEqual(final["logs"][-1]["text"], "last line")
        # The new collector knows the events that only the first one read from the pipe.
        kept = (launch.directory / "events.jsonl").read_text().splitlines()
        self.assertEqual(json.loads(kept[0])["sequence"], 1)
        self.assertLess(final["events"]["missing"], final["events"]["received"])
        revisions = [state["revision"] for state in self.api.states[launch.directory.name]]
        self.assertEqual(revisions, sorted(set(revisions)))

    def test_collector_frozen(self):
        launch = self.start()
        launch.pid("started.json")
        collector = launch.pid("collector.pid")
        time.sleep(0.6)
        os.kill(collector, signal.SIGSTOP)
        code, output = launch.finish()
        self.assertEqual(code, 0, output)
        result = self.assert_render_unharmed(launch)
        self.assertGreater(result["dropped"], 0)
        self.assertEqual(self.last(launch)["status"], "completed")
        self.assertRaises(ProcessLookupError, os.kill, collector, 0)

    def test_api_down_then_sent_again(self):
        port = self.api.port
        self.api.close()
        launch = self.start(port, seconds=1.0)
        launch.pid("started.json")
        code, output = launch.finish()
        self.assertEqual(code, 0, output)
        self.assertIn("To send it again", output)
        self.assert_render_unharmed(launch)
        self.api = Api(port)
        self.addCleanup(self.api.close)
        subprocess.run([sys.executable, str(TOOL / "collector.py"), str(launch.directory)], check=True)
        self.assertEqual(self.last(launch)["status"], "completed")

    def test_launcher_killed(self):
        launch = self.start()
        launch.pid("started.json")
        launch.pid("collector.pid")
        time.sleep(0.4)
        launch.process.kill()
        launch.finish()
        self.assertTrue(wait_until((launch.cwd / "result.json").exists))
        self.assert_render_unharmed(launch)
        self.assertTrue(wait_until(lambda: self.last(launch)["status"] != "running"))
        final = self.last(launch)
        self.assertEqual(final["status"], "failed")
        self.assertIn("exit status is unknown", final["error"])
        self.assertEqual(final["artifacts"][0]["status"], "verified")

    def test_launcher_and_collector_killed(self):
        launch = self.start()
        launch.pid("started.json")
        collector = launch.pid("collector.pid")
        time.sleep(0.4)
        launch.process.kill()
        os.kill(collector, signal.SIGKILL)
        launch.finish()
        self.assertTrue(wait_until((launch.cwd / "result.json").exists))
        self.assertGreater(self.assert_render_unharmed(launch)["dropped"], 0)

    def test_events_arrive_while_the_collector_reads(self):
        launch = self.start(seconds=1.0)
        launch.pid("started.json")
        code, output = launch.finish()
        self.assertEqual(code, 0, output)
        events = self.last(launch)["events"]
        self.assertGreater(events["received"], 0)
        self.assertEqual(events["received"] + events["missing"], events["sequence"])


if __name__ == "__main__":
    # Each test mostly waits on its own processes, so run them side by side.
    cases = list(unittest.defaultTestLoader.loadTestsFromTestCase(IsolationTest))
    with ThreadPoolExecutor(len(cases)) as pool:
        outcomes = list(pool.map(lambda case: case.run(), cases))
    for case, outcome in zip(cases, outcomes):
        problems = outcome.errors + outcome.failures
        print("FAIL" if problems else "ok", case.id().rsplit(".", 1)[1])
        for _, trace in problems:
            print(trace)
    sys.exit(any(not outcome.wasSuccessful() for outcome in outcomes))

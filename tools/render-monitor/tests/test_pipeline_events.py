"""The event pipe must reach the renderer through the pipeline's ETA wrapper."""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ETA = pathlib.Path(__file__).resolve().parents[3] / "Blackhole/scripts/pipeline_eta.py"
CHILD = "import os; fd = os.environ.get('BH_RENDER_EVENT_FD'); fd and os.write(int(fd), b'event\\n')"


class PipelineEvents(unittest.TestCase):
    def wrap(self, **options):
        with tempfile.TemporaryDirectory() as folder:
            return subprocess.run(
                [sys.executable, str(ETA), "--history", f"{folder}/h.json", "--stage", "swift", "--width", "1",
                 "--height", "1", "--cmd", sys.executable, "-c", CHILD], capture_output=True, timeout=20, **options)

    def test_pipe_reaches_the_wrapped_command_and_ends_with_it(self):
        reader, writer = os.pipe()
        try:
            done = self.wrap(env={**os.environ, "BH_RENDER_EVENT_FD": str(writer)}, pass_fds=[writer])
        finally:
            os.close(writer)
        with open(reader, "rb") as pipe:
            self.assertEqual(pipe.read(), b"event\n")
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_without_a_monitor_or_with_a_stale_number(self):
        plain = {key: value for key, value in os.environ.items() if key != "BH_RENDER_EVENT_FD"}
        self.assertEqual(self.wrap(env=plain).returncode, 0)
        stale = self.wrap(env={**plain, "BH_RENDER_EVENT_FD": "200"})
        self.assertIn(b"Bad file descriptor", stale.stderr)  # the test's child writes blindly; the wrapper still ran it


if __name__ == "__main__":
    unittest.main()

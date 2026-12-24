"""The pictures and the video made for the dashboard, with the real ffmpeg."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

TOOL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOL))
import media  # noqa: E402

RUN = "11111111-1111-4111-8111-111111111111"


class Sink(HTTPServer):
    def __init__(self):
        self.got = []

        class Handler(BaseHTTPRequestHandler):
            def do_PUT(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                self.server.got.append((self.path.rsplit("/", 1)[1], body))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *_):
                pass

        super().__init__(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.serve_forever, daemon=True).start()


def probe(path, entries):
    found = subprocess.run([media.tool("ffprobe"), "-v", "error", "-count_frames", "-show_entries", f"stream={entries}",
                            "-of", "json", str(path)], capture_output=True, text=True, check=True)
    return json.loads(found.stdout)["streams"][0]


@unittest.skipUnless(media.tool("ffmpeg") and media.tool("ffprobe"), "needs ffmpeg")
class MediaTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.film = self.root / "50% film"
        self.film.mkdir()
        self.run = self.root / "run"
        self.run.mkdir()
        self.sink = Sink()
        self.addCleanup(self.sink.server_close)
        self.addCleanup(self.sink.shutdown)

    def frames(self, count, size="322x181"):
        subprocess.run([media.tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=10",
                        "-frames:v", str(count), "-start_number", "0", str(self.film).replace("%", "%%") + "/f%03d.png"], check=True)

    def record(self, command, first=0, done=0, total=0, file="", job=RUN, artifacts=()):
        (self.run / "run.json").write_text(json.dumps({
            "id": RUN, "name": "x", "kind": "render", "cwd": str(self.root), "command": command,
            "startedAt": "2026-12-25T00:00:00+00:00", "artifacts": [], "before": [],
            "job": {"id": job, "name": "x", "frames": None}}))
        (self.run / "exit.json").write_text(json.dumps({"code": 0, "error": None, "artifacts": [
            {"path": str(path), "status": "verified", "bytes": path.stat().st_size} for path in artifacts]}))
        if done:
            (self.run / "events.jsonl").write_text(json.dumps({
                "v": 1, "event": "frame.completed", "sequence": 1, "timeMs": 1, "frame": first + done - 1, "file": file,
                "frames": {"first": first, "done": done, "total": total}}) + "\n")

    def make(self):
        subprocess.run([sys.executable, str(TOOL / "media.py"), str(self.run), str(self.sink.server_port)], check=True)
        kinds = [kind for kind, _ in self.sink.got]
        if "video" not in kinds:
            return kinds, None
        path = self.root / "got.mp4"
        path.write_bytes(self.sink.got[-1][1])
        return kinds, probe(path, "codec_name,pix_fmt,width,height,nb_read_frames,r_frame_rate,color_transfer")

    def test_numbered_frames(self):
        self.frames(12)
        sweep = ["Blackhole", "--disk-time-sweep-dir", "50% film", "--video-fps", "24"]
        self.record(sweep, first=4, done=6, total=8, file="f009.png")
        kinds, video = self.make()
        self.assertEqual(kinds, ["frame", "video"])
        self.assertEqual(video, {"codec_name": "h264", "pix_fmt": "yuv420p", "width": 322, "height": 180,
                                 "nb_read_frames": "6", "r_frame_rate": "24/1", "color_transfer": "bt709"})
        # A later run of a named job shows the job from its first frame.
        self.record(sweep, first=4, done=6, total=8, file="f009.png", job="film")
        self.assertEqual(self.make()[1]["nb_read_frames"], "10")

    def test_hdr_video_file(self):
        source = self.root / "hdr.mp4"
        # 0.58 in PQ is 203 cd/m2, which must become nearly white.
        subprocess.run([media.tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "color=0x949494:size=1920x1080:rate=10",
                        "-frames:v", "3", "-pix_fmt", "yuv420p10le", "-c:v", "libx265", "-x265-params",
                        "log-level=error:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc", str(source)], check=True)
        self.assertTrue(media.is_hdr(source))
        self.record(["Blackhole", "--video-out", str(source)], artifacts=[source])
        kinds, video = self.make()
        self.assertEqual(kinds, ["frame", "video"])
        self.assertEqual((video["width"], video["height"], video["color_transfer"]), (1280, 720, "bt709"))
        for file, body in (("got.jpg", self.sink.got[0][1]), ("got.mp4", self.sink.got[1][1])):
            (self.root / file).write_bytes(body)
            pixel = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-i", str(self.root / file), "-vf", "scale=1:1",
                                    "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
            for value in pixel:
                self.assertAlmostEqual(value, 237, delta=5)

    def test_single_images(self):
        self.frames(1)
        small = self.film / "f000.png"
        self.record(["Blackhole"], artifacts=[small])
        self.assertEqual(self.make(), ([], None))  # the server has the PNG itself
        with open(small, "ab") as image:
            image.write(b"\0" * 600_000)
        self.record(["Blackhole"], artifacts=[small])
        self.assertEqual(self.make(), (["frame"], None))
        self.assertEqual(self.sink.got[0][1][:3], b"\xff\xd8\xff")

    def test_newest_frame_while_rendering(self):
        self.frames(5)
        meta = {"id": RUN, "command": ["Blackhole", "--disk-time-sweep-dir", str(self.film)], "cwd": str(self.root)}
        with mock.patch.object(media, "FRAME_INTERVAL", 0.05):
            sender = media.FrameSender(meta, self.sink.server_port)
            for done in range(1, 6):
                sender.look({"file": f"f{done - 1:03d}.png", "frames": {"first": 0, "done": done, "total": 5}})
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and sender.ready.is_set() or not self.sink.got:
                time.sleep(0.02)
        self.assertLess(len(self.sink.got), 5)
        self.assertEqual(sender.path, self.film / "f004.png")
        self.assertIsNone(media.frame_path(self.film, {"file": "../f004.png"}))


if __name__ == "__main__":
    unittest.main()

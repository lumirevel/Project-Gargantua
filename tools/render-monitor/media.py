#!/usr/bin/env python3
"""Small pictures and videos of a render for the dashboard.

While frames are rendered, FrameSender sends the newest one. After the render
has ended, this file run on its own makes a video that every browser plays, from
the numbered frames or from the video file. The render's files are only read,
and nothing here can reach the render: ffmpeg runs at the lowest priority."""

from http.client import HTTPConnection, HTTPException
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from outputs import first_image, frame_folder
from report import EventReader, Run, png_preview

WIDTH = 1280
FRAME_INTERVAL = 2.0
IMAGES = (".png", ".jpg", ".jpeg", ".tif", ".tiff")
VIDEOS = (".mp4", ".mov", ".mkv", ".m4v")
SCALE = f"scale=trunc(min({WIDTH}\\,iw)/2)*2:-2"
TAGS = "setparams=colorspace={}:color_primaries=bt709:color_trc=bt709"
FOR_VIDEO = ",scale=out_color_matrix=bt709:out_range=tv,format=yuv420p," + TAGS.format("bt709") + ":range=tv"


def pq_to_sdr(code):
    """Rec.2020 PQ to Rec.709 gamma 2.2: 203 cd/m2 is white, and brighter light rolls off
    near it. Without this HDR10 looks grey where it is read as SDR."""
    light = []
    for value in code:
        power = value ** (1 / 78.84375)
        light.append(10000 / 203 * (max(power - 0.8359375, 0) / (18.8515625 - 18.6875 * power)) ** (1 / 0.1593017578125))
    red, green, blue = light
    rgb = [max(value, 0) for value in (1.6605 * red - 0.5876 * green - 0.0728 * blue,
                                       -0.1246 * red + 1.1329 * green - 0.0083 * blue,
                                       -0.0182 * red - 0.1006 * green + 1.1187 * blue)]
    peak = max(rgb)
    if peak > 0.6:
        rgb = [value / peak * (0.6 + 0.4 * (1 - math.exp((0.6 - peak) / 0.4))) for value in rgb]
    return [value ** (1 / 2.2) for value in rgb]


def sdr_filter(source, folder):
    """The filter that a source needs to be shown as SDR. A table works with every
    ffmpeg; the filters made for this are missing in many builds."""
    if not is_hdr(source):
        return ""
    table = Path(folder) / "sdr.cube"
    steps = [index / 32 for index in range(33)]
    table.write_text("LUT_3D_SIZE 33\n" + "".join(
        "%.5f %.5f %.5f\n" % tuple(pq_to_sdr((red, green, blue))) for blue in steps for green in steps for red in steps))
    return f",format=gbrp10le,lut3d=file={table}:interp=tetrahedral," + TAGS.format("gbr")


def tool(name):
    """Path of ffmpeg or ffprobe, None when it is not installed."""
    chosen = os.environ.get("BH_FFMPEG")
    if chosen:
        chosen = str(Path(chosen).with_name(name))
    for path in (chosen, f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}"):
        if path and os.access(path, os.X_OK):
            return path
    return shutil.which(name)


def ffmpeg(*arguments, timeout):
    command = ["/usr/bin/nice", "-n", "19", tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    subprocess.run([*command, *arguments], stdin=subprocess.DEVNULL, check=True, timeout=timeout)


def is_hdr(path):
    probe = tool("ffprobe")
    if not probe:
        return False
    found = subprocess.run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_transfer",
                            "-of", "csv=p=0", str(path)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    return found.stdout.strip().startswith("smpte2084")


def make_picture(source, target):
    ffmpeg("-threads", "1", "-i", str(source), "-vf", SCALE + sdr_filter(source, target.parent), "-frames:v", "1", "-q:v", "3", str(target), timeout=60)


def make_video(source, target, start=None, count=None, fps=None):
    """`source` is a video file, or a numbered pattern with its first number, frames and speed."""
    numbered = start is not None
    probe = Path(str(source) % start) if numbered else source
    reading = ["-framerate", f"{fps:g}", "-start_number", str(start)] if numbered else []
    ffmpeg(*reading, "-i", str(source), *(["-frames:v", str(count)] if numbered else []),
           "-an", "-vf", SCALE + sdr_filter(probe, target.parent) + FOR_VIDEO,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-maxrate", "12M", "-bufsize", "24M",
           "-movflags", "+faststart", str(target), timeout=3600)


def send(port, run_id, kind, path):
    """Whether the server took the file; `kind` is frame or video."""
    connection = HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        with open(path, "rb") as body:
            connection.request("PUT", f"/api/runs/{run_id}/media/{kind}", body=body, headers={
                "Content-Type": "image/jpeg" if kind == "frame" else "video/mp4",
                "Content-Length": str(os.path.getsize(path))})
            return connection.getresponse().status == 200
    except (OSError, HTTPException):
        return False
    finally:
        connection.close()


class FrameSender:
    """Sends the newest finished frame from a thread of its own; frames in between are left out."""

    def __init__(self, meta, port):
        self.meta = meta
        self.port = port
        self.folder = frame_folder(meta["command"], Path(meta["cwd"]))
        self.offered = 0
        self.path = None
        self.ready = threading.Event()
        self.enabled = tool("ffmpeg") is not None
        if self.enabled:
            threading.Thread(target=self.work, daemon=True).start()

    def look(self, render):
        """Called with the state from the renderer's events."""
        done = render["frames"]["done"] if render else 0
        if not self.enabled or done <= self.offered or render["frames"]["total"] < 2:
            return
        self.offered = done
        path = frame_path(self.folder, render) or first_image(self.meta["command"], Path(self.meta["cwd"]))
        if path and path != self.path:
            self.path = path
            self.ready.set()

    def work(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "frame.jpg"
            while True:
                self.ready.wait()
                self.ready.clear()
                try:
                    make_picture(self.path, target)
                    send(self.port, self.meta["id"], "frame", target)
                except (OSError, subprocess.SubprocessError):
                    pass  # the next frame tries again
                time.sleep(FRAME_INTERVAL)


def frame_path(folder, render):
    """The newest frame's file; None when frames go into a video instead."""
    name = render["file"]
    if folder is None or not name or Path(name).name != name or Path(name).suffix.lower() not in IMAGES:
        return None
    return folder / name


def frames_of(meta, render):
    """(pattern, first, count) of the numbered frames this run finished, or None. Runs of
    one job share a folder, so a later run's video starts at the job's first frame."""
    newest = frame_path(frame_folder(meta["command"], Path(meta["cwd"])), render) if render else None
    number = newest and re.fullmatch(r"f(\d{3,})", newest.stem)
    if not number:
        return None
    pattern = str(newest.parent).replace("%", "%%") + "/f%03d" + newest.suffix
    first = render["frames"]["first"]
    count = render["frames"]["done"]
    if meta["job"]["id"] != meta["id"]:
        while first > 0 and Path(pattern % (first - 1)).is_file():
            first -= 1
            count += 1
    return pattern, first, count


def frame_rate(command):
    try:
        rate = float(command[command.index("--video-fps") + 1])
        return rate if 0 < rate <= 240 else 30.0
    except (ValueError, IndexError):
        return 30.0  # the renderer's own default


def plan(directory):
    """(meta, video source and its options, picture source) of an ended run."""
    meta = json.loads((directory / "run.json").read_text())
    ended = json.loads((directory / "exit.json").read_text()) if (directory / "exit.json").exists() else {"artifacts": []}
    run = Run(meta)
    if (directory / "events.jsonl").exists():
        EventReader(run).feed((directory / "events.jsonl").read_bytes())
    files = [Path(item["path"]) for item in ended["artifacts"] if item["status"] == "verified"]
    videos = [path for path in files if path.suffix.lower() in VIDEOS]
    if videos:
        return meta, (videos[0], {}), videos[0]
    numbered = frames_of(meta, run.state["render"])
    if numbered:
        pattern, first, count = numbered
        options = {"start": first, "count": count, "fps": frame_rate(meta["command"])}
        return meta, (pattern, options) if count > 1 else None, Path(pattern % first)
    images = [path for path in files if path.suffix.lower() in IMAGES]
    # A small PNG went to the server as it is.
    return meta, None, images[0] if images and not png_preview(ended["artifacts"]) else None


def main():
    directory = Path(sys.argv[1]).resolve()
    port = int(sys.argv[2])
    if not tool("ffmpeg"):
        return 0
    meta, video, picture = plan(directory)
    with tempfile.TemporaryDirectory() as folder:
        if picture:
            target = Path(folder) / "frame.jpg"
            make_picture(picture, target)
            send(port, meta["id"], "frame", target)
        if video and not meta.get("timing"):  # the next timed render may already run
            target = Path(folder) / "video.mp4"
            make_video(video[0], target, **video[1])
            send(port, meta["id"], "video", target)
    return 0


if __name__ == "__main__":
    sys.exit(main())

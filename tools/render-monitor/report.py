"""What the monitor knows about one run: log parsing, state, and delivery to the API."""

from base64 import b64encode
import codecs
from collections import deque
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import signal
import stat
import time


STAGE = re.compile(r"== (Build|Preprocess - .+|Stage .+|Outputs) ==")
COUNTER = re.compile(r"ETA_PROGRESS\s+(\d{1,15})\s+(\d{1,15})(?:\s+([\w.-]+))?(?:\s+.*)?")
TILE = re.compile(r"\b(?:tile=)?(\d{1,15})/(\d{1,15})(?=\s|\]|$)")
PHASE_SUMMARY = re.compile(r"\[eta-phase\] group=([\w.-]+) done (\d{1,15})/(\d{1,15}) \((tiles|ops)\).*")
DURATION = r"(?:\d+:\d{2}(?::\d{2})?|\d+(?:\.\d+)?s)"
TTY_ETA = re.compile(
    rf"\[eta\] ([\w.-]+)\s+(\d{{1,3}}\.\d)% {DURATION}<({DURATION}) \({DURATION}\)(?: .*)?"
)
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
MAX_LINE = 1600
MAX_LOGS = 150
MAX_PREVIEW_BYTES = 512 * 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def seconds(value):
    if value.endswith("s"):
        return float(value[:-1])
    total = 0
    for part in value.split(":"):
        total = total * 60 + int(part)
    return total


def phase_group(name):
    if name.startswith(("swift_trace", "gpu_trace")):
        return "trace"
    if name.startswith(("swift_prepass", "gpu_prepass")):
        return "light"
    if name.startswith(("swift_compose", "gpu_compose", "python_compose")):
        return "compose"
    return name


def percentage(done, total):
    return 100 * done / total if total > 0 and 0 <= done <= total else None


class Run:
    def __init__(self, meta):
        self.id = meta["id"]
        self.logs = deque(maxlen=MAX_LOGS)
        self.progress_revision = 0
        self.counted = False  # the log reports progress itself
        self.state = {
            "name": meta["name"],
            "kind": meta["kind"],
            "timing": bool(meta.get("timing")),
            "cwd": meta["cwd"],
            "command": meta["command"],
            "status": "running",
            "startedAt": meta["startedAt"],
            "finishedAt": None,
            "exitCode": None,
            "signal": None,
            "error": None,
            "artifacts": [{"path": path, "status": "pending"} for path in meta["artifacts"]],
            "stages": [{"name": "Command", "status": "running"}],
            "progress": None,
            "job": meta.get("job"),
            "events": None,
            "render": None,
            "reported": None,
            "gpu": None,
            "revision": 0,
        }

    def line(self, stream, line):
        line = ANSI.sub("", line).strip()
        if not line:
            return
        stage = STAGE.fullmatch(line)
        if stage and len(self.state["stages"]) < 32:
            self.end_stage("completed")
            self.state["stages"].append({"name": stage[1], "status": "running"})
            self.state["progress"] = None
        current = self.state["stages"][-1]
        if current["name"] == "Build":
            build_status = re.fullmatch(r"status\s+(completed|skipped \(--no-build\))", line)
            if build_status:
                self.end_stage("completed" if build_status[1] == "completed" else "skipped")

        counter = COUNTER.fullmatch(line)
        if counter:
            self.counted = True
            name = counter[3]
            tile = TILE.search(line)
            if tile:
                percent = percentage(int(tile[1]), int(tile[2]))
            elif name and name.startswith(("swift_", "gpu_")):
                # Swift's operation counter can span trace, lighting, and compose.
                percent = None
            else:
                percent = percentage(int(counter[1]), int(counter[2]))
            if current["name"] != "Outputs":
                self.observe(current, name, percent)
            return
        eta = TTY_ETA.fullmatch(line)
        if eta:
            name, display_percent, duration = eta.groups()
            tile = TILE.search(line)
            if tile:
                percent = percentage(int(tile[1]), int(tile[2]))
            elif "Python" in current["name"] and name == "compose":
                percent = float(display_percent)
            else:
                percent = None
            if name not in ("swift", "python") and current["name"] != "Outputs":
                self.counted = True
                eta_seconds = seconds(duration) if percent is not None and 0 < percent < 100 else None
                self.observe(current, name, percent, eta_seconds)
            return
        summary = PHASE_SUMMARY.fullmatch(line)
        if summary and current["name"] != "Outputs":
            name, done, total, unit = summary.groups()
            python = current["name"].endswith(" - Python")
            # Without a terminal the summaries come after all phases have been seen.
            past = any(phase["group"] == phase_group(name) for phase in current.get("phases", [])[:-1])
            if not past and (not python or name == "compose"):
                percent = percentage(int(done), int(total)) if unit == "tiles" or python else None
                if percent is not None or not current.get("phases"):
                    self.observe(current, name, percent)
        if line.startswith(("[eta-phase] ", "[eta] done ")):
            self.state["progress"] = None
        self.logs.append({"at": timestamp(), "stream": stream, "text": line})

    def observe(self, stage, name, percent, eta_seconds=None):
        self.progress_revision += 1
        row = stage
        if name:
            group = phase_group(name)
            phases = stage.setdefault("phases", [])
            if not phases or phases[-1]["group"] != group:
                if phases:
                    phases[-1]["status"] = "completed"
                if len(phases) >= 16:
                    phases.pop(0)
                phases.append({"group": group, "status": "running"})
            row = phases[-1]
        if percent is None:
            row.pop("progress", None)
            self.state["progress"] = None
            return
        progress = {
            "phase": name or stage["name"], "percent": percent, "etaSeconds": eta_seconds,
            "observedAt": timestamp(),
        }
        row["progress"] = progress
        self.state["progress"] = progress

    def end_stage(self, status):
        current = self.state["stages"][-1]
        if current["status"] == "running":
            current["status"] = status
            if current.get("phases"):
                current["phases"][-1]["status"] = status

    def finish(self, code, artifacts, error):
        error = verdict(code, artifacts, error)
        self.end_stage("completed" if code == 0 else "failed")
        self.state.update(
            status="completed" if error is None else "failed",
            finishedAt=timestamp(),
            exitCode=code if code is not None and code >= 0 else None,
            signal=signal.Signals(-code).name if code is not None and code < 0 else None,
            artifacts=artifacts,
            error=error,
            progress=None,
        )

    def snapshot(self, preview=None):
        # Time based, so a restarted collector continues above the old numbers.
        self.state["revision"] = max(self.state["revision"] + 1, time.time_ns() // 1_000_000)
        return json.dumps({**self.state, "logs": list(self.logs), "preview": preview},
                          ensure_ascii=False).encode()


def file_state(path):
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    return info


def signature(info):
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def signatures(paths):
    states = [file_state(Path(path)) for path in paths]
    return [state and signature(state) for state in states]


def check_artifact(path, before):
    path = Path(path)
    result = {"path": str(path)}
    try:
        after = file_state(path)
    except OSError as exc:
        return {**result, "status": "unreadable", "detail": str(exc)}
    if after is None:
        return {**result, "status": "missing"}
    if not stat.S_ISREG(after.st_mode):
        return {**result, "status": "not a regular file"}
    if after.st_size == 0:
        return {**result, "status": "empty", "bytes": 0}
    status = "unchanged" if before == signature(after) else "verified"
    return {**result, "status": status, "bytes": after.st_size}


def verdict(code, artifacts, error=None):
    """The reason a run failed, or None when it completed."""
    if error is None and code != 0:
        return "Command ended with a nonzero exit status or by signal."
    if error is None and any(item["status"] != "verified" for item in artifacts):
        return "One or more required output files did not pass verification."
    return error


def png_preview(artifacts):
    for index, item in enumerate(artifacts):
        path = Path(item["path"])
        if (item["status"] != "verified" or path.suffix.lower() != ".png"
                or item["bytes"] > MAX_PREVIEW_BYTES):
            continue
        try:
            descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
            with os.fdopen(descriptor, "rb") as image:
                if not stat.S_ISREG(os.fstat(image.fileno()).st_mode):
                    continue
                data = image.read(MAX_PREVIEW_BYTES + 1)
        except OSError:
            continue
        if len(data) == item["bytes"] and data.startswith(PNG_SIGNATURE):
            return {"artifact": index, "png": b64encode(data).decode("ascii")}
    return None


class LineReader:
    def __init__(self, run, stream):
        self.run = run
        self.stream = stream
        self.decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self.pending = ""
        self.truncated = False

    def feed(self, data, final=False):
        parts = re.split(r"[\r\n]", self.decoder.decode(data, final=final))
        for index, part in enumerate(parts):
            room = MAX_LINE - len(self.pending)
            self.pending += part[:room]
            self.truncated |= len(part) > room
            if index < len(parts) - 1 or final:
                if self.truncated:
                    self.run.line(self.stream, self.pending + "… [truncated]")
                else:
                    self.run.line(self.stream, self.pending)
                self.pending = ""
                self.truncated = False


def publish(port, run_id, payload):
    connection = HTTPConnection("127.0.0.1", port, timeout=0.75)
    try:
        connection.request("PUT", f"/api/runs/{run_id}", body=payload,
                           headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            return f"API returned HTTP {response.status}"
    except (OSError, HTTPException) as exc:
        return str(exc)
    finally:
        connection.close()
    return None


PHASES = ("trace", "refine", "compose")
MAX_BATCHES = 10
CURVE_POINTS = 20


def is_count(value):
    return type(value) is int and value >= 0


def is_range(value):
    return (isinstance(value, dict) and is_count(value.get("first")) and is_count(value.get("last"))
            and value["first"] <= value["last"])


def valid_event(event):
    """Whether this is a well-formed v1 event (EVENTS.md). Unknown fields are fine."""
    if not isinstance(event, dict) or event.get("v") != 1 or not is_count(event.get("sequence")):
        return False
    frames = event.get("frames")
    if not (isinstance(frames, dict) and all(is_count(frames.get(key)) for key in ("first", "done", "total"))
            and frames["done"] <= frames["total"]):
        return False
    name = event.get("event")
    if name == "run.conditions":
        values = event.get("values")
        return isinstance(values, dict) and all(type(value) in (str, int, float, bool) for value in values.values())
    if name == "batch.started":
        return is_range(event.get("batch"))
    if name == "batch.progress":
        return (is_range(event.get("batch")) and event.get("phase") in PHASES
                and is_count(event.get("done")) and is_count(event.get("total"))
                and event["done"] <= event["total"])
    if name == "frame.completed":
        return is_count(event.get("frame")) and isinstance(event.get("file"), str)
    if name == "batch.completed":
        times = event.get("phaseMs")
        return (is_range(event.get("batch")) and is_count(event.get("elapsedMs")) and isinstance(times, dict)
                and all(key in PHASES and is_count(value) for key, value in times.items()))
    if name == "gpu.retry":
        return is_count(event.get("retries")) and isinstance(event.get("message"), str)
    return False


def progress_curve(points, duration):
    """When a phase reached each 1/CURVE_POINTS of its work, in thousandths of its duration.

    Rays differ in cost, so the share of the work done is not the share of the
    time; the next batch of the same scene follows nearly the same curve."""
    if len(points) < 2 or duration <= 0:
        return None
    start = points[0][1]
    curve = []
    index = 1
    for step in range(1, CURVE_POINTS + 1):
        share = step / CURVE_POINTS
        while index < len(points) - 1 and points[index][0] < share:
            index += 1
        (a, at_a), (b, at_b) = points[index - 1], points[index]
        at = at_a + (at_b - at_a) * min(max((share - a) / (b - a), 0), 1) if b > a else at_b
        value = min(max(round(1000 * (at - start) / duration), 0), 1000)
        curve.append(max(value, curve[-1] if curve else 0))
    return curve


class EventReader:
    """JSON lines from the renderer's event pipe (EVENTS.md). The writer drops
    events when the pipe is full, so gaps in `sequence` are counted as missing."""

    def __init__(self, run):
        self.run = run
        self.pending = b""
        self.points = {}  # phase of the running batch -> [(share done, timeMs)]

    def feed(self, data):
        *lines, self.pending = (self.pending + data).split(b"\n")
        self.pending = self.pending[-MAX_LINE:]
        for line in lines:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if valid_event(event):
                self.apply(event)

    def apply(self, event):
        state = self.run.state
        seen = state["events"] or {"received": 0, "missing": 0, "sequence": 0}
        if event["sequence"] <= seen["sequence"]:
            return
        state["events"] = {
            "received": seen["received"] + 1,
            "missing": seen["missing"] + event["sequence"] - seen["sequence"] - 1,
            "sequence": event["sequence"],
        }
        render = state["render"] or {
            "frames": None, "batch": None, "phase": None, "file": None, "batches": [], "retries": 0, "retry": None,
        }
        state["render"] = render
        render["frames"] = {key: event["frames"][key] for key in ("first", "done", "total")}
        name = event["event"]
        if name == "run.conditions":
            state["reported"] = {**(state["reported"] or {}), **event["values"]}
        if name in ("batch.started", "batch.progress"):
            render["batch"] = {key: event["batch"][key] for key in ("first", "last")}
            render["phase"] = None
        if name == "batch.started":
            self.points = {}
        if name == "batch.progress":
            if event["total"]:
                self.points.setdefault(event["phase"], []).append((event["done"] / event["total"], event["timeMs"]))
            render["phase"] = {"name": event["phase"], "done": event["done"], "total": event["total"]}
            if not self.run.counted:  # run_pipeline.sh without a terminal prints no progress
                self.run.observe(state["stages"][-1], event["phase"], percentage(event["done"], event["total"]))
        elif name == "frame.completed":
            render["file"] = event["file"][:255]
        elif name == "batch.completed":
            render["batches"] = [*render["batches"], {
                "first": event["batch"]["first"], "last": event["batch"]["last"],
                "elapsedMs": event["elapsedMs"], "phaseMs": event["phaseMs"],
                "curves": {name: curve for name, points in self.points.items()
                           if (curve := progress_curve(points, event["phaseMs"].get(name, 0)))},
            }][-MAX_BATCHES:]
            render["batch"] = render["phase"] = None
        elif name == "gpu.retry":
            render["retries"] = event["retries"]
            render["retry"] = event["message"][:160]
        self.run.progress_revision += 1

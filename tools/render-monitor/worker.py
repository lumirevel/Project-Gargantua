#!/usr/bin/env python3
"""Run a local render command and report observations to the monitor."""

import argparse
from base64 import b64encode
import codecs
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import errno
import fcntl
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import pty
import re
import selectors
import signal
import stat
import struct
import subprocess
import sys
import termios
import time
from uuid import uuid4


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
    def __init__(self, args):
        self.id = str(uuid4())
        self.logs = deque(maxlen=MAX_LOGS)
        self.progress_revision = 0
        self.state = {
            "name": args.name,
            "kind": args.kind,
            "cwd": str(args.cwd),
            "command": args.command,
            "status": "running",
            "startedAt": timestamp(),
            "finishedAt": None,
            "exitCode": None,
            "signal": None,
            "error": None,
            "artifacts": [{"path": str(path), "status": "pending"} for path in args.artifact],
            "stages": [{"name": "Command", "status": "running"}],
            "progress": None,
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
                eta_seconds = seconds(duration) if percent is not None and 0 < percent < 100 else None
                self.observe(current, name, percent, eta_seconds)
            return
        summary = PHASE_SUMMARY.fullmatch(line)
        if summary and current["name"] != "Outputs":
            name, done, total, unit = summary.groups()
            python = current["name"].endswith(" - Python")
            if not python or name == "compose":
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
            "firstPercent": row.get("progress", {}).get("firstPercent", percent),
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
        if error is None and code != 0:
            error = "Command ended with a nonzero exit status or by signal."
        if error is None and any(item["status"] != "verified" for item in artifacts):
            error = "One or more required output files did not pass verification."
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
        self.state["revision"] += 1
        return json.dumps({**self.state, "logs": list(self.logs), "preview": preview},
                          ensure_ascii=False).encode()


def file_state(path):
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    return info


def signature(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def check_artifact(path, before):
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
    status = "unchanged" if before and signature(before) == signature(after) else "verified"
    return {**result, "status": status, "bytes": after.st_size}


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


def watch_process(args, run, reporter, requested_signal):
    master = slave = None
    task = None
    if args.eta_tty:
        master, slave = pty.openpty()
    try:
        if slave is not None:
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 240, 0, 0))
        with subprocess.Popen(
            args.command, cwd=args.cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=slave if slave is not None else subprocess.PIPE, start_new_session=True,
        ) as process, selectors.DefaultSelector() as selector:
            if slave is not None:
                os.close(slave)
                slave = None
            selector.register(process.stdout, selectors.EVENT_READ, LineReader(run, "stdout"))
            selector.register(master if master is not None else process.stderr,
                              selectors.EVENT_READ, LineReader(run, "stderr"))
            last_update = 0.0
            reported_progress = 0
            drain_until = None
            sent_signal = None
            kill_at = None
            while True:
                now = time.monotonic()
                if requested_signal and sent_signal is None:
                    sent_signal = requested_signal[0]
                    kill_at = now + 5
                    try:
                        os.killpg(process.pid, sent_signal)
                    except ProcessLookupError:
                        pass
                if kill_at is not None and now >= kill_at:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    kill_at = None
                code = process.poll()
                if code is not None:
                    if drain_until is None:
                        drain_until = now + 1
                    if not selector.get_map() or now >= drain_until:
                        for key in list(selector.get_map().values()):
                            key.data.feed(b"", final=True)
                        return code, task
                progress_changed = reported_progress != run.progress_revision
                interval = 0.020 if progress_changed else 0.75
                if now - last_update >= interval and (task is None or task.done()):
                    task = reporter.submit(publish, args.port, run.id, run.snapshot())
                    reported_progress = run.progress_revision
                    last_update = now
                timeout = 0.015 if reported_progress != run.progress_revision else 0.2
                for key, _ in selector.select(timeout=timeout):
                    try:
                        data = os.read(key.fd, 16384)
                    except OSError as exc:
                        if key.fd != master or exc.errno != errno.EIO:
                            raise
                        data = b""
                    key.data.feed(data, final=not data)
                    if not data:
                        selector.unregister(key.fileobj)
    finally:
        for descriptor in (slave, master):
            if descriptor is not None:
                os.close(descriptor)


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__, usage="%(prog)s OPTIONS -- COMMAND [ARG ...]")
    parser.add_argument("--cwd", required=True, type=Path, help="exact renderer checkout or working directory")
    parser.add_argument("--artifact", required=True, type=Path, action="append", help="required output file, repeatable")
    parser.add_argument("--name", required=True)
    parser.add_argument("--kind", choices=("render", "mock"), help="override automatic run classification")
    parser.add_argument("--port", type=int, default=3737)
    parser.add_argument("--eta-tty", action="store_true", help="capture pipeline_eta.py's stderr terminal display")
    if argv in (["-h"], ["--help"]):
        parser.parse_args(argv)
    if "--" not in argv or argv[-1] == "--":
        parser.error("supply a command after --")
    split = argv.index("--")
    args = parser.parse_args(argv[:split])
    args.command = argv[split + 1:]
    args.cwd = args.cwd.expanduser().resolve()
    if not args.cwd.is_dir() or not 1 <= args.port <= 65535:
        parser.error("--cwd must be a directory and --port must be in 1–65535")
    args.artifact = list(dict.fromkeys(args.cwd / path.expanduser() for path in args.artifact))
    if len(args.artifact) > 32:
        parser.error("supply at most 32 required output files")
    return args


def main():
    args = parse_args(sys.argv[1:])
    run = Run(args)
    requested_signal = []
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda signum, _: requested_signal.append(signum))
    print(f"Monitor run {run.id} · http://127.0.0.1:{args.port}/", flush=True)
    error = code = None
    before = None
    with ThreadPoolExecutor(max_workers=1) as reporter:
        try:
            before = {path: file_state(path) for path in args.artifact}
            code, task = watch_process(args, run, reporter, requested_signal)
            if task is not None:
                task.result()
        except OSError as exc:
            error = str(exc)
    artifacts = (run.state["artifacts"] if before is None
                 else [check_artifact(path, before[path]) for path in args.artifact])
    run.finish(code, artifacts, error)
    preview = png_preview(artifacts) if run.state["status"] == "completed" else None
    payload = run.snapshot(preview)
    for attempt in range(6):
        send_error = publish(args.port, run.id, payload)
        if send_error is None:
            break
        if attempt < 5:
            time.sleep(0.5)
    if send_error is not None:
        print(f"Could not report final state: {send_error}", file=sys.stderr)
    print(f"{run.state['status']} · exit={run.state['exitCode']} · signal={run.state['signal']}", flush=True)
    if run.state["error"]:
        print(run.state["error"], file=sys.stderr)
    if code is not None and code < 0:
        return 128 - code
    return code or int(run.state["status"] == "failed" or send_error is not None)


if __name__ == "__main__":
    sys.exit(main())

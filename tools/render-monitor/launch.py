#!/usr/bin/env python3
"""Run a local render command with a separate monitor collector beside it.

The render writes its output to files and its events to a pipe that never
blocks, so the collector and the API can stop, hang or fail without
touching it."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import pty
import re
import select
import shlex
import shutil
import signal
import struct
import subprocess
import sys
import termios
import threading
import time
from types import SimpleNamespace
from uuid import uuid4

from collector import NOT_DELIVERED
from outputs import outputs, title
from report import check_artifact, signatures, timestamp, verdict


DEFAULT_STATE = Path.home() / "Library/Application Support/Blackhole Render Monitor"
EVENT_FD = "BH_RENDER_EVENT_FD"
QUIET = {"BH_RENDER_MONITOR": "0"}  # a timed render: no events, and the script does not attach again
F_SETNOSIGPIPE = 73  # macOS <sys/fcntl.h>; not in Python's fcntl
JOB_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
MAX_JOB_FRAMES = 1_000_000
MAX_RUN_DIRECTORIES = 50
MAX_RESTARTS = 3
COLLECTOR_GRACE = 10.0
KILL_GRACE = 5.0
DEFAULT_PORT = 3737


def record(path, value):
    """Write a whole JSON file or none of it."""
    temporary = path.with_suffix(".tmp")
    with open(temporary, "w") as file:
        json.dump(value, file, ensure_ascii=False)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


def make_run_directory(run_id):
    root = Path(os.environ.get("RENDER_MONITOR_STATE_DIR") or DEFAULT_STATE) / "runs"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    finished = sorted((path.parent for path in root.glob("*/exit.json")),
                      key=lambda path: path.stat().st_mtime)
    for old in finished[:-(MAX_RUN_DIRECTORIES - 1)]:
        shutil.rmtree(old, ignore_errors=True)
    directory = root / run_id
    directory.mkdir(mode=0o700)
    return directory


def make_event_pipe():
    """A pipe whose writer gets an error, never a wait or SIGPIPE, when nobody reads."""
    reader, writer = os.pipe()
    os.set_blocking(reader, False)
    os.set_blocking(writer, False)
    fcntl.fcntl(writer, F_SETNOSIGPIPE, 1)
    return reader, writer


class Supervisor:
    """Keeps one collector running. Trouble here is reported, never raised."""

    def __init__(self, directory, event_fd):
        self.directory = directory
        self.event_fd = event_fd
        self.process = None
        self.restarts = 0
        self.start()

    def start(self):
        try:
            with open(self.directory / "collector.log", "a") as log:
                self.process = subprocess.Popen(
                    [sys.executable, str(Path(__file__).with_name("collector.py")), str(self.directory),
                     "--event-fd", str(self.event_fd)],
                    stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                    pass_fds=(self.event_fd,), start_new_session=True)
            (self.directory / "collector.pid").write_text(str(self.process.pid))
        except OSError as exc:
            self.process = None
            print(f"Monitor collector did not start: {exc}", file=sys.stderr)

    def keep_alive(self):
        stopped = self.process is None or self.process.poll() is not None
        if stopped and self.restarts < MAX_RESTARTS:
            self.restarts += 1
            print("Monitor collector stopped; starting it again.", file=sys.stderr, flush=True)
            self.start()

    def finish(self):
        """Wait for the final report. A stuck or crashed collector is replaced once."""
        for replaced in (False, True):
            if self.process is None or self.process.poll() not in (None, 0, NOT_DELIVERED):
                self.start()
            if self.process is None:
                continue
            try:
                code = self.process.wait(timeout=COLLECTOR_GRACE)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
                continue
            if code in (0, NOT_DELIVERED):
                return code == 0
        return False


def relay_terminal(master, path):
    """Copy the render's terminal stderr into its log file."""
    with open(path, "ab", buffering=0) as log:
        while True:
            try:
                data = os.read(master, 16384)
            except OSError:
                data = b""
            if not data:
                return
            log.write(data)


def write_all(descriptor, data):
    while data:
        try:
            data = data[os.write(descriptor, data):]
        except BlockingIOError:
            select.select([], [descriptor], [])


def mirror(path, descriptor, ended):
    """Copy a growing log to one of our own outputs until the command has ended."""
    with open(path, "rb", buffering=0) as log:
        while True:
            last = ended.is_set()
            data = log.read(65536)
            if data:
                try:
                    write_all(descriptor, data)
                except OSError:
                    return  # nobody reads it any more; the render goes on
            elif last:
                return
            else:
                ended.wait(0.05)


def run_command(args, directory, event_writer, collector, requested_signal):
    master = slave = relay = None
    ended = threading.Event()
    mirrors = []
    # One output for both (2>&1, a terminal, the GUI) keeps the order of their lines.
    together = args.attached and os.path.sameopenfile(1, 2)
    if args.eta_tty:
        master, slave = pty.openpty()
        size = struct.pack("HHHH", 24, 240, 0, 0)
        if args.attached:
            size = fcntl.ioctl(2, termios.TIOCGWINSZ, size)
            modes = termios.tcgetattr(slave)
            modes[1] &= ~termios.OPOST  # the real terminal turns \n into \r\n, once
            termios.tcsetattr(slave, termios.TCSANOW, modes)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, size)
        relay = threading.Thread(target=relay_terminal, args=(master, directory / "stderr.log"), daemon=True)
    try:
        with open(directory / "stdout.log", "ab") as out, open(directory / "stderr.log", "ab") as err:
            stderr = err if slave is None else slave
            process = subprocess.Popen(
                args.command, cwd=args.cwd, stdin=subprocess.DEVNULL, stdout=stderr if together else out,
                stderr=stderr, pass_fds=(event_writer,),
                env={**os.environ, **(QUIET if args.timing else {EVENT_FD: str(event_writer)})}, start_new_session=True)
    finally:
        if slave is not None:
            os.close(slave)
    if relay:
        relay.start()
    if args.attached:
        for descriptor, name in ((1, "stdout.log"), (2, "stderr.log")):
            mirrors.append(threading.Thread(target=mirror, args=(directory / name, descriptor, ended), daemon=True))
            mirrors[-1].start()
    record(directory / "started.json", {"pid": process.pid})
    kill_at = None
    sent = False
    while True:
        try:
            code = process.wait(timeout=0.25)
            break
        except subprocess.TimeoutExpired:
            pass
        if requested_signal and not sent:
            sent = True
            kill_at = time.monotonic() + KILL_GRACE
            signal_group(process.pid, requested_signal[0])
        if kill_at is not None and time.monotonic() >= kill_at:
            kill_at = None
            signal_group(process.pid, signal.SIGKILL)
        collector.keep_alive()
    if relay:
        relay.join(timeout=1)
    ended.set()
    for thread in mirrors:
        thread.join()
    return code


def signal_group(pid, signum):
    try:
        os.killpg(pid, signum)
    except ProcessLookupError:
        pass


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__, usage="%(prog)s OPTIONS -- COMMAND [ARG ...]")
    parser.add_argument("--cwd", required=True, type=Path, help="exact renderer checkout or working directory")
    parser.add_argument("--artifact", required=True, type=Path, action="append", help="required output file, repeatable")
    parser.add_argument("--name", required=True)
    parser.add_argument("--kind", choices=("render", "mock"), help="override automatic run classification")
    parser.add_argument("--job", metavar="ID", help="the result this run belongs to; runs with the same ID add up")
    parser.add_argument("--job-name", help="shown for the job, default: its ID")
    parser.add_argument("--job-frames", type=int, metavar="N", help="frames in the whole job")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--eta-tty", action="store_true", help="capture pipeline_eta.py's stderr terminal display")
    if argv in (["-h"], ["--help"]):
        parser.parse_args(argv)
    if "--" not in argv or argv[-1] == "--":
        parser.error("supply a command after --")
    split = argv.index("--")
    args = parser.parse_args(argv[:split])
    args.command = argv[split + 1:]
    args.attached = False
    args.timing = False
    args.cwd = args.cwd.expanduser().resolve()
    if not args.cwd.is_dir() or not 1 <= args.port <= 65535:
        parser.error("--cwd must be a directory and --port must be in 1–65535")
    if args.job is None and (args.job_name is not None or args.job_frames is not None):
        parser.error("--job-name and --job-frames need --job")
    if args.job is not None and not JOB_ID.fullmatch(args.job):
        parser.error("--job must be 1 to 64 of A-Z a-z 0-9 . _ - and start with a letter or digit")
    if args.job_frames is not None and not 1 <= args.job_frames <= MAX_JOB_FRAMES:
        parser.error(f"--job-frames must be in 1–{MAX_JOB_FRAMES}")
    args.artifact = list(dict.fromkeys(args.cwd / path.expanduser() for path in args.artifact))
    if len(args.artifact) > 32:
        parser.error("supply at most 32 required output files")
    return args


def catch_signals(*signals):
    """The signals that arrive from now on, for run_command to pass on."""
    requested = []
    for signum in signals:
        signal.signal(signum, lambda signum, _: requested.append(signum))
    return requested


def open_run(args):
    """Record a new run and start its collector."""
    run_id = str(uuid4())
    directory = make_run_directory(run_id)
    paths = [str(path) for path in args.artifact]
    before = [None] * len(paths)
    error = None
    try:
        before = signatures(paths)
    except OSError as exc:
        error = str(exc)
    for stream in ("stdout", "stderr"):
        (directory / f"{stream}.log").touch()
    record(directory / "run.json", {
        "id": run_id, "name": args.name, "kind": args.kind, "cwd": str(args.cwd), "command": args.command,
        "timing": args.timing, "startedAt": timestamp(), "port": args.port, "launcherPid": os.getpid(),
        "artifacts": paths, "before": before,
        "job": {"id": args.job or run_id, "name": args.job_name or args.job or args.name,
                "frames": args.job_frames},
    })
    event_reader, event_writer = make_event_pipe()
    return SimpleNamespace(id=run_id, directory=directory, paths=paths, before=before, error=error,
                           event_writer=event_writer, collector=Supervisor(directory, event_reader))


def close_run(run, code, error):
    """Check the output files and record the end. Returns the reason of a failure."""
    os.close(run.event_writer)
    artifacts = ([{"path": path, "status": "pending"} for path in run.paths] if error
                 else [check_artifact(path, state) for path, state in zip(run.paths, run.before)])
    error = verdict(code, artifacts, error)
    record(run.directory / "exit.json", {"code": code, "artifacts": artifacts, "error": error})
    return error


def attach(command):
    """Run a render script in place of this process: same output, signals and exit
    status. An exception from here means that the command has not started."""
    requested_signal = catch_signals(signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
    cwd = Path.cwd()
    artifacts = outputs(command, cwd)
    name = title(command, artifacts)
    args = SimpleNamespace(
        command=command, cwd=cwd, artifact=artifacts, name=name, kind="render", job=None, job_name=None,
        job_frames=None, port=int(os.environ.get("BH_RENDER_MONITOR_PORT") or DEFAULT_PORT),
        eta_tty=os.isatty(2), attached=True, timing=os.environ.get("BH_RENDER_MONITOR") == "timing")
    run = open_run(args)
    print(f"info: shown in the render monitor · http://127.0.0.1:{args.port}/", file=sys.stderr, flush=True)
    code = run_command(args, run.directory, run.event_writer, run.collector, requested_signal)
    try:
        close_run(run, code, run.error)  # the collector reports it; nobody waits for that
    except OSError as exc:
        print(f"note: the render monitor missed the end of this render ({exc})", file=sys.stderr)
    return 128 - code if code < 0 else code


def main():
    args = parse_args(sys.argv[1:])
    requested_signal = catch_signals(signal.SIGINT, signal.SIGTERM)
    run = open_run(args)
    directory, collector = run.directory, run.collector
    print(f"Monitor run {run.id} · http://127.0.0.1:{args.port}/", flush=True)
    code, error = None, run.error
    if error is None:
        try:
            code = run_command(args, directory, run.event_writer, collector, requested_signal)
        except OSError as exc:
            error = str(exc)
    error = close_run(run, code, error)
    # The render's own result decides the exit status; a monitor failure is only a warning.
    exit_code = code if code is not None and code >= 0 else None
    signal_name = signal.Signals(-code).name if code is not None and code < 0 else None
    print(f"{'failed' if error else 'completed'} · exit={exit_code} · signal={signal_name}", flush=True)
    if error:
        print(error, file=sys.stderr)
    if not collector.finish():
        resend = shlex.join(["python3", str(Path(__file__).with_name("collector.py")), str(directory)])
        print(f"The monitor did not receive the final state. To send it again: {resend}", file=sys.stderr)
    if code is not None and code < 0:
        return 128 - code
    return code or int(error is not None)


if __name__ == "__main__":
    sys.exit(main())

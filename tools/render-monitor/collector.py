#!/usr/bin/env python3
"""Follow one run's files and event pipe and report it to the monitor API.

The run directory is the whole input, so a collector can be killed and started
again at any time; run by hand on a finished run it sends the result again."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import time

from gpu import GpuMeter
from media import FrameSender, tool
from report import EventReader, LineReader, Run, check_artifact, png_preview, publish


NOT_DELIVERED = 3
CHUNK = 65536
CHUNKS_PER_TURN = 16
HEARTBEAT = 0.75
TIMING_HEARTBEAT = 2.0  # the page calls a run lost after 5 s
ORPHANED = "The launcher stopped before the render ended; its exit status is unknown."


def load(path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return None


class Collector:
    def __init__(self, directory, port, event_fd):
        self.directory = directory
        self.port = port
        self.meta = load(directory / "run.json")
        self.run = Run(self.meta)
        # A timed render is left alone: its log is read once, at the end.
        self.timing = self.run.state["timing"]
        self.heartbeat = TIMING_HEARTBEAT if self.timing else HEARTBEAT
        self.sources = {}
        self.queue = select.kqueue()
        self.gone = set()
        self.watched = {}
        for stream in ("stdout", "stderr"):
            descriptor = os.open(directory / f"{stream}.log", os.O_RDONLY)
            self.sources[descriptor] = LineReader(self.run, stream)
            if not self.timing:
                self.watch(descriptor, select.KQ_FILTER_VNODE, select.KQ_NOTE_WRITE | select.KQ_NOTE_EXTEND)
        # The pipe can be read once, so every event is kept in the run directory
        # before it is used; a new collector starts from there.
        self.events = EventReader(self.run)
        self.event_fd = event_fd
        kept = directory / "events.jsonl"
        if kept.exists():
            self.events.feed(kept.read_bytes())
        if event_fd is not None:
            self.kept = open(kept, "ab", buffering=0)
            self.sources[event_fd] = self.events
            self.watch(event_fd, select.KQ_FILTER_READ)
        # New files in the directory (started.json, exit.json) wake the loop.
        self.watch(os.open(directory, os.O_RDONLY), select.KQ_FILTER_VNODE, select.KQ_NOTE_WRITE)
        self.watch_process("launcher", self.meta["launcherPid"])
        self.frames = FrameSender(self.meta, port)

    def watch(self, ident, kind, flags=0):
        self.queue.control([select.kevent(ident, kind, select.KQ_EV_ADD | select.KQ_EV_CLEAR, flags)], 0)

    def watch_process(self, name, pid):
        self.watched[pid] = name
        try:
            self.watch(pid, select.KQ_FILTER_PROC, select.KQ_NOTE_EXIT)
        except ProcessLookupError:
            self.gone.add(name)

    def drain(self):
        """Read a bounded amount from every source; True when more is waiting."""
        more = False
        for descriptor, reader in self.sources.items():
            for _ in range(CHUNKS_PER_TURN):
                try:
                    data = os.read(descriptor, CHUNK)
                except BlockingIOError:
                    break
                if not data:
                    break
                if descriptor == self.event_fd:
                    self.kept.write(data)
                reader.feed(data)
            else:
                more = True
        return more

    def outcome(self):
        """The recorded end of the run, or None while it can still be running."""
        if "renderer" not in self.watched.values():
            started = load(self.directory / "started.json")
            if started:
                self.watch_process("renderer", started["pid"])
        orphaned = "launcher" in self.gone and (
            "renderer" in self.gone or "renderer" not in self.watched.values())
        # Read after the checks above: the launcher records the end before it exits.
        recorded = load(self.directory / "exit.json")
        if recorded or not orphaned:
            return recorded
        artifacts = [check_artifact(path, before)
                     for path, before in zip(self.meta["artifacts"], self.meta["before"])]
        return {"code": None, "artifacts": artifacts, "error": ORPHANED}

    def follow(self, reporter):
        task = None
        sent_at = 0.0
        sent_revision = 0
        caught_up = False
        while True:
            # Look for the end first, so the drain below covers everything written before it.
            outcome = self.outcome()
            more = self.drain() if outcome or not self.timing else False
            if outcome and not more:
                break
            # A restarted collector replays the log before it reports anything.
            caught_up = caught_up or not more
            if caught_up:
                self.frames.look(self.run.state["render"])
            now = time.monotonic()
            changed = sent_revision != self.run.progress_revision
            due = caught_up and now - sent_at >= (0.020 if changed else self.heartbeat)
            if due and (task is None or task.done()):
                task = reporter.submit(publish, self.port, self.run.id, self.run.snapshot())
                sent_revision = self.run.progress_revision
                sent_at = now
            pending = sent_revision != self.run.progress_revision
            timeout = 0 if more else 0.015 if pending else self.heartbeat
            for event in self.queue.control(None, 16, timeout):
                if event.filter == select.KQ_FILTER_PROC:
                    self.gone.add(self.watched[event.ident])
        for reader in self.sources.values():
            if isinstance(reader, LineReader):
                reader.feed(b"", final=True)
        self.run.finish(outcome["code"], outcome["artifacts"], outcome["error"])

    def deliver(self):
        completed = self.run.state["status"] == "completed"
        payload = self.run.snapshot(png_preview(self.run.state["artifacts"]) if completed else None)
        for attempt in range(6):
            if attempt:
                time.sleep(0.5)
            error = publish(self.port, self.run.id, payload)
            if error is None:
                self.make_media()
                return 0
        print(f"Could not report final state: {error}", file=sys.stderr)
        return NOT_DELIVERED

    def make_media(self):
        """Pictures and videos take longer than the launcher waits, so another process makes them."""
        if tool("ffmpeg"):
            subprocess.Popen(
                [sys.executable, str(Path(__file__).with_name("media.py")), str(self.directory), str(self.port)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=sys.stderr, start_new_session=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--port", type=int, help="default: the port the run was started with")
    parser.add_argument("--event-fd", type=int, help="inherited read end of the event pipe")
    args = parser.parse_args()
    directory = args.directory.resolve()
    port = args.port or load(directory / "run.json")["port"]
    collector = Collector(directory, port, args.event_fd)
    meter = GpuMeter(collector.run, lambda: (load(directory / "started.json") or {}).get("pid"))
    if load(directory / "exit.json") is None and not collector.timing:
        meter.start()
    with ThreadPoolExecutor(max_workers=1) as reporter:
        collector.follow(reporter)
    meter.stopped.set()
    return collector.deliver()


if __name__ == "__main__":
    sys.exit(main())

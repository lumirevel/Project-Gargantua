"""GPU load of the whole Mac and of one run, from the driver's own counters (no root needed)."""

from collections import deque
import os
import plistlib
import re
import subprocess
import threading
import time
from xml.parsers.expat import ExpatError


INTERVAL = 2.0
RECENT = 5
# The accelerator and, one level below, its clients: one or more per process. -l adds their properties.
COMMAND = ["/usr/sbin/ioreg", "-a", "-r", "-l", "-d", "2", "-c", "IOAccelerator"]
CREATOR = re.compile(r"pid (\d+),")


def parse(data):
    """(utilization in percent, bytes in use, {pid: GPU nanoseconds so far}), or None when the
    driver does not report them."""
    try:
        accelerators = plistlib.loads(data)
    except (ValueError, ExpatError):
        return None
    for accelerator in accelerators:
        load = accelerator.get("PerformanceStatistics", {})
        if "Device Utilization %" not in load or "In use system memory" not in load:
            continue
        used = {}
        for client in accelerator.get("IORegistryEntryChildren", []):
            if creator := CREATOR.match(client.get("IOUserClientCreator", "")):
                pid = int(creator[1])
                used[pid] = used.get(pid, 0) + sum(
                    queue.get("accumulatedGPUTime", 0) for queue in client.get("AppUsage", []))
        return min(load["Device Utilization %"], 100), load["In use system memory"], used
    return None


def in_group(pid, group):
    try:
        return os.getpgid(pid) == group
    except OSError:
        return False


class GpuMeter(threading.Thread):
    """Keeps run.state["gpu"] current. A daemon, so a hanging ioreg cannot delay the end of a run.

    `group()` gives the process group of the run's command, or None before it has started."""

    def __init__(self, run, group):
        super().__init__(daemon=True)
        self.run_state = run.state
        self.group = group
        self.stopped = threading.Event()
        self.recent = deque(maxlen=RECENT)
        self.count = 0
        self.average = 0.0
        self.used = None  # the last sample's nanoseconds of each process
        self.own = 0
        self.own_recent = deque(maxlen=RECENT + 1)

    def add(self, utilization, memory, used, now):
        self.recent.append(utilization)
        self.count += 1
        self.average += (utilization - self.average) / self.count
        self.run_state["gpu"] = {
            "utilization": round(sum(self.recent) / len(self.recent)),
            "average": round(self.average),
            "memoryBytes": memory,
            "ownUtilization": self.add_own(used, now),
        }

    def add_own(self, used, now):
        """The run's own share of the last seconds. The counters move when a command buffer
        ends, so a single interval can read far too high or low."""
        group = self.group()
        if group is None:
            return None
        used = {pid: time for pid, time in used.items() if in_group(pid, group)}
        if self.used is not None:
            self.own += sum(max(time - self.used.get(pid, 0), 0) for pid, time in used.items())
        self.used = used
        self.own_recent.append((now, self.own))
        (start, before), (end, after) = self.own_recent[0], self.own_recent[-1]
        return min(round((after - before) / (end - start) / 1e7), 100) if end > start else None

    def run(self):
        while True:
            try:
                sample = parse(subprocess.run(COMMAND, capture_output=True, timeout=INTERVAL).stdout)
            except (OSError, subprocess.SubprocessError):
                sample = None
            if self.stopped.is_set():
                return
            if sample:
                self.add(*sample, time.monotonic())
            if self.stopped.wait(INTERVAL):
                return

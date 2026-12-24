"""GPU load of the whole Mac, from the driver's own counters (no root needed)."""

from collections import deque
import re
import subprocess
import threading


INTERVAL = 2.0
RECENT = 5
COMMAND = ["/usr/sbin/ioreg", "-r", "-d", "1", "-w", "0", "-c", "IOAccelerator"]
UTILIZATION = re.compile(r'"Device Utilization %"=(\d+)')
MEMORY = re.compile(r'"In use system memory"=(\d+)')


def parse(text):
    """(utilization in percent, bytes in use), or None when the driver does not report them."""
    utilization, memory = UTILIZATION.search(text), MEMORY.search(text)
    return (min(int(utilization[1]), 100), int(memory[1])) if utilization and memory else None


class GpuMeter(threading.Thread):
    """Keeps run.state["gpu"] current. A daemon, so a hanging ioreg cannot delay the end of a run."""

    def __init__(self, run):
        super().__init__(daemon=True)
        self.run_state = run.state
        self.stopped = threading.Event()
        self.recent = deque(maxlen=RECENT)
        self.count = 0
        self.average = 0.0

    def add(self, utilization, memory):
        self.recent.append(utilization)
        self.count += 1
        self.average += (utilization - self.average) / self.count
        self.run_state["gpu"] = {
            "utilization": round(sum(self.recent) / len(self.recent)),
            "average": round(self.average),
            "memoryBytes": memory,
        }

    def run(self):
        while True:
            try:
                sample = parse(subprocess.run(COMMAND, capture_output=True, text=True, timeout=INTERVAL).stdout)
            except (OSError, subprocess.SubprocessError):
                sample = None
            if self.stopped.is_set():
                return
            if sample:
                self.add(*sample)
            if self.stopped.wait(INTERVAL):
                return

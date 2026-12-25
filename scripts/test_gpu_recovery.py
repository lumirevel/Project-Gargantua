#!/usr/bin/env python3
"""A render must survive lost GPU work and give the same bytes.

usage: BH_DERIVED_DATA_PATH=DIR BH_MRI_V2_LIBRARY=FILE test_gpu_recovery.py [--parent DIR]

Breaks small renders on purpose (simulated hang, discard and blocked queue; real
kill; damaged file) and compares image and linear light with an undisturbed one.
--parent: derived data of an older build that must give the same bytes too.
Takes about five minutes; nothing else should use the GPU.
"""
import json, os, re, signal, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BINARY = "Build/Products/Release/Blackhole"
NEW = os.path.join(os.environ["BH_DERIVED_DATA_PATH"], BINARY)
PARENT = os.path.join(sys.argv[sys.argv.index("--parent") + 1], BINARY) if "--parent" in sys.argv else None
OUT = tempfile.mkdtemp(prefix="gpu_recovery_")
THICK = ["--scene", "scenes/thick_disk_1080p.json", "--width", "512", "--height", "288", "--downsample", "1", "--hdr-intermediate"]
failures = []


class Run:
    def __init__(self, name, args, binary=NEW, faults="", kill_at=0, events=False, **env):
        self.png, self.hdr = f"{OUT}/{name}.png", f"{OUT}/{name}.hdr"
        self.journal = self.hdr + ".tiles.jsonl"
        env = {**os.environ, "BH_PROJECT_ROOT": ROOT, "BH_RENDER_MONITOR": "0", "BH_TEST_GPU_FAULTS": faults, **env}
        read = write = None
        if events:
            read, write = os.pipe()
            os.set_blocking(read, False)
            env["BH_RENDER_EVENT_FD"] = str(write)
        start = time.time()
        with open(f"{OUT}/{name}.log", "w+") as log:
            job = subprocess.Popen([binary, *args, "--hdr-out", self.hdr, "--output", f"{OUT}/{name}.bin", "--image-out", self.png],
                                   cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, pass_fds=[write] if events else [])
            if events:
                os.close(write)
            raw = b""
            while job.poll() is None:
                if events:
                    try:
                        raw += os.read(read, 1 << 16)
                    except BlockingIOError:
                        pass
                if kill_at and self.tiles() >= kill_at:
                    job.send_signal(signal.SIGKILL)
                    kill_at = 0
                time.sleep(0.02)
            if events:
                try:
                    raw += os.read(read, 1 << 20)
                except BlockingIOError:
                    pass
            log.seek(0)
            self.log = log.read()
        self.events = [json.loads(line) for line in raw.splitlines()]
        self.rc, self.seconds = job.returncode, time.time() - start

    def tiles(self):
        try:
            with open(self.journal, "rb") as f:
                return f.read().count(b"\n") - 1
        except OSError:
            return 0

    def data(self):
        out = []
        for path in (self.png, self.hdr):
            if not os.path.exists(path):
                return None
            with open(path, "rb") as f:
                out.append(f.read())
        return out


def check(what, ok, run, note=""):
    print(f"{'ok  ' if ok else 'FAIL'} {run.seconds:5.1f}s  {what} {note}", flush=True)
    if not ok:
        failures.append(what)
        print("".join("        " + line + "\n" for line in run.log.splitlines()[-6:] if "ETA_PROGRESS" not in line))


clean = Run("clean", THICK)
want = clean.data()
check("undisturbed render", clean.rc == 0 and want is not None and not os.path.exists(clean.journal), clean)
if PARENT:
    r = Run("parent", THICK, PARENT)
    check("same bytes as the parent build", r.data() == want, r, f"(new {clean.seconds:.1f}s)")

r = Run("tiles", THICK, faults="hang@9,victim@3,ui@14,hang@20,victim@20")
check("hung and discarded tiles are traced again", r.rc == 0 and r.data() == want and r.log.count("hung the GPU") == 2
      and r.log.count("discarded by GPU recovery") == 3 and "starting the renderer again" not in r.log, r)
r = Run("compose", THICK, faults="hang@mode-table,victim@exposure-histogram,victim@exposure-solve,ui@lens,hang@camera,victim@band")
check("lost compose work is computed again", r.rc == 0 and r.data() == want, r, f"({r.log.count('computing it again')} steps)")
r = Run("blocked", THICK, faults="blocked@17", events=True)
numbers = [e["sequence"] for e in r.events]
check("blocked queue: the renderer starts itself again and continues", r.rc == 0 and r.data() == want
      and r.log.count("starting the renderer again") == 1 and "trace continues" in r.log and not os.path.exists(r.journal), r)
check("the monitor sees one continuous render", numbers == sorted(set(numbers)) and any(e["event"] == "batch.completed" for e in r.events), r,
      f"({len(numbers)} events)")
r = Run("always", THICK, faults="always-hang@17")
check("a tile that always hangs ends the render", r.rc == 3 and r.log.count("starting the renderer again") <= 2, r)
r = Run("off", THICK, faults="blocked@17", BH_RENDER_RESUME="0")
check("BH_RENDER_RESUME=0 stops at the first loss", r.rc == 3 and "starting the renderer again" not in r.log, r)

r = Run("killed", THICK, kill_at=20)
done = r.tiles()
half = r.rc == -signal.SIGKILL and done >= 20
r = Run("killed", THICK)
said = re.search(r"trace continues: (\d+) of", r.log)
check("killed render continues", half and r.rc == 0 and r.data() == want and said and int(said[1]) >= 19, r, said[0] if said else "")
r = Run("damaged", THICK, kill_at=20)
with open(r.hdr, "r+b") as f:
    f.seek(512 * 16 * 10 + 64)
    f.write(b"\x01" * 4096)
with open(r.journal, "ab") as f:
    f.write(b'{"tile":3')
before = r.tiles()
r = Run("damaged", THICK)
said = re.search(r"trace continues: (\d+) of", r.log)
check("damaged tiles are traced again", r.rc == 0 and r.data() == want and said and int(said[1]) < before, r, said[0] if said else "")
r = Run("changed", THICK, kill_at=20)
r = Run("changed", THICK + ["--disk-time", "123"])
check("a different render does not continue the old one", r.rc == 0 and "trace continues" not in r.log and r.data() != want, r)

if PARENT:
    for name, args in (("adaptive", ["--adaptive-ssaa", "0.3", "--downsample", "2"] + THICK),
                       ("thin", ["--scene", "scenes/w13_hero_1080p.json", "--width", "512", "--height", "288", "--downsample", "1"])):
        a, b = Run(name + "_new", args), Run(name + "_parent", args, PARENT)
        x, y = (open(q.png, "rb").read() if q.rc == 0 else q.rc for q in (a, b))
        check(f"{name}: same image as the parent build", isinstance(x, bytes) and x == y, a, f"(parent {b.seconds:.1f}s)")
    # Video frames of the thick disk; the new build also loses two tiles.
    for name, extra in (("sweep", []), ("adaptive_sweep", ["--adaptive-ssaa", "0.3", "--downsample", "2"])):
        frames = []
        for binary, faults in ((NEW, "hang@5,victim@9"), (PARENT, "")):
            d = f"{OUT}/{name}_{len(frames)}"
            os.makedirs(d)
            r = Run(f"{name}_{len(frames)}", extra + ["--exposure-mode", "fixed", "--exposure", "1e-7", "--disk-time-sweep", "500:500.0476:0.0476",
                    "--disk-time-sweep-batch", "2", "--disk-time-sweep-dir", d] + THICK, binary, faults)
            frames.append([open(f"{d}/f{i:03d}.png", "rb").read() if os.path.exists(f"{d}/f{i:03d}.png") else i for i in (0, 1)])
        check(f"{name}: same video frames as the parent build", frames[0] == frames[1] and isinstance(frames[0][1], bytes), r)
print("FAILED: " + ", ".join(failures) if failures else f"all passed; files in {OUT}")
sys.exit(bool(failures))

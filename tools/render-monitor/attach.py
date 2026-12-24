#!/usr/bin/env python3
"""Run a render script so that the monitor shows it: attach.py COMMAND [ARG ...]

The command behaves as if it had been started directly, with the same output,
signals and exit status. If the monitor's part cannot start, it runs without it."""

import os
import sys


def main():
    command = sys.argv[1:]
    try:
        import launch
        return launch.attach(command)
    except Exception as exc:  # whatever is wrong with the monitor, the render must run
        print(f"note: the render monitor could not start ({exc}); rendering without it", file=sys.stderr, flush=True)
        os.environ["BH_RENDER_MONITOR"] = "0"
        os.execvp(command[0], command)


if __name__ == "__main__":
    sys.exit(main())

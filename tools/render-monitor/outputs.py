"""Which files a render command writes, read from its options."""

import os
from pathlib import Path


PIPELINE_IMAGE_FLAGS = ("--image-out", "--png-out", "--py-output", "--output")


def outputs(command, cwd):
    """The final image or video of run_pipeline.sh or run_scene.sh; empty when unsure."""
    for index, argument in enumerate(command):
        script = cwd / argument
        options = command[index + 1:]
        if script.name == "run_pipeline.sh":
            return [cwd / pipeline_image(script, options)]
        if script.name == "run_scene.sh":
            root = script.resolve().parents[2]  # the script renders from there
            return [root / path for path in scene_outputs(options)]
    return []


def render_root(command, cwd):
    """The folder the renderer's relative paths start from."""
    for argument in command:
        if Path(argument).name == "run_scene.sh":
            return (cwd / argument).resolve().parents[2]
    return cwd


def frame_folder(command, cwd):
    """Where a sweep writes its numbered frames, None for other renders."""
    folder = values(command, "--disk-time-sweep-dir")
    return render_root(command, cwd) / folder[0] if folder else None


def first_image(command, cwd):
    """The image a sweep writes besides its video."""
    images = [path for path in values(command, "--image-out", "--output") if not path.endswith(".bin")]
    return render_root(command, cwd) / images[0] if images else None


def title(command, files):
    """What to call a render: its file, or the folder of its frames."""
    folder = values(command, "--disk-time-sweep-dir")
    return files[0].name if files else folder and Path(folder[0]).name or "렌더"


def values(options, *flags):
    """Every value given to one of the flags, in order."""
    return [value for flag, value in zip(options, options[1:]) if flag in flags]


def pipeline_image(script, options):
    # The last one counts, and --output with a .bin name is the ray data.
    images = [path for path in values(options, *PIPELINE_IMAGE_FLAGS) if not path.endswith(".bin")]
    if images:
        return images[-1]
    return os.environ.get("BH_IMAGE_OUT") or script.resolve().parents[1] / "blackhole_gpu.png"


def scene_outputs(options):
    renderer = options[options.index("--") + 1:] if "--" in options else []
    videos = values(renderer, "--video-out")
    if videos:
        return videos[:1]  # the renderer reads the first one
    if any(option.startswith("--disk-time-sweep") for option in renderer):
        return []  # numbered frames
    return values(renderer, "--image-out")[:1]

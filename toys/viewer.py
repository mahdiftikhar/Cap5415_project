"""Launch the robosuite demo or displacement viewer."""

import argparse
import os
import runpy
import shutil
import sys
import sysconfig
from pathlib import Path


# Opens the chosen viewer
def main() -> None:
    """Launch the selected viewer with uv's Python library directory available."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--displace",
        action="store_true",
        help="View the object displacement experiment",
    )
    camera_mode = parser.add_mutually_exclusive_group()
    camera_mode.add_argument(
        "--egocentric",
        action="store_true",
        help="Use the Panda wrist camera with --displace",
    )
    camera_mode.add_argument(
        "--side-by-side",
        action="store_true",
        help="Show external and wrist views together with --displace",
    )
    arguments = parser.parse_args()
    if arguments.egocentric and not arguments.displace:
        parser.error("--egocentric requires --displace")
    if arguments.side_by_side and not arguments.displace:
        parser.error("--side-by-side requires --displace")
    if arguments.side_by_side:
        # GLFW creates the visible window on Python's main thread on macOS.
        script = Path(__file__).with_name("displace_object.py").resolve()
        sys.argv = [str(script), "--interactive", "--side-by-side"]
        runpy.run_path(str(script), run_name="__main__")
        return
    if sys.platform != "darwin":
        run_here(displace=arguments.displace, egocentric=arguments.egocentric)
        return
    mjpython_path = shutil.which("mjpython")
    if mjpython_path is None:
        raise FileNotFoundError("mjpython not found; run uv sync --locked first")

    library_directory = sysconfig.get_config_var("LIBDIR")
    if not library_directory:
        raise RuntimeError("Python's library directory (LIBDIR) is unavailable")

    # uv's standalone Python needs its library directory when mjpython loads it.
    fallback_paths = [library_directory]
    existing_paths = os.environ.get("DYLD_FALLBACK_LIBRARY_PATH")
    if existing_paths:
        fallback_paths.append(existing_paths)
    os.environ["DYLD_FALLBACK_LIBRARY_PATH"] = os.pathsep.join(fallback_paths)

    sys.argv = ["mjpython", "-m", "robosuite.demos.demo_random_action"]
    if arguments.displace:
        # Native offscreen CGL can coexist with the macOS viewer UI thread.
        os.environ["MUJOCO_GL"] = "cgl"
        script = Path(__file__).with_name("displace_object.py").resolve()
        sys.argv = ["mjpython", str(script), "--interactive"]
        if arguments.egocentric:
            sys.argv.append("--egocentric")
    runpy.run_path(mjpython_path, run_name="__main__")


# Runs the viewer on Windows
def run_here(*, displace: bool, egocentric: bool) -> None:
    if not displace:
        sys.argv = ["demo_random_action"]
        runpy.run_module(
            "robosuite.demos.demo_random_action", run_name="__main__", alter_sys=True
        )
        return
    script = Path(__file__).with_name("displace_object.py").resolve()
    sys.argv = [str(script), "--interactive"]
    if egocentric:
        sys.argv.append("--egocentric")
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()

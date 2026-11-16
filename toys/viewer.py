"""Launch robosuite's unmodified demo using mjpython and uv's Python library."""

import os
import runpy
import shutil
import sys
import sysconfig


def main() -> None:
    """Hand off to the official interactive demo; use Ctrl+C to stop it."""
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
    runpy.run_path(mjpython_path, run_name="__main__")


if __name__ == "__main__":
    main()

"""Camera-only observations and optional disk cache/video, separate from episodes."""

import json
import math
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from object_restore.episodes.schema import Camera, canonical_json


# Stores the camera settings
@dataclass(frozen=True)
class Calibration:
    width: int
    height: int
    intrinsic_matrix: list[list[float]]
    camera_to_world: list[list[float]]
    convention: str = "top_left_pixels; camera_x_right_y_down_z_forward; world_xyz_m"
    depth_convention: str = "optical_axis_z_m"


# Stores one camera picture
@dataclass(frozen=True)
class Observation:
    timestamp_s: float
    rgb: np.ndarray
    depth_m: np.ndarray | None = None


# Gets the camera settings
def calibration_from_camera(
    sim, camera: Camera, *, camera_name: str | None = None
) -> Calibration:
    """Read only camera calibration, with the OpenGL-to-optical-axis conversion."""
    camera_id = sim.model.camera_name2id(camera_name or camera.name)
    fovy_deg = float(sim.model.cam_fovy[camera_id])
    focal = 0.5 * camera.height / math.tan(math.radians(fovy_deg) / 2)
    intrinsic = [[focal, 0, camera.width / 2], [0, focal, camera.height / 2], [0, 0, 1]]
    transform = np.eye(4)
    transform[:3, :3] = sim.data.cam_xmat[camera_id].reshape(3, 3) @ np.diag(
        [1, -1, -1]
    )
    transform[:3, 3] = sim.data.cam_xpos[camera_id]
    return Calibration(camera.width, camera.height, intrinsic, transform.tolist())


# Takes a camera picture
def capture(
    sim,
    camera: Camera,
    timestamp_s: float,
    *,
    depth=False,
    camera_name: str | None = None,
) -> Observation:
    """Read camera pixels only; do not query object IDs, poses, or trajectories."""
    rendered = sim.render(
        width=camera.width,
        height=camera.height,
        camera_name=camera_name or camera.name,
        depth=depth,
    )
    depth_m = None
    if depth:
        rgb, buffer = rendered
        if not np.isfinite(buffer).all() or np.any(buffer < 0) or np.any(buffer > 1):
            raise RuntimeError("Camera produced invalid normalized depth")
        near = sim.model.vis.map.znear * sim.model.stat.extent
        far = sim.model.vis.map.zfar * sim.model.stat.extent
        depth_m = (near / (1 - buffer * (1 - near / far)))[::-1].copy()
        if not np.isfinite(depth_m).all() or np.any(depth_m <= 0):
            raise RuntimeError("Camera produced invalid depth")
    else:
        rgb = rendered
    rgb = rgb[::-1].copy()
    if (
        rgb.shape != (camera.height, camera.width, 3)
        or rgb.dtype != np.uint8
        or rgb.std() <= 1
    ):
        raise RuntimeError("Camera produced invalid or blank RGB")
    return Observation(timestamp_s, rgb, depth_m)


# Prepares the folder for pictures
def prepare_observation_directory(output: Path, *, overwrite: bool) -> None:
    """Replace only capture artifacts; preserve nested captures and unrelated files."""
    if not overwrite or not output.exists():
        output.mkdir(parents=True, exist_ok=False)
        return
    if output.is_symlink() or not output.is_dir():
        raise ValueError(
            "Observation output must be a directory, not a file or symlink"
        )

    entries = list(output.iterdir())
    marker = output / "INCOMPLETE"
    is_capture = (output / "observations.json").is_file() or (
        marker.is_file() and marker.read_text() == "Observation capture in progress\n"
    )
    if (output / "manifest.json").exists() or any(output.glob("episode_*.json")):
        raise ValueError(
            "Cannot overwrite a canonical dataset as an observation capture"
        )
    if entries and not is_capture:
        raise ValueError("Existing output is not an observation capture directory")

    artifacts = [
        path
        for path in entries
        if path.name in {"observations.json", "INCOMPLETE", "video.mp4", "ffmpeg.log"}
        or re.fullmatch(r"frame_\d{5,}(?:\.png|_depth_m\.npy)", path.name)
    ]
    if any(path.is_symlink() or not path.is_file() for path in artifacts):
        raise ValueError(
            "Capture artifact must be a regular file; refusing replacement"
        )

    # Mark the old cache unusable before removing any frames, including on failure.
    marker.write_text("Observation capture in progress\n")
    for path in artifacts:
        if path.name != "INCOMPLETE":
            path.unlink()


# Saves pictures and video
class ObservationWriter:
    """Stream frames and optional MP4, with explicit replacement of prior captures.

    A failed run retains INCOMPLETE; no cache is considered finalized until close.
    The cache contains pixels, timestamps, and calibration, without ground truth.
    """

    # Sets up the picture saver
    def __init__(
        self,
        output: Path,
        camera: Camera,
        rate_hz: float,
        *,
        depth=False,
        video=True,
        egocentric: bool = False,
        overwrite: bool = False,
    ):
        self.output = output
        self.camera = camera
        self.overwrite = overwrite
        self.egocentric = egocentric
        self.camera_name = "robot0_eye_in_hand" if egocentric else camera.name
        self.rate_hz = rate_hz
        self.depth = depth
        self.video = video
        self.frames: list[dict] = []
        self.calibration: Calibration | None = None
        self.process: subprocess.Popen | None = None
        self.error_stream = None

    # Starts saving pictures
    def __enter__(self):
        if not math.isfinite(self.rate_hz) or self.rate_hz <= 0:
            raise ValueError("Frame rate must be positive and finite")
        executable = shutil.which("ffmpeg") if self.video else None
        if self.video and executable is None:
            raise FileNotFoundError(
                "MP4 encoding requires ffmpeg on PATH; use --no-video for frames only"
            )
        if self.video and (self.camera.width % 2 or self.camera.height % 2):
            raise ValueError("MP4 yuv420p requires even camera dimensions")
        prepare_observation_directory(self.output, overwrite=self.overwrite)
        (self.output / "INCOMPLETE").write_text("Observation capture in progress\n")
        if executable:
            self.error_stream = (self.output / "ffmpeg.log").open("w")
            try:
                self.process = subprocess.Popen(
                    [
                        executable,
                        "-nostdin",
                        "-v",
                        "error",
                        "-n",
                        "-f",
                        "rawvideo",
                        "-pix_fmt",
                        "rgb24",
                        "-s",
                        f"{self.camera.width}x{self.camera.height}",
                        "-r",
                        str(self.rate_hz),
                        "-i",
                        "pipe:0",
                        "-an",
                        "-c:v",
                        "libx264",
                        "-pix_fmt",
                        "yuv420p",
                        str(self.output / "video.mp4"),
                    ],
                    stdin=subprocess.PIPE,
                    stderr=self.error_stream,
                )
            except OSError:
                self.error_stream.close()
                raise
        return self

    # Saves one picture
    def record(self, env, timestamp_s: float) -> None:
        if self.calibration is None:
            if self.egocentric:
                # Preserve the built-in wrist mount; widen its lens as in the toy.
                camera_id = env.sim.model.camera_name2id(self.camera_name)
                env.sim.model.cam_fovy[camera_id] = 100
            self.calibration = calibration_from_camera(
                env.sim, self.camera, camera_name=self.camera_name
            )
        observation = capture(
            env.sim,
            self.camera,
            timestamp_s,
            depth=self.depth,
            camera_name=self.camera_name,
        )
        filename = f"frame_{len(self.frames):05d}"
        Image.fromarray(observation.rgb).save(self.output / f"{filename}.png")
        if observation.depth_m is not None:
            np.save(
                self.output / f"{filename}_depth_m.npy",
                observation.depth_m,
                allow_pickle=False,
            )
        self.frames.append(
            {
                "timestamp_s": timestamp_s,
                "rgb": f"{filename}.png",
                "depth_m": f"{filename}_depth_m.npy" if self.depth else None,
            }
        )
        if self.process is not None:
            assert self.process.stdin is not None, (
                "Encoder started without a frame pipe"
            )
            self.process.stdin.write(observation.rgb.tobytes())

    # Finishes saving pictures
    def __exit__(self, exc_type, exc_value, traceback):
        code = 0
        try:
            if self.process is not None:
                assert self.process.stdin is not None, "Encoder lost its frame pipe"
                self.process.stdin.close()
                code = self.process.wait(timeout=30)
        finally:
            if self.process is not None and self.process.poll() is None:
                self.process.kill()
                self.process.wait()
            if self.error_stream is not None:
                self.error_stream.close()
        if exc_type is not None:
            return False
        if code:
            raise RuntimeError(
                f"Video encoder exited {code}; see {self.output / 'ffmpeg.log'}"
            )
        if not self.frames or self.calibration is None:
            raise RuntimeError("Observation replay produced no frames")
        (self.output / "observations.json").write_text(
            canonical_json(
                {
                    "schema_version": 1,
                    "rate_hz": self.rate_hz,
                    "camera_name": self.camera_name,
                    "video_timing": "constant frame rate; exact simulator times in frames",
                    "calibration": asdict(self.calibration),
                    "frames": self.frames,
                }
            )
        )
        (self.output / "INCOMPLETE").unlink()
        return False


# Loads saved pictures
def load_observations(directory: Path, *, include_depth: bool = True):
    """Return calibration and a lazy sequence of observations."""
    if (directory / "INCOMPLETE").exists():
        raise ValueError("Observation cache is incomplete")
    metadata = json.loads((directory / "observations.json").read_text())
    if metadata["schema_version"] != 1:
        raise ValueError("Unsupported observation cache version")
    calibration = Calibration(**metadata["calibration"])

    # Reads each picture in order
    def frames():
        previous = -1.0
        for frame in metadata["frames"]:
            timestamp = frame["timestamp_s"]
            if not math.isfinite(timestamp) or timestamp <= previous:
                raise ValueError("Observation timestamps must increase")
            previous = timestamp
            for key in ("rgb", "depth_m"):
                name = frame[key]
                if name is not None and Path(name).name != name:
                    raise ValueError(
                        "Frame filename must stay within observation directory"
                    )
            with Image.open(directory / frame["rgb"]) as image:
                rgb = np.array(image.convert("RGB"))
            depth = (
                np.load(directory / frame["depth_m"], allow_pickle=False)
                if include_depth and frame["depth_m"]
                else None
            )
            yield Observation(timestamp, rgb, depth)

    return calibration, frames()

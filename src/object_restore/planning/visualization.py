"""Record the displacement, model outputs, and planned robot return in one MP4."""

import shutil
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import IO

import cv2
import numpy as np

from object_restore.episodes.schema import Pose
from object_restore.observations.camera import Calibration, Observation, capture
from object_restore.perception.instances import DetectionBox, Instance, InstanceModel
from object_restore.planning.scene import (
    CAMERA,
    TABLE_Z_M,
    WRIST_CAMERA,
    PlanningTabletop,
)

HEADER_HEIGHT = 82
GUTTER = 8
COLORS = {
    "can": (26, 202, 249),
    "lemon": (250, 207, 70),
    "bread": (248, 133, 99),
    "cereal": (166, 125, 245),
}
GOAL = (95, 244, 158)


# Opens a video file for the test
@contextmanager
def open_trial_video(output: Path, rate_hz: int) -> Iterator["TrialVideo"]:
    """Encode to a temporary file and publish it only after a clean close."""
    if output.suffix.lower() != ".mp4":
        raise ValueError("The visualization output must have an .mp4 extension")
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Visualization already exists: {output}")
    executable = shutil.which("ffmpeg")
    if executable is None:
        raise FileNotFoundError("Perception video encoding requires ffmpeg")

    output.parent.mkdir(parents=True, exist_ok=True)
    width = CAMERA.width * 2 + GUTTER
    height = CAMERA.height + HEADER_HEIGHT
    with TemporaryDirectory(dir=output.parent) as directory:
        temporary = Path(directory) / "trial.mp4"
        command = [
            executable,
            "-nostdin",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pixel_format",
            "rgb24",
            "-video_size",
            f"{width}x{height}",
            "-framerate",
            str(rate_hz),
            "-i",
            "pipe:0",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(temporary),
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
            assert encoder.stdin is not None, "Encoder requires a frame input pipe"
            try:
                yield TrialVideo(encoder.stdin, rate_hz)
                encoder.stdin.close()
                if encoder.wait(timeout=30):
                    raise RuntimeError("ffmpeg could not encode the perception video")
            finally:
                if encoder.poll() is None:
                    encoder.kill()
                    encoder.wait()

        output.hardlink_to(temporary)


# Creates the test video
class TrialVideo:
    """Presentation of the exact frames and inference outputs used in the trial."""

    # Sets up the test video
    def __init__(self, stream: IO[bytes], rate_hz: int):
        self.stream = stream
        self.rate_hz = rate_hz
        self.boxes: dict[str, np.ndarray] = {}
        self.masks: dict[str, np.ndarray] = {}

    # Finds objects and saves drawings
    def observe(
        self,
        model: InstanceModel,
        frame: Observation,
        calibration: Calibration,
        categories: set[str],
        stage: str,
    ) -> list[Instance]:
        # Saves the box and shape drawings
        def record(boxes: list[DetectionBox], masks: np.ndarray) -> None:
            self.boxes[stage] = _box_overlay(frame.rgb, boxes)
            self.masks[stage] = _mask_overlay(
                frame.rgb, [(box.category, mask) for box, mask in zip(boxes, masks)]
            )

        return model.observe(
            frame, calibration, TABLE_Z_M, categories, on_predictions=record
        )

    # Shows the object being moved
    def displacement(
        self,
        env: PlanningTabletop,
        reference_wrist_rgb: np.ndarray,
        reference: dict[str, Pose],
        destination: Pose,
        moved: str,
    ) -> None:
        """Illustrate the displaced scene's setup before the physical trial reset."""
        external = capture(env.sim, CAMERA, 0).rgb
        self._write(
            external,
            reference_wrist_rgb,
            "Reference scene",
            "External camera",
            "Panda wrist camera",
            seconds=0.7,
        )
        start = reference[moved]
        payload = next(obj for obj in env.objects if obj.name == moved)
        obstacles = [obj for obj in env.objects if obj.name != moved]
        start_xyz = np.asarray(start.position)
        end_xyz = np.array([*destination.position[:2], start.position[2]])
        route = displacement_route(
            start_xyz,
            end_xyz,
            np.array([reference[obj.name].position[:2] for obj in obstacles]),
            np.array([obj.horizontal_radius for obj in obstacles]),
            payload.horizontal_radius,
        )
        if route is None:
            # When tabletop clearance is too tight, depict the object moving over
            # the other items to avoid intersecting their geometry.
            top_z = max(
                reference[obj.name].position[2] + obj.top_offset[2] for obj in obstacles
            )
            height = top_z - payload.bottom_offset[2] + 0.015
            route = np.array(
                [
                    start_xyz,
                    [*start_xyz[:2], height],
                    [*end_xyz[:2], height],
                    end_xyz,
                ]
            )

        distance = np.r_[0, np.cumsum(np.linalg.norm(np.diff(route, axis=0), axis=1))]
        joints = env.robot_configuration()
        poses = reference.copy()
        for sample in np.linspace(0, distance[-1], round(2.4 * self.rate_hz) + 1)[1:]:
            position = [float(np.interp(sample, distance, axis)) for axis in route.T]
            poses[moved] = replace(start, position=position)
            env.apply_poses(poses, joints)
            external = capture(env.sim, CAMERA, 0).rgb
            wrist = capture(env.sim, CAMERA, 0, camera_name=WRIST_CAMERA).rgb
            self._write(
                external,
                wrist,
                "Simulated object displacement",
                "External camera",
                "Panda wrist camera",
            )

    # Shows the found objects
    def show_perception(self) -> None:
        for name, panels in (
            ("Grounding DINO · detector boxes and scores", self.boxes),
            ("SAM 2 · raw masks from detector boxes", self.masks),
        ):
            self._write(
                panels["reference"],
                panels["displaced"],
                name,
                "Reference wrist frame",
                "Displaced wrist frame",
                seconds=1.65,
            )

    # Shows matched objects between looks
    def show_match(
        self,
        frame: Observation,
        instances: list[Instance],
        original: Instance,
        target: Instance,
        calibration: Calibration,
    ) -> None:
        panel = _mask_overlay(
            frame.rgb, [(item.category, item.mask) for item in instances]
        )
        here = _project(calibration, target.center_m)
        goal = _project(calibration, original.center_m)
        cv2.arrowedLine(panel, here, goal, GOAL, 2, cv2.LINE_AA, tipLength=0.10)
        _marker(panel, here, "Detected pickup", COLORS[target.category])
        _marker(panel, goal, "Original location", GOAL)
        self._write(
            frame.rgb,
            panel,
            f"RGB-D association · selected {target.category}",
            "Displaced wrist frame",
            "Matched target and return goal",
            seconds=1.8,
        )

    # Adds one robot picture to the video
    def robot_frame(
        self, env: PlanningTabletop, timestamp_s: float, phase: str
    ) -> None:
        external = capture(env.sim, CAMERA, timestamp_s).rgb
        wrist = capture(env.sim, CAMERA, timestamp_s, camera_name=WRIST_CAMERA).rgb
        self._write(
            external,
            wrist,
            f"Panda return · {phase}",
            "External camera",
            "Panda wrist camera",
        )

    # Adds the final result to the video
    def finish(
        self, rgb: np.ndarray, failure: str | None, vision_error_m: float | None
    ) -> None:
        if failure is not None:
            title = f"Trial stopped · {failure}"
        else:
            assert vision_error_m is not None, "Successful trials have a camera error"
            title = f"Return verified · camera error {1000 * vision_error_m:.1f} mm"
        has_final_masks = "returned" in self.masks
        panel = self.masks["returned"] if has_final_masks else self.masks["displaced"]
        self._write(
            rgb,
            panel,
            title,
            "External camera",
            "SAM 2 · fresh wrist frame"
            if has_final_masks
            else "SAM 2 · displaced wrist frame",
            seconds=2,
        )

    # Puts two pictures side by side
    def _write(
        self,
        left: np.ndarray,
        right: np.ndarray,
        title: str,
        left_label: str,
        right_label: str,
        *,
        seconds: float | None = None,
    ) -> None:
        width = CAMERA.width
        canvas = np.full(
            (CAMERA.height + HEADER_HEIGHT, width * 2 + GUTTER, 3), 19, np.uint8
        )
        canvas[HEADER_HEIGHT:, :width] = left
        canvas[HEADER_HEIGHT:, width + GUTTER :] = right
        _text(canvas, title, (18, 33), 0.8, (247, 250, 255))
        cv2.line(canvas, (18, 47), (width * 2 - 10, 47), (70, 78, 90), 1)
        _text(canvas, left_label, (18, 70), 0.55, (218, 226, 239))
        _text(canvas, right_label, (width + GUTTER + 18, 70), 0.55, (218, 226, 239))
        frame = canvas.tobytes()
        for _ in range(1 if seconds is None else round(seconds * self.rate_hz)):
            self.stream.write(frame)


# Finds a clear route for moving objects
def displacement_route(
    start: np.ndarray,
    end: np.ndarray,
    obstacle_centers_xy: np.ndarray,
    obstacle_radii_m: np.ndarray,
    payload_radius_m: float,
) -> np.ndarray | None:
    """Find a clear tabletop route for the simulated disturbance shown in the video."""

    # Checks a route avoids other objects
    def clear(a, b):
        delta = b[:2] - a[:2]
        fraction = np.clip(
            (obstacle_centers_xy - a[:2]) @ delta / max(delta @ delta, 1e-12), 0, 1
        )
        nearest = a[:2] + fraction[:, None] * delta
        distance = np.linalg.norm(obstacle_centers_xy - nearest, axis=1)
        return np.all(distance > obstacle_radii_m + payload_radius_m + 0.008)

    if clear(start, end):
        return np.array([start, end])

    delta = end - start
    length = np.linalg.norm(delta[:2])
    if length == 0:
        return None
    normal = np.array([-delta[1], delta[0], 0]) / length
    midpoint = (start + end) / 2
    for offset in np.arange(0.05, 0.31, 0.02):
        for sign in (1, -1):
            waypoint = midpoint + sign * offset * normal
            if np.all(np.abs(waypoint[:2]) + payload_radius_m < 0.4) and (
                clear(start, waypoint) and clear(waypoint, end)
            ):
                return np.array([start, waypoint, end])
    return None


# Draws boxes on a picture
def _box_overlay(rgb: np.ndarray, boxes: list[DetectionBox]) -> np.ndarray:
    panel = rgb.copy()
    for box in reversed(boxes):
        x1, y1, x2, y2 = (round(value) for value in box.xyxy)
        color = COLORS[box.category]
        cv2.rectangle(panel, (x1, y1), (x2, y2), color, 2, cv2.LINE_AA)
        _text(
            panel,
            f"{box.category} {box.score:.2f}",
            (max(5, x1), max(16, y1 - 5)),
            0.48,
            color,
        )
    return panel


# Draws object shapes on a picture
def _mask_overlay(rgb: np.ndarray, masks: list[tuple[str, np.ndarray]]) -> np.ndarray:
    panel = rgb.copy()
    for category, mask in reversed(masks):
        visible = np.asarray(mask, dtype=bool)
        color = COLORS[category]
        panel[visible] = 0.57 * panel[visible] + 0.43 * np.asarray(color)
        contours, _ = cv2.findContours(
            visible.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        cv2.drawContours(panel, contours, -1, color, 2, cv2.LINE_AA)
    return panel


# Turns a table spot into a picture spot
def _project(calibration: Calibration, world_m: np.ndarray) -> tuple[int, int]:
    transform = np.asarray(calibration.camera_to_world)
    camera_m = transform[:3, :3].T @ (world_m - transform[:3, 3])
    pixel = np.asarray(calibration.intrinsic_matrix) @ camera_m
    return round(pixel[0] / pixel[2]), round(pixel[1] / pixel[2])


# Draws a labeled marker
def _marker(
    panel: np.ndarray, point: tuple[int, int], label: str, color: tuple[int, int, int]
) -> None:
    cv2.drawMarker(panel, point, color, cv2.MARKER_CROSS, 18, 2, cv2.LINE_AA)
    _text(panel, label, (point[0] + 10, point[1] + 19), 0.47, color)


# Writes text on a picture
def _text(
    panel: np.ndarray,
    text: str,
    point: tuple[int, int],
    scale: float,
    color: tuple[int, int, int],
) -> None:
    # OpenCV's built-in glyphs are ASCII.
    text = text.replace("·", "|")
    cv2.putText(
        panel,
        text,
        point,
        cv2.FONT_HERSHEY_SIMPLEX,
        scale,
        (13, 18, 26),
        3,
        cv2.LINE_AA,
    )
    cv2.putText(
        panel, text, point, cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA
    )

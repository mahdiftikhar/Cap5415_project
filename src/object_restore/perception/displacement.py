"""Estimate the largest tabletop displacement from tracked RGB-D observations."""

import math
from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path

import numpy as np

from object_restore.episodes.schema import canonical_json
from object_restore.observations.camera import (
    Calibration,
    Observation,
    load_observations,
)
from object_restore.perception.base import Prediction
from object_restore.perception.tracking import (
    ColorTracker,
    InstanceTracker,
    detect_box_instances,
    detect_boxes,
)

CUBE_HALF_HEIGHT_M = 0.025
TOP_FACE_BAND_M = 0.002
ENDPOINT_FRACTION = 0.20
STILL_M = 0.01
MAX_TRACK_STEP_M = 0.05


# Instance IDs belong to one recording. Keep the color in the label.
def _track_label(tracking: str, track_id: int, color: str) -> str:
    if tracking == "instance":
        return f"{color}_track_{track_id}"
    return f"{color}_box"


# Guesses movement from start and end
class RgbdDisplacementPredictor:
    """Compare 3D cube centers near the start and end of an episode."""

    # Set the tracking mode for the endpoint snapshots.
    def __init__(self, *, tracking: str = "color") -> None:
        self.tracking = tracking

    # Guesses which object moved and where
    def predict(
        self,
        episode_id: str,
        observations: Iterable[Observation],
        calibration: Calibration,
    ) -> Prediction:
        positions, first_timestamp_s, last_timestamp_s = collect_tracks(
            episode_id, observations, calibration, tracking=self.tracking
        )
        assert last_timestamp_s is not None, "A first observation implies a last one"
        window_s = ENDPOINT_FRACTION * (last_timestamp_s - first_timestamp_s)
        start_cutoff_s = first_timestamp_s + window_s
        end_cutoff_s = last_timestamp_s - window_s
        candidates = []
        for (track_id, color), samples in positions.items():
            start = [center for t, center in samples if t <= start_cutoff_s]
            end = [center for t, center in samples if t >= end_cutoff_s]
            if not start or not end:
                continue

            original = np.median(start, axis=0)
            final = np.median(end, axis=0)
            displacement_m = float(np.linalg.norm(final[:2] - original[:2]))
            label = _track_label(self.tracking, track_id, color)
            candidates.append((displacement_m, label, original, final))

        if not candidates:
            raise ValueError(
                f"{episode_id}: no tracks have usable depth at both endpoints"
            )

        _, label, original, final = max(candidates, key=lambda candidate: candidate[0])
        return Prediction(episode_id, label, original.tolist(), final.tolist())


# Uses the whole video
class ClipPredictor:
    # Set the tracking mode for the full clip.
    def __init__(self, *, tracking: str = "color") -> None:
        self.tracking = tracking

    # Predicts movement using the whole video
    def predict(
        self,
        episode_id: str,
        observations: Iterable[Observation],
        calibration: Calibration,
    ) -> Prediction:
        positions, _, _ = collect_tracks(
            episode_id, observations, calibration, tracking=self.tracking
        )
        candidates = []
        for (track_id, color), samples in positions.items():
            if len(samples) < 3:
                continue
            points = np.array([center for _, center in samples])
            start = still_part(points)
            end = still_part(points[::-1])
            original = np.median(start, axis=0)
            final = np.median(end, axis=0)
            moved_m = float(np.linalg.norm(final[:2] - original[:2]))
            label = _track_label(self.tracking, track_id, color)
            candidates.append((moved_m, label, original, final))
        if not candidates:
            raise ValueError(f"{episode_id}: no tracks with enough frames")
        _, label, original, final = max(candidates, key=lambda c: c[0])
        return Prediction(episode_id, label, original.tolist(), final.tolist())


# Finds the frames where the object is still
def still_part(points: np.ndarray) -> np.ndarray:
    home = np.median(points[:3], axis=0)
    near = np.linalg.norm(points[:, :2] - home[:2], axis=1) <= STILL_M
    count = len(near) if near.all() else int(np.argmin(near))
    return points[: max(count, 1)]


# Collects object positions in every frame
def collect_tracks(
    episode_id: str,
    observations: Iterable[Observation],
    calibration: Calibration,
    *,
    tracking: str = "color",
):
    if tracking not in ("color", "instance"):
        raise ValueError(f"Unknown tracking mode: {tracking}")

    # Checks the camera settings
    intrinsics = np.asarray(calibration.intrinsic_matrix, dtype=float)
    camera_to_world = np.asarray(calibration.camera_to_world, dtype=float)
    if (
        calibration.depth_convention != "optical_axis_z_m"
        or intrinsics.shape != (3, 3)
        or camera_to_world.shape != (4, 4)
        or not np.isfinite(intrinsics).all()
        or not np.isfinite(camera_to_world).all()
        or intrinsics[0, 0] <= 0
        or intrinsics[1, 1] <= 0
    ):
        raise ValueError("Expected calibrated metric optical-axis depth")

    # Follows each object through the video
    color_tracker = ColorTracker()
    instance_tracker = None
    if tracking == "instance":
        instance_tracker = InstanceTracker(max_distance_m=MAX_TRACK_STEP_M)
    shape = (calibration.height, calibration.width)
    first_timestamp_s = None
    last_timestamp_s = None
    positions: dict[tuple[int, str], list[tuple[float, np.ndarray]]] = {}
    for observation in observations:
        depth = observation.depth_m
        if (
            depth is None
            or depth.shape != shape
            or observation.rgb.shape != (*shape, 3)
        ):
            raise ValueError(f"{episode_id}: expected aligned calibrated RGB-D frames")

        timestamp_s = observation.timestamp_s
        if not math.isfinite(timestamp_s) or (
            last_timestamp_s is not None and timestamp_s <= last_timestamp_s
        ):
            raise ValueError(f"{episode_id}: observation timestamps must increase")
        if first_timestamp_s is None:
            first_timestamp_s = timestamp_s
        last_timestamp_s = timestamp_s

        if instance_tracker is None:
            tracks = color_tracker.update(detect_boxes(observation.rgb))
            centers = [
                estimate_cube_center(
                    track.detection.mask, depth, intrinsics, camera_to_world
                )
                for track in tracks
            ]
        else:
            located = []
            centers = []
            for detection in detect_box_instances(observation.rgb):
                center = estimate_cube_center(
                    detection.mask, depth, intrinsics, camera_to_world
                )
                if center is not None:
                    located.append((detection, (float(center[0]), float(center[1]))))
                    centers.append(center)
            tracks = instance_tracker.update(located)

        for track, center in zip(tracks, centers, strict=True):
            if center is None:
                continue
            key = (track.track_id, track.detection.color)
            positions.setdefault(key, []).append((timestamp_s, center))

    if first_timestamp_s is None or last_timestamp_s == first_timestamp_s:
        raise ValueError(f"{episode_id}: at least two distinct timestamps are needed")
    return positions, first_timestamp_s, last_timestamp_s


# Finds the center of an object
def estimate_cube_center(
    mask: np.ndarray,
    depth_m: np.ndarray,
    intrinsics: np.ndarray,
    camera_to_world: np.ndarray,
) -> np.ndarray | None:
    """Back-project foreground depth and estimate the center below the top face."""
    valid = mask & np.isfinite(depth_m) & (depth_m > 0)
    v, u = np.nonzero(valid)
    if len(u) < 4:
        return None

    z = depth_m[v, u]
    x = (u - intrinsics[0, 2]) * z / intrinsics[0, 0]
    y = (v - intrinsics[1, 2]) * z / intrinsics[1, 1]
    camera_points = np.column_stack((x, y, z))
    world_points = camera_points @ camera_to_world[:3, :3].T + camera_to_world[:3, 3]

    # The upward-facing surface is the highest broad band of foreground points.
    world_z = world_points[:, 2]
    top_z = np.quantile(world_z, 0.90)
    top_points = world_points[np.abs(world_z - top_z) <= TOP_FACE_BAND_M]
    if len(top_points) < 4:
        return None

    center = np.median(top_points, axis=0)
    center[2] -= CUBE_HALF_HEIGHT_M
    return center


# Saves guesses for every episode
def write_rgbd_predictions(
    observation_root: Path,
    output: Path,
    method: str = "snapshot",
    *,
    tracking: str = "color",
) -> None:
    """Write evaluator-ready predictions from episode-named observation caches."""
    episode_caches = sorted(observation_root.glob("episode_*"))
    if not episode_caches:
        raise ValueError(f"No episode_* observation caches in {observation_root}")
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Prediction file already exists: {output}")

    predictor_class = ClipPredictor if method == "clip" else RgbdDisplacementPredictor
    predictor = predictor_class(tracking=tracking)
    predictor_label = "clip" if method == "clip" else "tracks"
    predictions = []
    for cache in episode_caches:
        calibration, observations = load_observations(cache)
        predictions.append(
            asdict(predictor.predict(cache.name, observations, calibration))
        )

    payload = canonical_json(
        {
            "schema_version": 1,
            "predictor": f"rgbd_{tracking}_{predictor_label}",
            "predictions": predictions,
        }
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as stream:
        stream.write(payload)

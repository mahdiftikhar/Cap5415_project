"""Explicit generation and immutable, checksummed dataset publication."""

import hashlib
import itertools
import json
import math
import platform
import sys
import tomllib
from dataclasses import asdict, dataclass, replace
from importlib.metadata import version
from pathlib import Path

import numpy as np

from object_restore.episodes.schema import (
    CONVENTIONS,
    Episode,
    Keyframe,
    ObjectSpec,
    Pose,
    canonical_json,
)

PATHS = ("straight", "detour", "zigzag", "erratic")
RED_COUNTS = {"three-red": 3, "five-red": 5, "all-red": 6}
COLOR_PRESETS = ("distinct-colors", "two-red", *RED_COUNTS)
NEAR_BAND_M = 0.01


# Stores the dataset settings
@dataclass(frozen=True)
class GeneratorConfig:
    version: int = 1
    master_seed: int = 5415
    count: int = 10
    output: str = "outputs/datasets/dataset_001"
    initial_stationary_s: float = 1.0
    movement_s: float = 2.0
    final_stationary_s: float = 1.0
    observation_hz: int = 15
    path: str = "straight"
    near_m: float | None = None
    colors: str = "distinct-colors"

    # Checks the settings are okay
    def validate(self) -> None:
        if self.version != 1:
            raise ValueError("Unsupported generator configuration version")
        for name in ("master_seed", "count", "observation_hz"):
            value = getattr(self, name)
            if type(value) is not int or value < (0 if name == "master_seed" else 1):
                raise ValueError(f"{name} must be a valid integer")
        for seconds in (
            self.initial_stationary_s,
            self.movement_s,
            self.final_stationary_s,
        ):
            if not math.isfinite(seconds) or seconds <= 0:
                raise ValueError("All episode periods must be positive and finite")
            if not math.isclose(seconds / 0.002, round(seconds / 0.002), abs_tol=1e-8):
                raise ValueError(
                    "Episode periods must align to the 0.002 s physics timestep"
                )
        if self.observation_hz > 500:
            raise ValueError("Observation rate exceeds physics rate")
        if not self.output:
            raise ValueError("Output directory is required")
        if self.path not in PATHS:
            raise ValueError(f"path must be one of {', '.join(PATHS)}")
        if self.colors not in COLOR_PRESETS:
            raise ValueError(f"colors must be one of {', '.join(COLOR_PRESETS)}")
        if self.near_m is not None and not 0.005 <= self.near_m <= 0.1:
            raise ValueError("near_m must be between 0.005 and 0.1")

    # Loads settings from a file
    @classmethod
    def load(cls, path: Path) -> "GeneratorConfig":
        config = cls(**tomllib.loads(path.read_text()))
        config.validate()
        return config


# Gets the software versions
def software_versions() -> dict[str, str]:
    return {
        **{
            name: version(name)
            for name in ("robosuite", "mujoco", "numpy", "cap5415-project")
        },
        "python": sys.version.split()[0],
        "platform": platform.platform(),
    }


# Creates a random number for each episode
def episode_seed(master_seed: int, index: int) -> int:
    if (
        type(master_seed) is not int
        or master_seed < 0
        or type(index) is not int
        or index < 1
    ):
        raise ValueError(
            "Master seed must be nonnegative and episode index must be positive"
        )
    digest = hashlib.sha256(
        f"object_restore:v1:{master_seed}:{index}".encode()
    ).digest()
    return int.from_bytes(digest[:8], "big")


# Creates one episode with moving objects
def generate_episode(
    config: GeneratorConfig,
    index: int,
    robot_joints: dict[str, float],
    software: dict[str, str],
) -> Episode:
    config.validate()
    seed = episode_seed(config.master_seed, index)
    rng = np.random.Generator(np.random.PCG64(seed))
    path_rng = np.random.Generator(np.random.PCG64([seed, 1]))
    palette = [
        ("red_box", [0.9, 0.05, 0.05, 1]),
        ("green_box", [0.05, 0.8, 0.05, 1]),
        ("blue_box", [0.05, 0.1, 0.9, 1]),
    ]
    if config.colors == "two-red":
        red = palette[0][1]
        palette[:2] = [("red_box_1", red), ("red_box_2", red.copy())]
    red_count = RED_COUNTS.get(config.colors)
    if red_count is not None:
        red, green, blue = palette
        palette = [(f"red_box_{i + 1}", red[1].copy()) for i in range(red_count)]
        palette += {"three-red": [green, blue], "five-red": [blue], "all-red": []}[
            config.colors
        ]
    # Keep the mover in the shared red slots of the two six-cube scenes.
    mover_slots = len(palette) if red_count is None else min(red_count, 5)
    # Rejection sampling is bounded; schema validation checks the full path.
    for _ in range(2000):
        objects = []
        for index_in_scene, (label, rgba) in enumerate(palette):
            angle = float(rng.uniform(-math.pi, math.pi))
            pose = Pose(
                [
                    float(rng.uniform(-0.16, 0.22)),
                    float(rng.uniform(-0.25, 0.25)),
                    0.825,
                ],
                [math.cos(angle / 2), 0, 0, math.sin(angle / 2)],
            )
            objects.append(
                ObjectSpec(
                    object_id=f"box_{index_in_scene}",
                    observable_id=label,
                    geometry="primitive:box",
                    half_size_m=[0.025] * 3,
                    rgba=rgba,
                    density_kg_m3=500,
                    friction=[1, 0.005, 0.0001],
                    initial_pose=pose,
                    final_pose=pose,
                )
            )
        selected = int(rng.integers(mover_slots))
        moving = objects[selected]
        destination = Pose(
            [float(rng.uniform(-0.16, 0.22)), float(rng.uniform(-0.25, 0.25)), 0.825],
            moving.initial_pose.quaternion,
        )
        objects[selected] = replace(moving, final_pose=destination)
        episode = build_episode(
            config,
            index,
            seed,
            objects,
            moving,
            plan_path("straight", config, moving.initial_pose, destination, path_rng),
            robot_joints,
            software,
        )
        try:
            episode.validate()
        except ValueError:
            continue
        if config.path == "straight" and config.near_m is None:
            return episode

        # Tries different bends for the current scene
        for _ in range(100):
            trajectory = plan_path(
                config.path, config, moving.initial_pose, destination, path_rng
            )
            episode = build_episode(
                config,
                index,
                seed,
                objects,
                moving,
                trajectory,
                robot_joints,
                software,
            )
            try:
                episode.validate()
            except ValueError:
                continue
            if config.near_m is None or is_near(episode, config.near_m):
                return episode
            if config.path == "straight":
                break
    raise RuntimeError(f"Could not sample a clear trajectory for episode {index}")


# Builds one episode from the scene
def build_episode(
    config: GeneratorConfig,
    index: int,
    seed: int,
    objects: list[ObjectSpec],
    moving: ObjectSpec,
    trajectory: list[Keyframe],
    robot_joints: dict[str, float],
    software: dict[str, str],
) -> Episode:
    from object_restore.simulation.environment import DEFAULT_CAMERA, DEFAULT_SCENE

    return Episode(
        schema_version=1,
        generator_version=1,
        episode_id=f"episode_{index:04d}",
        seed=seed,
        conventions=CONVENTIONS,
        scene=DEFAULT_SCENE,
        objects=objects,
        moved_object_id=moving.object_id,
        trajectory=trajectory,
        duration_s=trajectory[-1].time_s,
        robot_joints_rad=robot_joints.copy(),
        camera=DEFAULT_CAMERA,
        software=software.copy(),
        generation_config=recorded(config),
    )


# Creates the path and timing for objects
def plan_path(
    shape: str,
    config: GeneratorConfig,
    start: Pose,
    end: Pose,
    rng: np.random.Generator,
) -> list[Keyframe]:
    begin_s = config.initial_stationary_s
    duration = begin_s + config.movement_s + config.final_stationary_s
    stop_s = begin_s + config.movement_s
    poses = [start, *make_bends(shape, start, end, rng), end]
    weights = None
    if shape == "erratic":
        begin_s *= float(rng.uniform(0.3, 1.5))
        stop_s = duration - config.final_stationary_s * float(rng.uniform(0.3, 1.5))
        poses, weights = add_stops(poses, rng)
    return [
        Keyframe(0, start),
        Keyframe(begin_s, start),
        *time_bends(poses, begin_s, stop_s - begin_s, weights),
        Keyframe(stop_s, end),
        Keyframe(duration, end),
    ]


# Creates random stops and speeds in the path of objects
def add_stops(
    poses: list[Pose], rng: np.random.Generator
) -> tuple[list[Pose], list[float]]:
    path = [poses[0]]
    weights = []
    for pose in poses[1:]:
        gap = float(np.linalg.norm(np.subtract(pose.position, path[-1].position)))
        weights.append(gap / float(rng.uniform(0.5, 2.0)))
        path.append(pose)
        if pose is not poses[-1] and rng.random() < 0.4:
            path.append(Pose(pose.position.copy(), pose.quaternion.copy()))
            weights.append(float(rng.uniform(0.04, 0.1)))
    return path, weights


# Checks if the path passes close to other objects
def is_near(episode: Episode, near_m: float) -> bool:
    return near_m < episode.closest_gap() <= near_m + NEAR_BAND_M


# Creates bends in the path of objects
def make_bends(
    shape: str, start: Pose, end: Pose, rng: np.random.Generator
) -> list[Pose]:
    a = np.array(start.position)
    b = np.array(end.position)
    side = np.array([a[1] - b[1], b[0] - a[0], 0.0])
    if shape == "straight" or not np.any(side):
        return []
    side /= np.linalg.norm(side)
    if shape == "erratic":
        count = int(rng.integers(2, 6))
        return [
            Pose(
                (a + t * (b - a) + float(rng.uniform(-0.08, 0.08)) * side).tolist(),
                start.quaternion.copy(),
            )
            for t in sorted(rng.uniform(0.1, 0.9, count))
        ]
    sign = float(rng.choice([-1, 1]))
    if shape == "detour":
        spots = [(0.5, sign * float(rng.uniform(0.05, 0.12)))]
    else:
        size = float(rng.uniform(0.03, 0.08))
        spots = [(0.25, sign * size), (0.5, -sign * size), (0.75, sign * size)]
    return [
        Pose((a + t * (b - a) + shift * side).tolist(), start.quaternion.copy())
        for t, shift in spots
    ]


# Creates time keyframes for bends in the path of objects
def time_bends(
    poses: list[Pose],
    start_s: float,
    move_s: float,
    weights: list[float] | None = None,
) -> list[Keyframe]:
    gaps = weights or [
        float(np.linalg.norm(np.subtract(b.position, a.position)))
        for a, b in itertools.pairwise(poses)
    ]
    total = sum(gaps)
    frames = []
    time_s = start_s
    for pose, gap in zip(poses[1:-1], gaps):
        time_s += move_s * gap / total
        frames.append(Keyframe(time_s, pose))
    return frames


# Saves the current episode
def recorded(config: GeneratorConfig) -> dict:
    data = asdict(config)
    if config.path == "straight":
        del data["path"]
    if config.near_m is None:
        del data["near_m"]
    # Keep the recorded settings for the default scene compatible with old episodes.
    if config.colors == "distinct-colors":
        del data["colors"]
    return data


# Creates and saves a full dataset
def generate_dataset(config: GeneratorConfig) -> Path:
    from object_restore.simulation.environment import open_environment

    config.validate()
    output = Path(config.output)
    # Exclusive directory creation rejects both finalized and interrupted attempts.
    output.mkdir(parents=True, exist_ok=False)
    marker = output / "INCOMPLETE"
    marker.write_text(
        "Generation in progress; this directory is not a finalized dataset.\n"
    )
    software = software_versions()
    bootstrap = generate_episode(config, 1, {"bootstrap": 0.0}, software)
    with open_environment(bootstrap.scene, bootstrap.objects, bootstrap.camera) as env:
        robot_joints = env.robot_configuration()

    entries = []
    for index in range(1, config.count + 1):
        episode = generate_episode(config, index, robot_joints, software)
        path = output / f"{episode.episode_id}.json"
        episode.save(path)
        entries.append(
            {
                "episode_id": episode.episode_id,
                "file": path.name,
                "seed": episode.seed,
                "sha256": checksum(path),
            }
        )
    manifest = {
        "schema_version": 1,
        "generator_version": 1,
        "config": recorded(config),
        "software": software,
        "episodes": entries,
        "replay_mode": "scripted_kinematic_poses_with_physics_steps",
    }
    with (output / "manifest.json").open("x") as stream:
        stream.write(canonical_json(manifest))
    marker.unlink()
    return output


# Creates a code to check a file
def checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# Remakes an episode and compares it
def regenerate_episode(source: Episode, output: Path) -> None:
    """Verify generation from recorded provenance, then write an exclusive copy."""
    source.validate()
    config = GeneratorConfig(**source.generation_config)
    prefix, separator, suffix = source.episode_id.rpartition("_")
    if prefix != "episode" or not separator or not suffix.isdecimal():
        raise ValueError("Cannot derive generator index from episode ID")
    regenerated = generate_episode(
        config, int(suffix), source.robot_joints_rad, source.software
    )
    if regenerated != source:
        raise ValueError("Episode does not match its recorded generator configuration")
    output.parent.mkdir(parents=True, exist_ok=True)
    regenerated.save(output)


# Loads a saved dataset and checks it
def load_dataset(directory: Path) -> list[Episode]:
    if (directory / "INCOMPLETE").exists():
        raise ValueError("Dataset generation is incomplete")
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest["schema_version"] != 1 or not manifest["episodes"]:
        raise ValueError("Unsupported or empty dataset manifest")
    episodes = []
    identities = set()
    for entry in manifest["episodes"]:
        filename = entry["file"]
        if Path(filename).name != filename or not filename.endswith(".json"):
            raise ValueError("Manifest episode must be a local JSON filename")
        path = directory / filename
        if checksum(path) != entry["sha256"]:
            raise ValueError(f"Checksum mismatch: {filename}")
        episode = Episode.load(path)
        if episode.episode_id != entry["episode_id"] or episode.seed != entry["seed"]:
            raise ValueError("Manifest identity/seed mismatch")
        if episode.episode_id in identities:
            raise ValueError("Duplicate episode in manifest")
        identities.add(episode.episode_id)
        episodes.append(episode)
    return episodes

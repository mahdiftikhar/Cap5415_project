"""Explicit generation and immutable, checksummed dataset publication."""

import hashlib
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

    @classmethod
    def load(cls, path: Path) -> "GeneratorConfig":
        config = cls(**tomllib.loads(path.read_text()))
        config.validate()
        return config


def software_versions() -> dict[str, str]:
    return {
        **{
            name: version(name)
            for name in ("robosuite", "mujoco", "numpy", "cap5415-project")
        },
        "python": sys.version.split()[0],
        "platform": platform.platform(),
    }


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


def generate_episode(
    config: GeneratorConfig,
    index: int,
    robot_joints: dict[str, float],
    software: dict[str, str],
) -> Episode:
    from object_restore.simulation.environment import DEFAULT_CAMERA, DEFAULT_SCENE

    config.validate()
    seed = episode_seed(config.master_seed, index)
    rng = np.random.Generator(np.random.PCG64(seed))
    colors = [
        ("red_box", [0.9, 0.05, 0.05, 1]),
        ("green_box", [0.05, 0.8, 0.05, 1]),
        ("blue_box", [0.05, 0.1, 0.9, 1]),
    ]
    # Rejection sampling is bounded; schema validation checks the full path.
    for _ in range(2000):
        objects = []
        for index_in_scene, (label, rgba) in enumerate(colors):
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
        selected = int(rng.integers(3))
        moving = objects[selected]
        destination = Pose(
            [float(rng.uniform(-0.16, 0.22)), float(rng.uniform(-0.25, 0.25)), 0.825],
            moving.initial_pose.quaternion,
        )
        objects[selected] = replace(moving, final_pose=destination)
        movement_end = config.initial_stationary_s + config.movement_s
        duration = movement_end + config.final_stationary_s
        episode = Episode(
            schema_version=1,
            generator_version=1,
            episode_id=f"episode_{index:04d}",
            seed=seed,
            conventions=CONVENTIONS,
            scene=DEFAULT_SCENE,
            objects=objects,
            moved_object_id=moving.object_id,
            trajectory=[
                Keyframe(0, moving.initial_pose),
                Keyframe(config.initial_stationary_s, moving.initial_pose),
                Keyframe(movement_end, destination),
                Keyframe(duration, destination),
            ],
            duration_s=duration,
            robot_joints_rad=robot_joints.copy(),
            camera=DEFAULT_CAMERA,
            software=software.copy(),
            generation_config=asdict(config),
        )
        try:
            episode.validate()
        except ValueError:
            continue
        return episode
    raise RuntimeError(f"Could not sample a clear trajectory for episode {index}")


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
        "config": asdict(config),
        "software": software,
        "episodes": entries,
        "replay_mode": "scripted_kinematic_poses_with_physics_steps",
    }
    with (output / "manifest.json").open("x") as stream:
        stream.write(canonical_json(manifest))
    marker.unlink()
    return output


def checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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

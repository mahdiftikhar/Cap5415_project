"""Time-indexed replay of persisted specifications; never resamples placements."""

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from object_restore.episodes.schema import Episode, Pose
from object_restore.simulation.environment import (
    TabletopEnvironment,
    open_environment,
    validate_robot_configuration,
)


# Stores the replay results
@dataclass(frozen=True)
class ReplayResult:
    steps: int
    time_s: float
    final_poses: dict[str, Pose]
    max_position_error_m: float


# Finds where objects are at a moment
def poses_at(episode: Episode, time_s: float) -> dict[str, Pose]:
    """Piecewise linear position interpolation; v1 orientation remains constant."""
    if not math.isfinite(time_s) or not 0 <= time_s <= episode.duration_s:
        raise ValueError("Replay time must be within the episode")
    frames = episode.trajectory
    pose = frames[-1].pose
    for start, end in itertools.pairwise(frames):
        if time_s <= end.time_s:
            fraction = (time_s - start.time_s) / (end.time_s - start.time_s)
            position = (
                (1 - fraction) * np.array(start.pose.position)
                + fraction * np.array(end.pose.position)
            ).tolist()
            pose = Pose(position, start.pose.quaternion.copy())
            break
    return {
        obj.object_id: pose
        if obj.object_id == episode.moved_object_id
        else obj.initial_pose
        for obj in episode.objects
    }


# Plays an episode
def replay(
    episode: Episode,
    *,
    render=False,
    observation_hz: float = 15,
    on_frame: Callable[[TabletopEnvironment, float], None] | None = None,
) -> ReplayResult:
    """Advance physics, pin robot/objects to the script, check contacts every tick.

    on_frame is an internal capture hook with simulator access. Perception receives
    only the resulting Observation records, never this hook or the environment.
    """
    episode.validate()
    timestep = episode.scene.timestep_s
    if not math.isfinite(observation_hz) or not 0 < observation_hz <= 1 / timestep:
        raise ValueError("Observation rate must be positive and no faster than physics")
    from object_restore.episodes.generator import software_versions

    # Checks the software matches
    current = software_versions()
    for name in ("robosuite", "mujoco"):
        if episode.software.get(name) != current[name]:
            raise ValueError(
                f"Replay requires recorded {name} version {episode.software.get(name)}"
            )

    # Plays each moment and checks objects
    steps = round(episode.duration_s / timestep)
    frame_index = 0
    max_error = 0.0
    with open_environment(
        episode.scene, episode.objects, episode.camera, render=render
    ) as env:
        validate_robot_configuration(env, episode)
        for step in range(steps + 1):
            timestamp = min(step * timestep, episode.duration_s)
            if step:
                env.sim.step()
            expected = poses_at(episode, timestamp)
            env.apply_poses(expected, episode.robot_joints_rad)
            env.check_state()
            actual = env.object_poses()
            for name, pose in actual.items():
                error = float(
                    np.linalg.norm(np.subtract(pose.position, expected[name].position))
                )
                max_error = max(error, max_error)
                if error > 1e-9 or not np.allclose(
                    pose.quaternion, expected[name].quaternion, atol=1e-9
                ):
                    raise RuntimeError(
                        f"Replay pose disagrees with specification for {name}"
                    )
            # Saves a picture when needed
            if timestamp + 1e-10 >= frame_index / observation_hz:
                if on_frame is not None:
                    on_frame(env, timestamp)
                frame_index += 1
        # Checks the replay ended right
        if not math.isclose(env.sim.data.time, episode.duration_s, abs_tol=1e-8):
            raise RuntimeError("Simulator time disagrees with episode duration")
        for obj in episode.objects:
            if not np.allclose(
                actual[obj.object_id].position, obj.final_pose.position, atol=1e-9
            ):
                raise RuntimeError("Replay did not reach recorded final state")
        return ReplayResult(steps, float(env.sim.data.time), actual, max_error)

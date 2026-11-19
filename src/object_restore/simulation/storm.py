"""Seeded horizontal gusts applied to free tabletop objects in MuJoCo."""

import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace

import mujoco
import numpy as np

from object_restore.episodes.schema import Episode, ObjectSpec, Pose
from object_restore.simulation.environment import (
    TabletopEnvironment,
    open_environment,
    validate_robot_configuration,
)

DEFAULT_GUST_FORCE_N = 0.85
DEFAULT_WIND_SPEED_M_S = 14.0
GUST_DURATION_S = 0.25
AIR_DENSITY_KG_M3 = 1.2

# Illustrative coefficients using each primitive's projected frontal area.
DRAG_COEFFICIENTS = {
    "primitive:box": 1.05,
    "primitive:cylinder": 1.1,
    "primitive:sphere": 0.47,
}


@dataclass(frozen=True)
class StormObject:
    geometry: str
    mass_kg: float
    drag_coefficient: float


@dataclass(frozen=True)
class StormResult:
    episode_id: str
    seed: int
    gust_force_n: float | None
    steps: int
    time_s: float
    initial_poses: dict[str, Pose]
    final_poses: dict[str, Pose]
    wind_speed_m_s: float | None = None
    objects: dict[str, StormObject] | None = None


def simulate_storm(
    episode: Episode,
    *,
    seed: int | None = None,
    gust_force_n: float | None = None,
    mixed: bool = False,
    wind_speed_m_s: float | None = None,
    render: bool = False,
    observation_hz: float = 15,
    on_frame: Callable[[TabletopEnvironment, float], None] | None = None,
) -> StormResult:
    """Use the episode's start scene and timing, and integrate free-body motion."""
    episode.validate()
    seed = episode.seed if seed is None else seed
    if type(seed) is not int or seed < 0:
        raise ValueError("Storm seed must be a nonnegative integer")
    if mixed:
        if gust_force_n is not None:
            raise ValueError("Use wind speed to control mixed-object gusts")
        wind_speed_m_s = (
            DEFAULT_WIND_SPEED_M_S if wind_speed_m_s is None else wind_speed_m_s
        )
        gust_peak = wind_speed_m_s
    else:
        if wind_speed_m_s is not None:
            raise ValueError("Wind speed requires mixed objects")
        gust_force_n = DEFAULT_GUST_FORCE_N if gust_force_n is None else gust_force_n
        gust_peak = gust_force_n
    if not math.isfinite(gust_peak) or gust_peak < 0:
        setting = "Wind speed" if mixed else "Gust force"
        raise ValueError(f"{setting} must be finite and nonnegative")

    timestep = episode.scene.timestep_s
    if not math.isfinite(observation_hz) or not 0 < observation_hz <= 1 / timestep:
        raise ValueError("Observation rate must be positive and no faster than physics")

    steps = round(episode.duration_s / timestep)
    frame_index = 0
    objects = _mixed_objects(episode.objects) if mixed else episode.objects
    with open_environment(episode.scene, objects, episode.camera, render=render) as env:
        validate_robot_configuration(env, episode)
        initial_poses = {obj.object_id: obj.initial_pose for obj in objects}
        env.apply_poses(initial_poses, episode.robot_joints_rad)
        bodies = [env.sim.model.body_name2id(obj.root_body) for obj in env.objects]
        forces = env.sim.data.xfrc_applied
        timestamps = (
            min(step * timestep, episode.duration_s) for step in range(steps + 1)
        )
        gust_vectors = _gust_vectors(episode, seed, gust_peak, timestamps)
        for step, (timestamp, gust_xy) in enumerate(gust_vectors):
            if (
                not np.isfinite(env.sim.data.qpos).all()
                or not np.isfinite(env.sim.data.qvel).all()
            ):
                raise RuntimeError(f"Non-finite storm state at {timestamp:.3f} s")
            if not math.isclose(env.sim.data.time, timestamp, abs_tol=1e-8):
                raise RuntimeError("Simulator time disagrees with storm timing")

            if (
                on_frame is not None
                and timestamp + 1e-10 >= frame_index / observation_hz
            ):
                env.sim.forward()
                on_frame(env, timestamp)
                frame_index += 1
            if step == steps:
                break

            if mixed:
                for spec, obj, body in zip(objects, env.objects, bodies, strict=True):
                    joint = obj.joints[0]
                    qpos = env.sim.data.get_joint_qpos(joint)
                    qvel = env.sim.data.get_joint_qvel(joint)
                    forces[body, :2] = _drag_force_xy(spec, gust_xy, qpos, qvel)
            else:
                forces[bodies, :2] = gust_xy

            env.sim.step()
            env.pin_robot(episode.robot_joints_rad)

        object_details = None
        if mixed:
            object_details = {
                spec.object_id: StormObject(
                    spec.geometry,
                    float(env.sim.model.body_mass[body]),
                    DRAG_COEFFICIENTS[spec.geometry],
                )
                for spec, body in zip(objects, bodies, strict=True)
            }
        return StormResult(
            episode.episode_id,
            seed,
            gust_force_n,
            steps,
            float(env.sim.data.time),
            initial_poses,
            env.object_poses(),
            wind_speed_m_s,
            object_details,
        )


def _mixed_objects(objects: list[ObjectSpec]) -> list[ObjectSpec]:
    presets = (
        ("primitive:box", [1.0, 0.72, 0.8], 260.0),
        ("primitive:cylinder", [0.84, 1.28], 2300.0),
        ("primitive:sphere", [0.88], 1600.0),
    )
    mixed = []
    for obj, (geometry, sizes, density) in zip(objects, presets, strict=True):
        # Keep the new footprints within the original placement safety radii.
        scale = min(0.025, *obj.half_size_m[:2])
        size_m = [dimension * scale for dimension in sizes]
        table_z = obj.initial_pose.position[2] - obj.half_size_m[2]
        pose = replace(
            obj.initial_pose,
            position=[*obj.initial_pose.position[:2], table_z + size_m[-1]],
        )
        mixed.append(
            replace(
                obj,
                geometry=geometry,
                half_size_m=size_m,
                density_kg_m3=density,
                initial_pose=pose,
                final_pose=pose,
            )
        )
    return mixed


def _gust_vectors(
    episode: Episode, seed: int, peak: float, timestamps: Iterator[float]
) -> Iterator[tuple[float, np.ndarray]]:
    rng = np.random.Generator(np.random.PCG64(seed))
    start_s = episode.trajectory[1].time_s
    end_s = episode.trajectory[-2].time_s
    gust_index = -1
    calm_xy = np.zeros(2)
    gust_xy = calm_xy
    for timestamp in timestamps:
        if not start_s <= timestamp < end_s:
            yield timestamp, calm_xy
            continue

        elapsed = timestamp - start_s
        current_gust = int(elapsed / GUST_DURATION_S)
        if current_gust != gust_index:
            gust_index = current_gust
            angle = rng.uniform(-math.pi, math.pi)
            magnitude = peak * rng.uniform(0.8, 1.0)
            gust_xy = magnitude * np.array([math.cos(angle), math.sin(angle)])
        gust_elapsed = elapsed - gust_index * GUST_DURATION_S
        gust_length = min(
            GUST_DURATION_S, end_s - start_s - gust_index * GUST_DURATION_S
        )
        # Ramp each gust in and out, including a shortened final gust.
        yield timestamp, gust_xy * math.sin(math.pi * gust_elapsed / gust_length)


def _drag_force_xy(
    obj: ObjectSpec, wind_xy_m_s: np.ndarray, qpos: np.ndarray, qvel: np.ndarray
) -> np.ndarray:
    relative_xy = wind_xy_m_s - qvel[:2]
    speed_m_s = math.hypot(*relative_xy)
    if speed_m_s == 0:
        return np.zeros(2)

    if obj.geometry == "primitive:sphere":
        area_m2 = math.pi * obj.half_size_m[0] ** 2
    else:
        rotation = np.empty(9)
        mujoco.mju_quat2Mat(rotation, qpos[3:])
        world_direction = np.array([*relative_xy / speed_m_s, 0.0])
        local_direction = rotation.reshape(3, 3).T @ world_direction
        if obj.geometry == "primitive:cylinder":
            radius, half_height = obj.half_size_m
            cap_area = math.pi * radius**2 * abs(local_direction[2])
            side_area = 4 * radius * half_height * math.hypot(*local_direction[:2])
            area_m2 = cap_area + side_area
        else:
            assert obj.geometry == "primitive:box", f"Unsupported shape: {obj.geometry}"
            x, y, z = obj.half_size_m
            area_m2 = float(4 * np.dot(np.abs(local_direction), [y * z, x * z, x * y]))

    # F = 1/2 rho Cd A |v| v, applied horizontally at the center of mass.
    drag_scale = 0.5 * AIR_DENSITY_KG_M3 * DRAG_COEFFICIENTS[obj.geometry] * area_m2
    return drag_scale * speed_m_s * relative_xy

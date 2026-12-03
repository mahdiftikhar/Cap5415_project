"""Pick up one cube with the Panda and return it to the predicted world position."""

import math
import re
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from robosuite.controllers import load_composite_controller_config

from object_restore.episodes.generator import software_versions
from object_restore.episodes.schema import Episode, ObjectSpec, vector
from object_restore.perception.base import Prediction
from object_restore.simulation.environment import (
    DEFAULT_SCENE,
    TabletopEnvironment,
    open_environment,
    validate_robot_configuration,
)

CAPTURE_HZ = 10
POSITION_TOLERANCE_M = 0.02
OTHER_CUBE_TOLERANCE_M = 0.005
CUBE_HALF_SIZE_M = 0.025
LIFT_M = 0.13
MIN_LIFT_M = 0.08
RETREAT_M = 0.08
WAYPOINT_STEP_M = 0.006
WAYPOINT_TOLERANCE_M = 0.015
OPEN = -1.0
CLOSED = 1.0
PICKUP_MATCH_TOLERANCE_M = 0.02


# Resolve the cube by its label or by color near the pickup point.
def _resolve_target(
    episode: Episode, label: str | None, pickup_xy: np.ndarray
) -> ObjectSpec:
    for obj in episode.objects:
        if obj.observable_id == label:
            return obj

    track = (
        re.fullmatch(r"([a-z]+)_track_[1-9][0-9]*", label)
        if isinstance(label, str)
        else None
    )
    if track is None:
        raise ValueError("Prediction must identify one observable cube in the episode")

    # Use the displaced scene to identify the cube for simulator contact checks.
    # The robot still uses the predicted pickup and return positions.
    color_label = f"{track[1]}_box"
    matches = [
        obj
        for obj in episode.objects
        if (
            obj.observable_id == color_label
            or obj.observable_id.startswith(f"{color_label}_")
        )
        and math.dist(obj.final_pose.position[:2], pickup_xy) <= PICKUP_MATCH_TOLERANCE_M
    ]
    if len(matches) != 1:
        raise ValueError("Instance prediction must match one same-color cube near pickup")
    return matches[0]


# Stores the result of returning objects
@dataclass(frozen=True)
class RestorationResult:
    episode_id: str
    observable_id: str
    success: bool
    failure: str | None
    lifted_m: float
    final_position_m: list[float]
    position_error_m: float
    max_other_cube_shift_m: float
    time_s: float


# Returns a moved object with the robot
def restore(
    episode: Episode,
    prediction: Prediction,
    *,
    on_frame: Callable[[TabletopEnvironment, float], None] | None = None,
) -> RestorationResult:
    """Initialize a displaced scene once, then drive it using robosuite actions."""
    episode.validate()
    # Finds the guessed object and checks it
    if prediction.episode_id != episode.episode_id:
        raise ValueError("Prediction must match the episode ID")
    if episode.scene.timestep_s != DEFAULT_SCENE.timestep_s or any(
        obj.half_size_m != [CUBE_HALF_SIZE_M] * 3 for obj in episode.objects
    ):
        raise ValueError("Restoration requires the standard timestep and 5 cm cubes")

    # Checks the pickup and return spots
    table_top = np.array(episode.scene.table_top_m)
    center_z = table_top[2] + CUBE_HALF_SIZE_M
    positions = []
    for name, position in (
        ("pickup", prediction.final_position_m),
        ("destination", prediction.original_position_m),
    ):
        vector(position, 3, f"predicted {name} position")
        goal = np.array(position, dtype=float)
        margin_m = 2 * CUBE_HALF_SIZE_M
        if (
            np.any(
                np.abs(goal[:2] - table_top[:2]) + margin_m
                >= np.array(episode.scene.table_size_m[:2]) / 2
            )
            or abs(goal[2] - center_z) > POSITION_TOLERANCE_M
        ):
            raise ValueError(f"Predicted {name} is outside the tabletop cube workspace")
        # Use the known cube height to keep the open fingers above the table.
        goal[2] = center_z
        positions.append(goal)

    target = _resolve_target(episode, prediction.observable_id, positions[0][:2])

    # Checks software and sets up the robot
    current_versions = software_versions()
    for name in ("robosuite", "mujoco"):
        if episode.software.get(name) != current_versions[name]:
            raise ValueError(
                f"Restoration requires recorded {name} version {episode.software.get(name)}"
            )
    controller = load_composite_controller_config(robot=episode.scene.robot)
    assert controller is not None, "The pinned robosuite must provide Panda OSC"
    controller["body_parts"]["right"].update(
        input_type="absolute", input_ref_frame="world"
    )
    # Opens the scene with objects moved
    displaced_poses = {obj.object_id: obj.final_pose for obj in episode.objects}
    with open_environment(
        episode.scene,
        episode.objects,
        episode.camera,
        render=on_frame is not None,
        controller_configs=controller,
    ) as env:
        validate_robot_configuration(env, episode)
        env.apply_poses(displaced_poses, episode.robot_joints_rad)
        env.check_state()

        # Picks up the object and returns it
        failure, lifted_m = _pick_and_place(
            env, target.object_id, *positions, on_frame=on_frame
        )
        poses = env.object_poses()
        moved = next(
            obj for obj in episode.objects if obj.object_id == episode.moved_object_id
        )
        # Measures how well the object returned
        returned = poses[moved.object_id].position
        position_error_m = float(
            np.linalg.norm(np.subtract(returned, moved.initial_pose.position))
        )
        other_shift_m = max(
            float(np.linalg.norm(np.subtract(poses[name].position, pose.position)))
            for name, pose in displaced_poses.items()
            if name != moved.object_id
        )
        if failure is None:
            if target.object_id != moved.object_id:
                failure = "wrong_cube"
            elif position_error_m > POSITION_TOLERANCE_M:
                failure = "placement_error"
            elif other_shift_m > OTHER_CUBE_TOLERANCE_M:
                failure = "other_cube_moved"

        return RestorationResult(
            episode_id=episode.episode_id,
            observable_id=target.observable_id,
            success=failure is None,
            failure=failure,
            lifted_m=lifted_m,
            final_position_m=returned,
            position_error_m=position_error_m,
            max_other_cube_shift_m=other_shift_m,
            time_s=float(env.sim.data.time),
        )


# Picks up an object and places it
def _pick_and_place(
    env: TabletopEnvironment,
    target_id: str,
    pickup: np.ndarray,
    destination: np.ndarray,
    *,
    on_frame: Callable[[TabletopEnvironment, float], None] | None,
) -> tuple[str | None, float]:
    robot = env.robots[0]
    site = robot.eef_site_id["right"]
    gripper = robot.gripper["right"]
    cube = next(obj for obj in env.objects if obj.name == target_id)
    body = env.sim.model.body_name2id(cube.root_body)
    start_z = env.sim.data.body_xpos[body, 2]

    # Point the tool down while keeping its yaw close to the Panda's reset pose.
    rotation_vector = np.array([np.pi / np.sqrt(2), np.pi / np.sqrt(2), 0])
    clearance = np.array([0, 0, LIFT_M])
    # Release just above the table so the fingers can open without scraping it.
    release = destination + [0, 0, 0.005]
    lifted_m = 0.0

    # Moves the robot one step
    def step(goal: np.ndarray, grip: float) -> None:
        env.step(np.concatenate((goal, rotation_vector, [grip])))
        if (
            not np.isfinite(env.sim.data.qpos).all()
            or not np.isfinite(env.sim.data.qvel).all()
        ):
            raise RuntimeError("Non-finite simulator state during restoration")
        if (
            on_frame is not None
            and env.timestep % (env.control_freq // CAPTURE_HZ) == 0
        ):
            on_frame(env, float(env.sim.data.time))

    if on_frame is not None:
        on_frame(env, 0.0)
    for phase, goal, grip, hold_steps in (
        ("approach", pickup + clearance, OPEN, 10),
        ("descend", pickup, OPEN, 10),
        ("grasp", pickup, CLOSED, 30),
        ("lift", pickup + clearance, CLOSED, 10),
        ("carry", release + clearance, CLOSED, 10),
        ("lower", release, CLOSED, 10),
        ("release", release, OPEN, 25),
        ("retreat", release + [0, 0, RETREAT_M], OPEN, 15),
    ):
        start = env.sim.data.site_xpos[site].copy()
        distance_m = np.linalg.norm(goal - start)
        steps = int(np.ceil(distance_m / WAYPOINT_STEP_M))
        for index in range(1, steps + 1):
            step(start + (goal - start) * (index / steps), grip)
        for _ in range(hold_steps):
            step(goal, grip)

        actual = env.sim.data.site_xpos[site]
        if phase == "retreat":
            if actual[2] < release[2] + RETREAT_M - WAYPOINT_TOLERANCE_M:
                return "insufficient_retreat_clearance", lifted_m
        elif np.linalg.norm(actual - goal) > WAYPOINT_TOLERANCE_M:
            return f"waypoint_unreached:{phase}", lifted_m
        if phase == "lift":
            lifted_m = float(env.sim.data.body_xpos[body, 2] - start_z)
            if lifted_m < MIN_LIFT_M:
                return "lift_too_low", lifted_m
        if phase in ("grasp", "lift", "carry") and not env._check_grasp(gripper, cube):
            return f"no_grasp:{phase}", lifted_m

    if env.get_contacts(cube) != {"table_collision"}:
        return "cube_not_released_on_table", lifted_m
    return None, lifted_m

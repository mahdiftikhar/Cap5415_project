"""Run learned perception and grasping with generated motion and visual verification."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from scipy.spatial.transform import Rotation

from object_restore.observations.camera import (
    Calibration,
    Observation,
    ObservationWriter,
    capture,
)
from object_restore.perception.instances import InstanceModel, match_instances
from object_restore.planning.grasps import GraspModel
from object_restore.planning.motion import PandaPlanner
from object_restore.planning.scene import (
    CAMERA,
    OBJECTS,
    TABLE_Z_M,
    WRIST_CAMERA,
    open_planning_scene,
)

if TYPE_CHECKING:
    from object_restore.planning.visualization import TrialVideo

CAPTURE_HZ = 10
VISUAL_TOLERANCE_M = 0.025
POSITION_TOLERANCE_M = 0.02
NEIGHBOR_TOLERANCE_M = 0.008
MAX_JOINT_STEP_RAD = 0.026
SETTLE_STEPS = 100
SCAN_POSITION_M = np.array([-0.08, 0.0, 1.24])
SCAN_PITCH_RAD = -0.12


# Signals the robot could not finish
class PlanningFailure(RuntimeError):
    """A scene could not be restored within the planner's motion budget."""


# Stores the settings for one test
@dataclass
class Trial:
    seed: int
    displaced_object: str
    clutter: bool
    device: str
    perception_camera: str = WRIST_CAMERA
    selected_object: str | None = None
    grasp_proposals: int = 0
    grasp_score: float | None = None
    carry_segments: int | None = None
    lifted_m: float | None = None
    vision_error_m: float | None = None
    actual_error_m: float | None = None
    neighbor_shift_m: float | None = None
    time_s: float = 0.0
    success: bool = False
    failure: str | None = None


# Runs one full robot test
def run_planned_trial(
    models: Path,
    seed: int,
    moved: str,
    *,
    clutter: bool = False,
    writer: ObservationWriter | None = None,
    visualization: "TrialVideo | None" = None,
    device: str = "auto",
) -> dict:
    import torch

    if device == "auto":
        device = "mps" if torch.backends.mps.is_available() else "cpu"
    if device == "mps" and not torch.backends.mps.is_available():
        raise ValueError("MPS is unavailable. Use --device auto or --device cpu.")
    if device not in ("mps", "cpu"):
        raise ValueError("Expected the auto, mps, or cpu device")

    torch.set_num_threads(min(4, torch.get_num_threads()))
    perception = InstanceModel(models / "hf" / "hub", device=device)
    grasp_model = GraspModel(
        models / "ggcnn_epoch_23_cornell_statedict.pt", device=device
    )
    result = Trial(seed=seed, displaced_object=moved, clutter=clutter, device=device)
    categories = set(OBJECTS)
    if clutter:
        categories.add("cereal")
    with open_planning_scene(clutter=clutter) as env:
        before, after = env.initial_scene(seed, moved)
        joints = env.robot_configuration()
        state = env.robots[0]
        start = np.asarray([joints[name] for name in state.robot_model.joints])
        gripper = state.gripper["right"]

        # Lift the camera to a repeatable observation station using the same
        # joint planner as manipulation. No object poses enter this motion plan.
        scan_planner = PandaPlanner(env, [], None, seed)
        site = state.eef_site_id["right"]
        reset_rotation = env.sim.data.site_xmat[site].reshape(3, 3)
        scan_rotation = (
            Rotation.from_euler("y", SCAN_PITCH_RAD).as_matrix() @ reset_rotation
        )
        scan_goal = scan_planner.solve(SCAN_POSITION_M, scan_rotation, start)
        if scan_goal is None:
            raise PlanningFailure("wrist_observation_pose_unreachable")

        # Moves the robot one step
        def advance(joint_goal: np.ndarray, grip: float, phase: str) -> None:
            if env.done:
                raise PlanningFailure("execution_budget_exceeded")
            env.step(np.r_[joint_goal, grip])
            if (
                not np.isfinite(env.sim.data.qpos).all()
                or not np.isfinite(env.sim.data.qvel).all()
            ):
                raise RuntimeError(
                    f"Simulator produced a non-finite state during {phase}"
                )

        # Lets objects rest and looks at the table
        def settle_and_scan(poses):
            env.apply_poses(poses, joints)
            for _ in range(SETTLE_STEPS):
                advance(start, -1.0, "settle")
            path = scan_planner.path(scan_planner.current(), scan_goal)
            _follow_path(scan_planner, path, -1.0, "wrist observation", advance)

        settle_and_scan(before)
        settled_reference = env.object_poses()

        # Finds objects in a picture
        def observe(frame: Observation, calibration: Calibration, stage: str):
            if visualization is not None:
                return visualization.observe(
                    perception, frame, calibration, categories, stage
                )
            return perception.observe(frame, calibration, TABLE_Z_M, categories)

        reference_frame, reference_calibration = env.wrist_rgbd()
        reference = observe(reference_frame, reference_calibration, "reference")
        if visualization is not None:
            visualization.displacement(
                env, reference_frame.rgb, settled_reference, after[moved], moved
            )

        env.reset()
        settle_and_scan(after)
        start_time = float(env.sim.data.time)
        start_step = env.timestep
        if writer is not None:
            writer.record(env, 0.0)

        # Moves the robot and saves pictures
        def step(joint_goal: np.ndarray, grip: float, phase: str) -> None:
            advance(joint_goal, grip, phase)
            if (env.timestep - start_step) % (env.control_freq // CAPTURE_HZ) == 0:
                timestamp_s = float(env.sim.data.time) - start_time
                if writer is not None:
                    writer.record(env, timestamp_s)
                if visualization is not None:
                    visualization.robot_frame(env, timestamp_s, phase)

        try:
            frame, calibration = env.wrist_rgbd()
            current = observe(frame, calibration, "displaced")
            if visualization is not None:
                visualization.show_perception()
            if (
                not set(OBJECTS) <= {i.category for i in reference}
                or {i.category for i in current} != categories
            ):
                raise PlanningFailure(
                    f"incomplete_scene: reference={[i.category for i in reference]}, "
                    f"current={[i.category for i in current]}"
                )
            pairs = match_instances(
                [item for item in reference if item.category in OBJECTS],
                [item for item in current if item.category in OBJECTS],
            )
            if {prior.category for prior, _ in pairs} != set(OBJECTS) or len(
                pairs
            ) != len(OBJECTS):
                raise PlanningFailure("ambiguous_instance_matching")

            # Measures how far an object moved
            def shift(pair):
                return float(
                    np.linalg.norm(pair[0].center_m[:2] - pair[1].center_m[:2])
                )

            ranked = sorted(pairs, key=shift, reverse=True)
            original, target = ranked[0]
            if shift(ranked[0]) < 0.04 or shift(ranked[0]) - shift(ranked[1]) < 0.025:
                raise PlanningFailure("ambiguous_displacement")
            result.selected_object = target.category
            if visualization is not None:
                visualization.show_match(frame, current, original, target, calibration)

            proposals = grasp_model.propose(frame, calibration, target)
            result.grasp_proposals = len(proposals)
            obstacles = [item for item in current if item.category == "cereal"]
            if len(obstacles) != int(clutter):
                raise PlanningFailure("ambiguous_clutter")
            planner = PandaPlanner(
                env, [item for _, item in pairs] + obstacles, target, seed
            )
            arm_start = planner.current()
            lift = np.array([0, 0, 0.075])
            placement_delta = original.center_m - target.center_m
            placement_delta[2] = 0.006

            pick = None
            for grasp in proposals:
                point, rotation = grasp.position_m, grasp.rotation
                approach = planner.solve(point + lift, rotation, arm_start)
                if approach is None:
                    continue
                close = planner.solve(point, rotation, approach)
                release = planner.solve(point + placement_delta, rotation, approach)
                above_goal = planner.solve(
                    point + placement_delta + lift, rotation, approach
                )
                if close is None or release is None or above_goal is None:
                    continue
                path_to_target = planner.path(arm_start, approach)
                descend = planner.path(approach, close, allow_gripper_target=True)
                if path_to_target is not None and descend is not None:
                    pick = (
                        grasp,
                        approach,
                        close,
                        release,
                        above_goal,
                        path_to_target,
                        descend,
                    )
                    break
            if pick is None:
                raise PlanningFailure("no_collision_free_grasp")

            grasp, approach, close, release, above_goal, path_to_target, descend = pick
            result.grasp_score = grasp.score
            physical_target = next(
                obj for obj in env.objects if obj.name == target.category
            )
            body_id = env.sim.model.body_name2id(physical_target.root_body)
            target_start_z = env.sim.data.body_xpos[body_id, 2]

            # Moves the robot along a path
            def follow(path, grip, phase):
                _follow_path(planner, path, grip, phase, step)

            follow(path_to_target, -1.0, "approach")
            follow(descend, -1.0, "descend")
            for _ in range(32):
                step(close, 1.0, "close gripper")
            if not env._check_grasp(gripper, physical_target):
                raise PlanningFailure("grasp_failed")

            planner.attach()
            follow(planner.path(planner.current(), approach), 1.0, "lift")
            result.lifted_m = float(env.sim.data.body_xpos[body_id, 2] - target_start_z)
            if result.lifted_m < 0.04 or not env._check_grasp(gripper, physical_target):
                raise PlanningFailure("lost_grasp:lift")
            carry = planner.path(planner.current(), above_goal)
            if carry is not None:
                result.carry_segments = len(carry) - 1
            follow(carry, 1.0, "carry")
            follow(planner.path(planner.current(), release), 1.0, "lower")
            if not env._check_grasp(gripper, physical_target):
                raise PlanningFailure("lost_grasp:carry")

            for _ in range(24):
                step(release, -1.0, "release")
            planner.detach()
            follow(
                planner.path(planner.current(), above_goal, allow_gripper_target=True),
                -1.0,
                "retreat",
            )
            follow(planner.path(planner.current(), arm_start), -1.0, "observe")
            if env.get_contacts(physical_target) != {"table_collision"}:
                raise PlanningFailure("target_not_released_on_table")
            returned_frame, returned_calibration = env.wrist_rgbd()
            verified = observe(returned_frame, returned_calibration, "returned")
            restored = next(
                (
                    pair
                    for pair in match_instances(reference, verified)
                    if pair[0] is original
                ),
                None,
            )
            if restored is None:
                raise PlanningFailure("verification_target_missing")
            result.vision_error_m = shift(restored)
            if result.vision_error_m > VISUAL_TOLERANCE_M:
                raise PlanningFailure("verification_position_error")
        except PlanningFailure as error:
            result.failure = str(error)

        # Privileged world state is used here for benchmark scoring.
        final = env.object_poses()
        shifts = {
            name: float(
                np.linalg.norm(np.subtract(final[name].position, pose.position))
            )
            for name, pose in settled_reference.items()
        }
        result.actual_error_m = shifts[moved]
        result.neighbor_shift_m = max(
            error for name, error in shifts.items() if name != moved
        )
        result.time_s = float(env.sim.data.time) - start_time
        if result.failure is None:
            if result.selected_object != moved:
                result.failure = "wrong_object"
            elif result.actual_error_m > POSITION_TOLERANCE_M:
                result.failure = "placement_error"
            elif result.neighbor_shift_m > NEIGHBOR_TOLERANCE_M:
                result.failure = "neighbor_moved"
        result.success = result.failure is None
        if visualization is not None:
            visualization.finish(
                capture(env.sim, CAMERA, env.sim.data.time).rgb,
                result.failure,
                result.vision_error_m,
            )
    return asdict(result)


# Moves the robot along each path spot
def _follow_path(
    planner: PandaPlanner,
    path: list[np.ndarray] | None,
    grip: float,
    phase: str,
    step: Callable[[np.ndarray, float, str], None],
) -> None:
    if path is None:
        raise PlanningFailure(f"no_path:{phase}")
    for origin, goal in pairwise(path):
        steps = max(1, int(np.ceil(np.max(np.abs(goal - origin)) / MAX_JOINT_STEP_RAD)))
        for tick in range(1, steps + 1):
            step(origin + (goal - origin) * (tick / steps), grip, phase)
    for _ in range(12):
        step(path[-1], grip, phase)
    if np.max(np.abs(planner.current() - path[-1])) > 0.055:
        raise PlanningFailure(f"tracking_error:{phase}")

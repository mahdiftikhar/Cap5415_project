"""Panda IK and collision-checked joint-space planning on a private MuJoCo state."""

from collections.abc import Callable
from copy import copy

import mujoco
import numpy as np
from scipy.spatial.transform import Rotation

from object_restore.perception.instances import Instance
from object_restore.planning.scene import TABLE_Z_M, PlanningTabletop


# Finds a safe path for the arm
def joint_path(
    start: np.ndarray,
    goal: np.ndarray,
    limits: np.ndarray,
    valid: Callable[[np.ndarray], bool],
    rng: np.random.Generator,
    *,
    attempts: int = 450,
) -> list[np.ndarray] | None:
    """Try a direct edge, then bidirectional RRT-Connect with checked edges."""

    # Checks a straight move is safe
    def edge(a, b):
        count = max(1, int(np.ceil(np.max(np.abs(b - a)) / 0.045)))
        return all(valid(a + (b - a) * (step / count)) for step in range(1, count + 1))

    if not valid(start) or not valid(goal):
        return None
    if edge(start, goal):
        return [start, goal]

    trees = [[(start, -1)], [(goal, -1)]]

    # Tries a step toward a spot
    def extend(tree, target):
        index = min(range(len(tree)), key=lambda i: np.linalg.norm(tree[i][0] - target))
        origin = tree[index][0]
        delta = target - origin
        distance = np.linalg.norm(delta)
        arrival = distance <= 0.22
        waypoint = target if arrival else origin + delta * (0.22 / distance)
        if not edge(origin, waypoint):
            return None, False
        tree.append((waypoint, index))
        return len(tree) - 1, arrival

    # Traces the path back to the start
    def trace(tree, index):
        path = []
        while index >= 0:
            waypoint, index = tree[index]
            path.append(waypoint)
        return path

    for attempt in range(attempts):
        first = attempt % 2
        a, b = trees[first], trees[1 - first]
        sample = (
            b[0][0] if attempt % 5 == 0 else rng.uniform(limits[:, 0], limits[:, 1])
        )
        index_a, _ = extend(a, sample)
        if index_a is None:
            continue

        for _ in range(35):
            index_b, connected = extend(b, a[index_a][0])
            if index_b is None:
                break
            if connected:
                prefix, suffix = trace(a, index_a), trace(b, index_b)
                if first == 1:
                    prefix, suffix = suffix, prefix
                return prefix[::-1] + suffix[1:]
    return None


# Plans arm moves around objects
class PandaPlanner:
    """Use observed boxes for obstacles and keep speculative IK out of live physics."""

    # Sets up the arm planner
    def __init__(
        self,
        env: PlanningTabletop,
        instances: list[Instance],
        target: Instance | None,
        seed: int,
    ):
        self.env = env
        self.model = copy(env.sim.model._model)
        self.data = mujoco.MjData(self.model)
        robot = env.robots[0]
        ids = [env.sim.model.joint_name2id(name) for name in robot.robot_model.joints]
        self.qpos = self.model.jnt_qposadr[ids]
        fingers = [
            env.sim.model.joint_name2id(name) for name in robot.gripper["right"].joints
        ]
        self.finger_qpos = self.model.jnt_qposadr[fingers]
        self.dof = self.model.jnt_dofadr[ids]
        self.limits = self.model.jnt_range[ids].copy()
        self.site = robot.eef_site_id["right"]
        self.rng = np.random.default_rng(seed)
        self.table = env.sim.model.geom_name2id("table_collision")
        self.jacobian_position = np.zeros((3, self.model.nv))
        self.jacobian_rotation = np.zeros((3, self.model.nv))
        self.robot_geoms = []
        self.gripper_geoms = set()
        for geom in range(self.model.ngeom):
            name = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_GEOM, geom) or ""
            if name.startswith(("robot0_", "gripper0_")) and (
                self.model.geom_contype[geom] or self.model.geom_conaffinity[geom]
            ):
                self.robot_geoms.append(geom)
                if name.startswith("gripper0_"):
                    self.gripper_geoms.add(geom)

        self.robot_geom_set = set(self.robot_geoms)
        self.proxies = []
        self.target_geom = -1
        self.held_offset = None
        self.held_rotation = None
        for index, instance in enumerate(instances):
            geom = env.sim.model.geom_name2id(f"vision_collision_{index}")
            mocap = self.model.body_mocapid[self.model.geom_bodyid[geom]]
            lower, upper = instance.lower_m.copy(), instance.upper_m.copy()
            lower[:2] -= 0.004
            upper[:2] += 0.004
            lower[2] += 0.001
            upper[2] += 0.003
            self.model.geom_size[geom] = (upper - lower) / 2
            self.data.mocap_pos[mocap] = (lower + upper) / 2
            self.proxies.append((geom, mocap))
            if instance is target:
                self.target_geom, self.target_mocap = geom, mocap
        assert target is None or self.target_geom >= 0, (
            "The target needs a collision proxy"
        )

    # Gets the current arm position
    def current(self) -> np.ndarray:
        return self.env.sim.data.qpos[self.qpos].copy()

    # Finds an arm position that reaches a spot
    def solve(
        self, point: np.ndarray, rotation: np.ndarray, start: np.ndarray
    ) -> np.ndarray | None:
        q = start.copy()
        for _ in range(150):
            self.data.qpos[self.qpos] = q
            mujoco.mj_kinematics(self.model, self.data)
            mujoco.mj_comPos(self.model, self.data)
            linear = point - self.data.site_xpos[self.site]
            actual = self.data.site_xmat[self.site].reshape(3, 3)
            angular = Rotation.from_matrix(rotation @ actual.T).as_rotvec()
            if np.linalg.norm(linear) < 0.001 and np.linalg.norm(angular) < 0.015:
                return q

            mujoco.mj_jacSite(
                self.model,
                self.data,
                self.jacobian_position,
                self.jacobian_rotation,
                self.site,
            )
            jac = np.vstack((self.jacobian_position, self.jacobian_rotation * 0.35))[
                :, self.dof
            ]
            error = np.concatenate((linear, angular * 0.35))
            delta = jac.T @ np.linalg.solve(jac @ jac.T + 0.001 * np.eye(6), error)
            q = np.clip(
                q + np.clip(delta, -0.13, 0.13), self.limits[:, 0], self.limits[:, 1]
            )
        return None

    # Attaches the held object to the hand
    def attach(self):
        """Freeze the observed object's transform relative to the measured gripper."""
        assert self.target_geom >= 0, "A carried object needs a collision proxy"
        self.data.qpos[self.qpos] = self.current()
        mujoco.mj_kinematics(self.model, self.data)
        rotation = self.data.site_xmat[self.site].reshape(3, 3)
        self.held_offset = rotation.T @ (
            self.data.mocap_pos[self.target_mocap] - self.data.site_xpos[self.site]
        )
        self.held_rotation = rotation.T

    # Releases the held object onto the table
    def detach(self):
        assert self.held_offset is not None, "A released object must first be attached"
        self.data.qpos[self.qpos] = self.current()
        mujoco.mj_kinematics(self.model, self.data)
        rotation = self.data.site_xmat[self.site].reshape(3, 3)
        center = self.data.site_xpos[self.site] + rotation @ self.held_offset
        center[2] = TABLE_Z_M + self.model.geom_size[self.target_geom, 2]
        self.held_offset = self.held_rotation = None
        self.data.mocap_pos[self.target_mocap] = center
        self.data.mocap_quat[self.target_mocap] = [1, 0, 0, 0]

    # Plans a path between two arm positions
    def path(self, start, goal, *, allow_gripper_target=False):
        self.data.qpos[self.finger_qpos] = self.env.sim.data.qpos[self.finger_qpos]

        # Checks the arm hits nothing
        def valid(q):
            self.data.qpos[self.qpos] = q
            mujoco.mj_kinematics(self.model, self.data)
            if self.held_offset is not None:
                assert self.held_rotation is not None
                rotation = self.data.site_xmat[self.site].reshape(3, 3)
                self.data.mocap_pos[self.target_mocap] = (
                    self.data.site_xpos[self.site] + rotation @ self.held_offset
                )
                matrix = np.ascontiguousarray(rotation @ self.held_rotation)
                mujoco.mju_mat2Quat(
                    self.data.mocap_quat[self.target_mocap], matrix.ravel()
                )
                mujoco.mj_kinematics(self.model, self.data)

            mujoco.mj_collision(self.model, self.data)
            for contact in self.data.contact[: self.data.ncon]:
                a, b = contact.geom
                robot_contact = (
                    a in self.robot_geom_set
                    and b in self.robot_geom_set
                    or a == self.table
                    and b in self.robot_geom_set
                    or b == self.table
                    and a in self.robot_geom_set
                )
                if robot_contact and contact.dist < -0.0005:
                    return False

            for geom, _ in self.proxies:
                for link in self.robot_geoms:
                    if (
                        geom == self.target_geom
                        and link in self.gripper_geoms
                        and (allow_gripper_target or self.held_offset is not None)
                    ):
                        continue
                    if self._overlap(geom, link):
                        return False

                if (
                    self.held_offset is not None
                    and geom != self.target_geom
                    and self._overlap(self.target_geom, geom)
                ):
                    return False
            if self.held_offset is not None:
                rotation = self.data.geom_xmat[self.target_geom].reshape(3, 3)
                bottom = self.data.geom_xpos[self.target_geom, 2] - (
                    np.abs(rotation[2]) @ self.model.geom_size[self.target_geom]
                )
                if bottom < TABLE_Z_M - 0.001:
                    return False
            return True

        return joint_path(start, goal, self.limits, valid, self.rng)

    # Checks if two shapes touch
    def _overlap(self, a: int, b: int) -> bool:
        return (
            mujoco.mj_geomDistance(self.model, self.data, a, b, 0.004, None) < -0.0005
        )

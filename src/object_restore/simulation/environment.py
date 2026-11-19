"""The only owner of robosuite scene creation and privileged simulator state."""

from contextlib import contextmanager
from dataclasses import replace

import numpy as np
from robosuite.environments.manipulation.manipulation_env import ManipulationEnv
from robosuite.models.arenas import TableArena
from robosuite.models.objects import BallObject, BoxObject, CylinderObject
from robosuite.models.tasks import ManipulationTask

from object_restore.episodes.schema import Camera, Episode, ObjectSpec, Pose, Scene

DEFAULT_SCENE = Scene(
    scene_id="tabletop_boxes_v1",
    robot="Panda",
    table_size_m=[0.8, 0.8, 0.05],
    table_top_m=[0, 0, 0.8],
    table_friction=[1, 0.005, 0.0001],
    timestep_s=0.002,
    gravity_m_s2=[0, 0, -9.81],
    integrator=0,
    solver=2,
    iterations=100,
    tolerance=1e-8,
)
DEFAULT_CAMERA = Camera(
    name="agentview",
    position_m=[0.75, 0, 1.65],
    quaternion_wxyz=[0.6532815, 0.2705981, 0.2705981, 0.6532815],
    fovy_deg=45,
    width=640,
    height=480,
)
# Normalize the rounded robosuite-style camera quaternion once before persistence.
DEFAULT_CAMERA = replace(
    DEFAULT_CAMERA,
    quaternion_wxyz=(
        np.array(DEFAULT_CAMERA.quaternion_wxyz)
        / np.linalg.norm(DEFAULT_CAMERA.quaternion_wxyz)
    ).tolist(),
)


class TabletopEnvironment(ManipulationEnv):
    """A small scene adapter using robosuite's standard robot and primitives."""

    def __init__(
        self,
        scene: Scene,
        objects: list[ObjectSpec],
        camera: Camera,
        *,
        render=False,
        controller_configs: dict | None = None,
    ):
        self.scene_spec = scene
        self.object_specs = objects
        self.camera_spec = camera
        super().__init__(
            robots=scene.robot,
            controller_configs=controller_configs,
            initialization_noise=None,
            has_renderer=False,
            has_offscreen_renderer=render,
            use_camera_obs=False,
            hard_reset=False,
            seed=0,
        )

    def _load_model(self):
        super()._load_model()
        scene = self.scene_spec
        robot = self.robots[0].robot_model
        robot.set_base_xpos(robot.base_xpos_offset["table"](scene.table_size_m[0]))
        arena = TableArena(
            table_full_size=scene.table_size_m,
            table_friction=scene.table_friction,
            table_offset=scene.table_top_m,
        )
        arena.set_origin([0, 0, 0])
        camera = self.camera_spec
        arena.set_camera(
            camera.name,
            pos=camera.position_m,
            quat=camera.quaternion_wxyz,
            camera_attribs={"fovy": str(camera.fovy_deg)},
        )
        self.objects = self._make_objects()
        self.model = ManipulationTask(
            mujoco_arena=arena, mujoco_robots=[robot], mujoco_objects=self.objects
        )

    def _make_objects(self):
        primitive_types = {
            "primitive:box": BoxObject,
            "primitive:cylinder": CylinderObject,
            "primitive:sphere": BallObject,
        }
        return [
            primitive_types[obj.geometry](
                name=obj.object_id,
                size=obj.half_size_m,
                rgba=obj.rgba,
                density=obj.density_kg_m3,
                friction=obj.friction,
            )
            for obj in self.object_specs
        ]

    def reward(self, action=None) -> float:
        """The scripted scene is scored externally after manipulation."""
        return 0.0

    def robot_configuration(self) -> dict[str, float]:
        robot = self.robots[0]
        names = robot.robot_model.joints + robot.gripper["right"].joints
        return {name: float(self.sim.data.get_joint_qpos(name)) for name in names}

    def apply_poses(
        self, poses: dict[str, Pose], robot_joints: dict[str, float]
    ) -> None:
        for obj in self.objects:
            pose = poses[obj.name]
            self.sim.data.set_joint_qpos(obj.joints[0], pose.position + pose.quaternion)
            self.sim.data.set_joint_qvel(obj.joints[0], np.zeros(6))
        self.pin_robot(robot_joints)
        self.sim.forward()

    def pin_robot(self, robot_joints: dict[str, float]) -> None:
        """Hold the robot in place without changing the free objects' state."""
        for name, value in robot_joints.items():
            self.sim.data.set_joint_qpos(name, value)
            self.sim.data.set_joint_qvel(name, 0.0)
        self.sim.data.ctrl[:] = 0

    def object_poses(self) -> dict[str, Pose]:
        return {
            obj.name: Pose(
                self.sim.data.get_joint_qpos(obj.joints[0])[:3].tolist(),
                self.sim.data.get_joint_qpos(obj.joints[0])[3:].tolist(),
            )
            for obj in self.objects
        }

    def check_state(self) -> None:
        if (
            not np.isfinite(self.sim.data.qpos).all()
            or not np.isfinite(self.sim.data.qvel).all()
        ):
            raise RuntimeError("Non-finite simulator state during replay")
        object_bodies = {
            self.sim.model.body_name2id(obj.root_body) for obj in self.objects
        }
        table_geom = self.sim.model.geom_name2id("table_collision")
        for contact in self.sim.data.contact[: self.sim.data.ncon]:
            geoms = (contact.geom1, contact.geom2)
            if not any(self.sim.model.geom_bodyid[g] in object_bodies for g in geoms):
                continue
            if table_geom not in geoms or contact.dist < -0.001:
                raise RuntimeError(
                    "Object contacts robot/another object or penetrates table"
                )


@contextmanager
def open_environment(
    scene: Scene,
    objects: list[ObjectSpec],
    camera: Camera,
    *,
    render=False,
    controller_configs: dict | None = None,
):
    env = TabletopEnvironment(
        scene, objects, camera, render=render, controller_configs=controller_configs
    )
    try:
        env.reset()
        opt = env.sim.model.opt
        opt.timestep = scene.timestep_s
        opt.gravity[:] = scene.gravity_m_s2
        opt.integrator = scene.integrator
        opt.solver = scene.solver
        opt.iterations = scene.iterations
        opt.tolerance = scene.tolerance
        yield env
    finally:
        env.close()


def validate_robot_configuration(env: TabletopEnvironment, episode: Episode) -> None:
    if env.robot_configuration().keys() != episode.robot_joints_rad.keys():
        raise ValueError("Recorded robot joint names do not match reconstructed Panda")
    for name, value in episode.robot_joints_rad.items():
        joint_id = env.sim.model.joint_name2id(name)
        if env.sim.model.jnt_limited[joint_id]:
            lower, upper = env.sim.model.jnt_range[joint_id]
            if not lower <= value <= upper:
                raise ValueError(f"Robot joint {name} outside limits")

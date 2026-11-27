"""Mixed-object restoration scenes. Simulator truth stays in this adapter."""

from contextlib import contextmanager
from dataclasses import replace
from xml.etree.ElementTree import SubElement

import numpy as np
from robosuite.controllers import load_composite_controller_config
from robosuite.models.objects import BreadObject, CanObject, CerealObject, LemonObject

from object_restore.episodes.schema import Pose
from object_restore.observations.camera import (
    Calibration,
    Observation,
    calibration_from_camera,
    capture,
)
from object_restore.simulation.environment import (
    DEFAULT_CAMERA,
    DEFAULT_SCENE,
    TabletopEnvironment,
)

TABLE_Z_M = DEFAULT_SCENE.table_top_m[2]
CAMERA = replace(
    DEFAULT_CAMERA,
    position_m=[0.42, 0, 1.48],
    quaternion_wxyz=[float(np.cos(0.26)), 0, float(np.sin(0.26)), 0],
    fovy_deg=55,
)
OBJECTS = {"can": CanObject, "lemon": LemonObject, "bread": BreadObject}
PROXY_COUNT = len(OBJECTS) + 1
WRIST_CAMERA = "robot0_eye_in_hand"
WRIST_FOVY_DEG = 77


# Creates the table scene with groceries
class PlanningTabletop(TabletopEnvironment):
    """Physical groceries and invisible geoms reserved for a private planner model."""

    # Sets up the grocery scene
    def __init__(self, *, clutter: bool, controller_configs: dict):
        self.clutter = clutter
        super().__init__(
            DEFAULT_SCENE,
            [],
            CAMERA,
            render=True,
            controller_configs=controller_configs,
        )

    # Creates the grocery objects
    def _make_objects(self):
        objects = [factory(name=label) for label, factory in OBJECTS.items()]
        if self.clutter:
            objects.append(CerealObject(name="cereal"))
        return objects

    # Adds hidden shapes for planning
    def _load_model(self):
        super()._load_model()
        for index in range(PROXY_COUNT):
            body = SubElement(
                self.model.worldbody,
                "body",
                name=f"vision_proxy_{index}",
                mocap="true",
                pos=f"0 0 {-2 - index}",
            )
            SubElement(
                body,
                "geom",
                name=f"vision_collision_{index}",
                type="box",
                size="0.05 0.05 0.05",
                contype="0",
                conaffinity="0",
                rgba="0 0 0 0",
            )

    # Places objects and picks one to move
    def initial_scene(
        self, seed: int, moved: str
    ) -> tuple[dict[str, Pose], dict[str, Pose]]:
        rng = np.random.default_rng(seed)
        homes = dict(zip(OBJECTS, ([-0.135, 0.135], [0.015, -0.17], [0.015, 0.075])))
        if self.clutter:
            homes.update(bread=[0.015, -0.055], cereal=[0.012, 0.112])
        destinations = {
            "can": [0.155, 0.09],
            "lemon": [0.145, -0.035],
            "bread": [0.14, 0.22],
        }
        before = {}
        for obj in self.objects:
            xy = np.asarray(homes[obj.name]) + rng.uniform(-0.012, 0.012, 2)
            z = TABLE_Z_M - obj.bottom_offset[2] + 0.001
            yaw = rng.uniform(-0.5, 0.5)
            if obj.name == "bread":
                yaw += np.pi / 2
            before[obj.name] = Pose(
                [*xy.tolist(), float(z)],
                [float(np.cos(yaw / 2)), 0, 0, float(np.sin(yaw / 2))],
            )
        after = before.copy()
        displaced = np.asarray(destinations[moved]) + rng.uniform(-0.012, 0.012, 2)
        after[moved] = replace(
            before[moved], position=[*displaced.tolist(), before[moved].position[2]]
        )
        return before, after

    # Takes a picture from the hand camera
    def wrist_rgbd(self) -> tuple[Observation, Calibration]:
        """Sample wrist pixels and their current robot-dependent camera pose."""
        frame = capture(
            self.sim,
            CAMERA,
            float(self.sim.data.time),
            depth=True,
            camera_name=WRIST_CAMERA,
        )
        calibration = calibration_from_camera(
            self.sim, CAMERA, camera_name=WRIST_CAMERA
        )
        return frame, calibration


# Opens the grocery scene and closes after
@contextmanager
def open_planning_scene(*, clutter=False):
    controller = load_composite_controller_config(robot="Panda")
    assert controller is not None, (
        "The pinned robosuite must provide a Panda controller"
    )
    controller["body_parts"]["right"].update(
        type="JOINT_POSITION",
        input_type="absolute",
        kp=180,
        qpos_limits=None,
    )
    env = PlanningTabletop(clutter=clutter, controller_configs=controller)
    try:
        env.reset()
        camera_id = env.sim.model.camera_name2id(WRIST_CAMERA)
        env.sim.model.cam_fovy[camera_id] = WRIST_FOVY_DEG
        yield env
    finally:
        env.close()

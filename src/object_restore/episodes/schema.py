"""Version 1 episode contract: world XYZ meters, seconds, unit WXYZ quaternions."""

import itertools
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

CONVENTIONS = "world_xyz_m; time_s; quaternion_wxyz; object_body_origin"
SAFE_GAP_M = 0.015


# Stores where an object is
@dataclass(frozen=True)
class Pose:
    position: list[float]
    quaternion: list[float]


# Stores what an object looks like
@dataclass(frozen=True)
class ObjectSpec:
    object_id: str
    observable_id: str
    geometry: str
    half_size_m: list[float]
    rgba: list[float]
    density_kg_m3: float
    friction: list[float]
    initial_pose: Pose
    final_pose: Pose


# Stores where an object is at a moment
@dataclass(frozen=True)
class Keyframe:
    time_s: float
    pose: Pose


# Stores the table settings
@dataclass(frozen=True)
class Scene:
    scene_id: str
    robot: str
    table_size_m: list[float]
    table_top_m: list[float]
    table_friction: list[float]
    timestep_s: float
    gravity_m_s2: list[float]
    integrator: int
    solver: int
    iterations: int
    tolerance: float


# Stores the camera settings
@dataclass(frozen=True)
class Camera:
    name: str
    position_m: list[float]
    quaternion_wxyz: list[float]
    fovy_deg: float
    width: int
    height: int


# Stores one full episode
@dataclass(frozen=True)
class Episode:
    schema_version: int
    generator_version: int
    episode_id: str
    seed: int
    conventions: str
    scene: Scene
    objects: list[ObjectSpec]
    moved_object_id: str
    trajectory: list[Keyframe]
    duration_s: float
    robot_joints_rad: dict[str, float]
    camera: Camera
    software: dict[str, str]
    generation_config: dict

    # Checks the episode is okay
    def validate(self) -> None:
        """Reject unsupported scenes and inconsistent or unsafe scripted trajectories."""
        if (self.schema_version, self.generator_version) != (1, 1):
            raise ValueError("Unsupported schema or generator version")
        if self.conventions != CONVENTIONS:
            raise ValueError("Unsupported coordinate conventions")
        if not self.episode_id or type(self.seed) is not int or self.seed < 0:
            raise ValueError("Episode ID and nonnegative integer seed are required")
        count = len(self.objects)
        if not 3 <= count <= 6 or len({o.object_id for o in self.objects}) != count:
            raise ValueError("Three to six uniquely identified objects are required")
        if len({o.observable_id for o in self.objects}) != count:
            raise ValueError("Observable identities must be unique")
        if self.moved_object_id not in {o.object_id for o in self.objects}:
            raise ValueError("Unknown displaced object")
        scene = self.scene
        if scene.scene_id != "tabletop_boxes_v1" or scene.robot != "Panda":
            raise ValueError("Unsupported scene or robot")
        vector(scene.table_size_m, 3, "table size", positive=True)
        vector(scene.table_top_m, 3, "table top")
        vector(scene.table_friction, 3, "table friction", positive=True)
        vector(scene.gravity_m_s2, 3, "gravity")
        if not math.isfinite(scene.timestep_s) or not 0 < scene.timestep_s <= 0.01:
            raise ValueError("Physics timestep must be in (0, 0.01] seconds")
        if not math.isfinite(self.duration_s) or self.duration_s <= 0:
            raise ValueError("Duration must be positive and finite")
        steps = self.duration_s / scene.timestep_s
        if not math.isclose(steps, round(steps), abs_tol=1e-8):
            raise ValueError("Duration must align with physics timestep")
        if not self.robot_joints_rad or not all(
            math.isfinite(v) for v in self.robot_joints_rad.values()
        ):
            raise ValueError("Finite robot joint positions are required")
        camera = self.camera
        validate_pose(Pose(camera.position_m, camera.quaternion_wxyz))
        if not 1 < camera.fovy_deg < 179 or not all(
            type(v) is int and 0 < v <= 4096 for v in (camera.width, camera.height)
        ):
            raise ValueError("Invalid camera dimensions or field of view")
        if camera.name != "agentview":
            raise ValueError("Version 1 supports the fixed agentview camera")
        if (
            scene.iterations <= 0
            or not math.isfinite(scene.tolerance)
            or scene.tolerance <= 0
        ):
            raise ValueError("Invalid solver parameters")
        if scene.integrator not in range(4) or scene.solver not in range(3):
            raise ValueError("Unsupported physics solver or integrator")

        for obj in self.objects:
            if obj.geometry != "primitive:box" or not obj.object_id.isidentifier():
                raise ValueError("Version 1 requires named primitive boxes")
            vector(obj.half_size_m, 3, "box size", positive=True)
            vector(obj.rgba, 4, "color")
            if any(v < 0 or v > 1 for v in obj.rgba) or obj.rgba[3] != 1:
                raise ValueError("Colors must be opaque RGBA in [0, 1]")
            vector(obj.friction, 3, "friction", positive=True)
            if not math.isfinite(obj.density_kg_m3) or obj.density_kg_m3 <= 0:
                raise ValueError("Density must be positive")
            validate_pose(obj.initial_pose)
            validate_pose(obj.final_pose)
            if (
                obj.object_id != self.moved_object_id
                and obj.initial_pose != obj.final_pose
            ):
                raise ValueError("Only the displaced object may change pose")

        if len(self.trajectory) < 4:
            raise ValueError("Trajectory needs initial, moving, and final periods")
        times = [frame.time_s for frame in self.trajectory]
        if not all(math.isfinite(t) for t in times) or any(
            b <= a for a, b in itertools.pairwise(times)
        ):
            raise ValueError("Keyframe times must be finite and strictly increasing")
        if times[0] != 0 or times[-1] != self.duration_s:
            raise ValueError("Keyframes must span the entire episode")
        moving = next(o for o in self.objects if o.object_id == self.moved_object_id)
        poses = [frame.pose for frame in self.trajectory]
        if poses[0] != moving.initial_pose or poses[-1] != moving.final_pose:
            raise ValueError("Trajectory endpoints disagree with recorded poses")
        if poses[0] != poses[1] or poses[-1] != poses[-2]:
            raise ValueError("Initial and final stationary periods are required")
        if np.linalg.norm(np.subtract(poses[0].position, poses[-1].position)) < 0.05:
            raise ValueError("Displacement must be at least 5 cm")
        for pose in poses:
            validate_pose(pose)
            if pose.quaternion != moving.initial_pose.quaternion:
                raise ValueError("Version 1 trajectories preserve orientation")

        # Bounding circles conservatively cover boxes at every yaw. Segment checks
        # cover the entire continuous trajectory, not only its keyframes.
        for obj in self.objects:
            for pose in (obj.initial_pose, obj.final_pose):
                validate_placement(scene, obj, pose)
            if obj.object_id != moving.object_id:
                continue
            for pose in poses:
                validate_placement(scene, obj, pose)
        stationary = [o for o in self.objects if o.object_id != moving.object_id]
        for index, obj in enumerate(stationary):
            for other in stationary[index + 1 :]:
                check_segment_clearance(obj.initial_pose, obj.initial_pose, obj, other)
            for start, end in itertools.pairwise(poses):
                check_segment_clearance(start, end, moving, obj, self.margin())

    # Gets the allowed gap between objects
    def margin(self) -> float:
        near = self.generation_config.get("near_m")
        return SAFE_GAP_M if near is None else min(SAFE_GAP_M, near)

    # Finds the closest gap between objects on the path
    def closest_gap(self) -> float:
        moving = next(o for o in self.objects if o.object_id == self.moved_object_id)
        poses = [frame.pose for frame in self.trajectory]
        return min(
            segment_gap(start, end, moving, other)
            for other in self.objects
            if other is not moving
            for start, end in itertools.pairwise(poses)
        )

    # Saves the episode to a file
    def save(self, path: Path) -> None:
        self.validate()
        with path.open("x") as stream:
            stream.write(canonical_json(asdict(self)))

    # Loads an episode from a file
    @classmethod
    def load(cls, path: Path) -> "Episode":
        data = json.loads(path.read_text())
        objects = [
            ObjectSpec(
                **{
                    k: v
                    for k, v in obj.items()
                    if k not in ("initial_pose", "final_pose")
                },
                initial_pose=Pose(**obj["initial_pose"]),
                final_pose=Pose(**obj["final_pose"]),
            )
            for obj in data.pop("objects")
        ]
        trajectory = [
            Keyframe(time_s=frame["time_s"], pose=Pose(**frame["pose"]))
            for frame in data.pop("trajectory")
        ]
        episode = cls(
            **{k: v for k, v in data.items() if k not in ("scene", "camera")},
            objects=objects,
            trajectory=trajectory,
            scene=Scene(**data["scene"]),
            camera=Camera(**data["camera"]),
        )
        episode.validate()
        return episode


# Turns data into saved text
def canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n"


# Checks a list of numbers
def vector(values: list[float], length: int, name: str, *, positive=False) -> None:
    if len(values) != length or not all(math.isfinite(v) for v in values):
        raise ValueError(f"{name} requires {length} finite values")
    if positive and any(v <= 0 for v in values):
        raise ValueError(f"{name} must be positive")


# Checks an object position
def validate_pose(pose: Pose) -> None:
    vector(pose.position, 3, "position")
    vector(pose.quaternion, 4, "quaternion")
    if not math.isclose(float(np.linalg.norm(pose.quaternion)), 1, abs_tol=1e-8):
        raise ValueError("Quaternion must be normalized (WXYZ)")


# Checks an object fits on the table
def validate_placement(scene: Scene, obj: ObjectSpec, pose: Pose) -> None:
    radius = math.hypot(*obj.half_size_m[:2])
    if any(
        abs(pose.position[i] - scene.table_top_m[i]) + radius + 0.02
        >= scene.table_size_m[i] / 2
        for i in (0, 1)
    ):
        raise ValueError("Object footprint leaves the tabletop safety margin")
    expected_z = scene.table_top_m[2] + obj.half_size_m[2]
    if not math.isclose(pose.position[2], expected_z, abs_tol=1e-8):
        raise ValueError("Box must rest on table")
    if abs(pose.quaternion[1]) > 1e-8 or abs(pose.quaternion[2]) > 1e-8:
        raise ValueError("Version 1 supports upright boxes only")


# Checks the path does not hit objects
def check_segment_clearance(
    start: Pose,
    end: Pose,
    moving: ObjectSpec,
    other: ObjectSpec,
    margin: float = SAFE_GAP_M,
) -> None:
    if segment_gap(start, end, moving, other) <= margin:
        raise ValueError("Object trajectory overlaps another object's safety margin")


# Finds the gap between objects along one path segment
def segment_gap(start: Pose, end: Pose, moving: ObjectSpec, other: ObjectSpec) -> float:
    a, b = np.array(start.position[:2]), np.array(end.position[:2])
    point = np.array(other.initial_pose.position[:2])
    delta = b - a
    fraction = (
        float(np.clip((point - a) @ delta / (delta @ delta), 0, 1))
        if np.any(delta)
        else 0
    )
    distance = np.linalg.norm(point - (a + fraction * delta))
    radii = math.hypot(*moving.half_size_m[:2]) + math.hypot(*other.half_size_m[:2])
    return float(distance - radii)

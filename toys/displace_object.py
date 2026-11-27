"""Teleport one can inside built-in PickPlace and capture a settled RGB-D pair."""

import argparse
import time
from collections.abc import Iterator
from contextlib import contextmanager
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

import glfw
import mujoco.viewer
import numpy as np
import robosuite as suite
from PIL import Image, ImageDraw

ANIMATION_SPEED_M_S = 0.12
ANIMATION_FPS = 30


# Shows two camera views together
class SideBySideViewer:
    """Draw external and wrist cameras from one state in a single GLFW window."""

    # Opens the two view window
    def __init__(self, env, advance: Event) -> None:
        self.model = env.sim.model._model
        self.data = env.sim.data._data
        self.advance = advance
        self.context = None

        if not glfw.init():
            raise RuntimeError("Could not initialize GLFW for the dual-camera view")

        glfw.window_hint(glfw.VISIBLE, glfw.TRUE)
        self.window = glfw.create_window(
            1280, 480, "PickPlace - External | Robot wrist", None, None
        )
        if not self.window:
            glfw.terminate()
            raise RuntimeError("Could not create the dual-camera window")

        try:
            glfw.make_context_current(self.window)
            glfw.swap_interval(1)
            self.context = mujoco.MjrContext(
                self.model, mujoco.mjtFontScale.mjFONTSCALE_150
            )
            self.scene = mujoco.MjvScene(self.model, maxgeom=10000)
            self.options = mujoco.MjvOption()
            self.options.geomgroup[0] = 0
            self.options.geomgroup[1] = 1

            self.external = mujoco.MjvCamera()
            self.external.lookat[:] = [0.1, 0, 0.85]
            self.external.distance = 1.7
            self.external.azimuth = 180
            self.external.elevation = -40

            self.wrist = mujoco.MjvCamera()
            self.wrist.type = mujoco.mjtCamera.mjCAMERA_FIXED
            self.wrist.fixedcamid = env.sim.model.camera_name2id("robot0_eye_in_hand")

            self.cursor = glfw.get_cursor_pos(self.window)
            glfw.set_key_callback(self.window, self.on_key)
            glfw.set_cursor_pos_callback(self.window, self.on_cursor)
            glfw.set_scroll_callback(self.window, self.on_scroll)
        except Exception:
            self.close()
            raise

    # Handles key presses
    def on_key(self, window, key, _scancode, action, _mods) -> None:
        if action == glfw.PRESS:
            if key == glfw.KEY_ENTER:
                self.advance.set()
            elif key == glfw.KEY_ESCAPE:
                glfw.set_window_should_close(window, True)

    # Handles mouse dragging
    def on_cursor(self, window, x: float, y: float) -> None:
        previous_x, previous_y = self.cursor
        self.cursor = (x, y)
        width, height = glfw.get_window_size(window)
        if (
            x < width / 2
            and glfw.get_mouse_button(window, glfw.MOUSE_BUTTON_LEFT) == glfw.PRESS
        ):
            mujoco.mjv_moveCamera(
                self.model,
                mujoco.mjtMouse.mjMOUSE_ROTATE_V,
                (x - previous_x) / max(height, 1),
                (y - previous_y) / max(height, 1),
                self.scene,
                self.external,
            )

    # Handles mouse scrolling
    def on_scroll(self, window, _x_offset, y_offset: float) -> None:
        x, _ = glfw.get_cursor_pos(window)
        width, _ = glfw.get_window_size(window)
        if x < width / 2:
            mujoco.mjv_moveCamera(
                self.model,
                mujoco.mjtMouse.mjMOUSE_ZOOM,
                0,
                -0.05 * y_offset,
                self.scene,
                self.external,
            )

    # Checks the window is open
    def is_running(self) -> bool:
        return self.window is not None and not glfw.window_should_close(self.window)

    # Draws both camera views
    def sync(self, *, state_only: bool = True, save_path: Path | None = None) -> None:
        """Draw both cameras without modifying physics; match native viewer calls."""
        window = self.window
        if window is None:
            return

        assert self.context is not None, "Live dual-camera window has no render context"

        glfw.make_context_current(window)
        width, height = glfw.get_framebuffer_size(window)
        if width > 1 and height > 0:
            mujoco.mjr_rectangle(
                mujoco.MjrRect(0, 0, width, height), 0.03, 0.03, 0.03, 1
            )
            pane_width = width // 2
            # Preserve 4:3 camera framing even when the user resizes the window.
            image_width = min(pane_width, height * 4 // 3)
            image_height = image_width * 3 // 4
            for column, (camera, label) in enumerate(
                ((self.external, "External"), (self.wrist, "Robot wrist"))
            ):
                viewport = mujoco.MjrRect(
                    column * pane_width + (pane_width - image_width) // 2,
                    (height - image_height) // 2,
                    image_width,
                    image_height,
                )
                mujoco.mjv_updateScene(
                    self.model,
                    self.data,
                    self.options,
                    None,
                    camera,
                    mujoco.mjtCatBit.mjCAT_ALL,
                    self.scene,
                )
                mujoco.mjr_render(viewport, self.scene, self.context)
                mujoco.mjr_overlay(
                    mujoco.mjtFont.mjFONT_NORMAL,
                    mujoco.mjtGridPos.mjGRID_TOPLEFT,
                    viewport,
                    label,
                    "Enter: move / finish",
                    self.context,
                )
            if save_path is not None:
                pixels = np.empty((height, width, 3), dtype=np.uint8)
                mujoco.mjr_readPixels(
                    pixels, None, mujoco.MjrRect(0, 0, width, height), self.context
                )
                save_path.parent.mkdir(parents=True, exist_ok=True)
                Image.fromarray(pixels[::-1]).save(save_path)
            glfw.swap_buffers(window)
        glfw.poll_events()

    # Closes the window
    def close(self) -> None:
        if self.window is not None:
            glfw.make_context_current(self.window)
            if self.context is not None:
                self.context.free()
                self.context = None
            glfw.destroy_window(self.window)
            self.window = None
            glfw.terminate()


# Lets objects rest and checks movement
def settle(env, obj, fixed_robot_joints: dict[str, float]) -> tuple[float, float]:
    """Settle for two seconds; return windowed drift in meters and rotation in radians."""
    sim = env.sim
    steps = round(2.0 / sim.model.opt.timestep)
    tail_steps = round(0.2 / sim.model.opt.timestep)
    tail_poses = []

    sim.data.ctrl[:] = 0
    for step in range(steps):
        sim.step()
        # No robot actions: constrain its pose while free objects settle.
        for name, position in fixed_robot_joints.items():
            sim.data.set_joint_qpos(name, position)
            sim.data.set_joint_qvel(name, 0.0)

        if step >= steps - tail_steps:
            tail_poses.append(sim.data.get_joint_qpos(obj.joints[0]).copy())

    sim.forward()
    if not np.isfinite(sim.data.qpos).all() or not np.isfinite(sim.data.qvel).all():
        raise RuntimeError("Non-finite simulator state")

    # Mesh contacts have small solver jitter: check pose over a time window,
    # rather than treating a single instantaneous velocity as proof of rest.
    poses = np.stack(tail_poses)
    drift_m = np.linalg.norm(poses[:, :3] - poses[0, :3], axis=1).max()
    rotation_rad = (
        2 * np.arccos(np.clip(np.abs(poses[:, 3:] @ poses[0, 3:]), 0, 1)).max()
    )
    if drift_m > 0.0005 or rotation_rad > 0.01:
        raise RuntimeError("Can did not stabilize within 0.5 mm / 0.01 rad over 0.2 s")

    return float(drift_m), float(rotation_rad)


# Checks the can fits in the bin
def check_placement(env, obj, position_m: np.ndarray) -> None:
    """Require clearance inside the source bin and from other object footprints."""
    radius_m = np.linalg.norm(obj.get_bounding_box_half_size()[:2])
    # BinsArena walls extend 1 cm inward; keep an additional 1 cm clearance.
    if np.any(
        np.abs(position_m[:2] - env.bin1_pos[:2]) + radius_m + 0.02
        >= env.bin_size[:2] / 2
    ):
        raise RuntimeError("Can footprint is too close to the source-bin walls")

    for other in env.objects:
        if other.name == obj.name:
            continue

        other_position = env.sim.data.get_body_xpos(other.root_body)
        other_radius_m = np.linalg.norm(other.get_bounding_box_half_size()[:2])
        if (
            np.linalg.norm(position_m[:2] - other_position[:2])
            <= radius_m + other_radius_m + 0.01
        ):
            raise RuntimeError(f"Can footprint is too close to {other.name}")


# Takes color and distance pictures
def capture(env, camera_name: str = "agentview") -> tuple[np.ndarray, np.ndarray]:
    """Render current state directly, avoiding cached environment observations."""
    if not env.has_offscreen_renderer:
        # Under mjpython, robosuite's hidden GLFW window violates Cocoa's main-
        # thread rule. Native MuJoCo uses CGL and returns upright metric depth.
        env.sim.model.vis.global_.offwidth = 960
        env.sim.model.vis.global_.offheight = 720
        with mujoco.Renderer(env.sim.model._model, height=720, width=960) as renderer:
            renderer.update_scene(env.sim.data._data, camera=camera_name)
            rgb = renderer.render().copy()
            renderer.enable_depth_rendering()
            depth_m = renderer.render().copy()
        if rgb.std() <= 1 or not np.isfinite(depth_m).all() or np.any(depth_m <= 0):
            raise RuntimeError("Invalid native RGB-D capture")
        return rgb, depth_m
    rgb, depth_buffer = env.sim.render(
        width=960, height=720, camera_name=camera_name, depth=True
    )
    if rgb.shape != (720, 960, 3) or rgb.dtype != np.uint8 or rgb.std() <= 1:
        raise RuntimeError("Expected a nonblank RGB frame")
    if (
        not np.isfinite(depth_buffer).all()
        or np.any(depth_buffer < 0)
        or np.any(depth_buffer > 1)
    ):
        raise RuntimeError("Expected finite normalized depth in [0, 1]")
    # robosuite's get_real_depth_map formula, without its optional h5py import.
    extent = env.sim.model.stat.extent
    near_m = env.sim.model.vis.map.znear * extent
    far_m = env.sim.model.vis.map.zfar * extent
    depth_m = near_m / (1 - depth_buffer * (1 - near_m / far_m))
    if not np.isfinite(depth_m).all() or np.any(depth_m <= 0):
        raise RuntimeError("Expected positive metric depth")
    return rgb[::-1].copy(), depth_m[::-1].copy()


# Waits while the user looks around
def inspect_scene(window, advance: Event, message: str) -> bool:
    """Keep camera interaction responsive without advancing physics."""
    advance.clear()
    print(message, flush=True)
    while window.is_running() and not advance.is_set():
        window.sync(state_only=True)
        time.sleep(0.02)
    return window.is_running()


# Shows the can moving
def animate_displacement(env, obj, target_pose: np.ndarray, window) -> bool:
    """Show direct state edits along a checked route in this fixed seeded scene."""
    pose = env.sim.data.get_joint_qpos(obj.joints[0]).copy()

    # A straight line crosses Bread. Go around the open edge of the source bin.
    # These are hand-picked waypoints for seed 42, not a motion planner.
    waypoints = [
        pose[:2].copy(),
        np.array([-0.02, pose[1]]),
        np.array([-0.02, -0.438]),
        np.array([target_pose[0], -0.438]),
        target_pose[:2],
    ]

    frames = []
    for start, end in pairwise(waypoints):
        duration_s = np.linalg.norm(end - start) / ANIMATION_SPEED_M_S
        frame_count = max(1, int(np.ceil(duration_s * ANIMATION_FPS)))
        frames.extend(np.linspace(start, end, frame_count + 1)[1:])

    # Validate the whole sampled route before editing any state.
    for xy in frames:
        check_placement(env, obj, np.array([*xy, pose[2]]))

    print(
        f"Moving the can along the tabletop at approximately {ANIMATION_SPEED_M_S} m/s...",
        flush=True,
    )
    for xy in frames:
        if not window.is_running():
            return False

        frame_started = time.monotonic()
        pose[:2] = xy
        env.sim.data.set_joint_qpos(obj.joints[0], pose)
        env.sim.data.set_joint_qvel(obj.joints[0], np.zeros(6))
        env.sim.forward()
        window.sync(state_only=True)
        time.sleep(max(0, 1 / ANIMATION_FPS - (time.monotonic() - frame_started)))

    print(
        f"Displayed {len(frames)} intermediate poses at up to {ANIMATION_FPS} frames/s",
        flush=True,
    )
    return True


# Reads the command options
def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse and validate command-line options before opening simulator resources."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Inspect before/after in the native viewer",
    )
    camera_mode = parser.add_mutually_exclusive_group()
    camera_mode.add_argument(
        "--egocentric",
        action="store_true",
        help="View and capture from the Panda wrist camera",
    )
    camera_mode.add_argument(
        "--side-by-side",
        action="store_true",
        help="Show synchronized external and wrist views",
    )
    arguments = parser.parse_args(argv)
    if arguments.side_by_side and not arguments.interactive:
        parser.error(
            "--side-by-side requires --interactive (use toys/viewer.py --displace --side-by-side)"
        )
    return arguments


# Moves the can and checks it
def displace_can(
    env,
    obj,
    target_pose: np.ndarray,
    position_a_m: np.ndarray,
    fixed_robot_joints: dict[str, float],
) -> tuple[np.ndarray, tuple[float, float]]:
    """Edit MuJoCo state, settle, and validate; perform no UI or file/terminal I/O."""
    sim = env.sim
    check_placement(env, obj, target_pose[:3])

    sim.data.set_joint_qpos(obj.joints[0], target_pose)
    sim.data.set_joint_qvel(obj.joints[0], np.zeros(6))
    sim.forward()
    stability = settle(env, obj, fixed_robot_joints)

    position_b_m = sim.data.get_body_xpos(obj.root_body).copy()
    check_placement(env, obj, position_b_m)
    if abs(position_b_m[2] - position_a_m[2]) > 0.002:
        raise RuntimeError("Can did not remain at its original tabletop height")
    if np.linalg.norm(position_b_m[:2] - target_pose[:2]) > 0.002:
        raise RuntimeError("Can drifted more than 2 mm from the requested position")

    can_geoms = {sim.model.geom_name2id(name) for name in obj.contact_geoms}
    bin_body = sim.model.body_name2id("bin1")
    floor_geom = sim.model.body_geomadr[bin_body]
    supported = False
    for contact in sim.data.contact[: sim.data.ncon]:
        if contact.geom1 in can_geoms or contact.geom2 in can_geoms:
            other_geom = contact.geom2 if contact.geom1 in can_geoms else contact.geom1
            if other_geom != floor_geom or contact.dist < -0.001:
                raise RuntimeError("Can has an unexpected collision or penetration")
            supported = True
    if not supported:
        raise RuntimeError("Can is not supported by the source-bin floor")

    for name, position in fixed_robot_joints.items():
        if sim.data.get_joint_qpos(name) != position:
            raise RuntimeError("Robot joint pose changed")

    return position_b_m, stability


# Saves color and distance pictures
def save_observations(
    output: Path,
    before: tuple[np.ndarray, np.ndarray],
    after: tuple[np.ndarray, np.ndarray],
) -> None:
    """Stage RGB-D exports, then publish with an INCOMPLETE checkpoint.

    Constant depth maps produce white previews. If publication fails, INCOMPLETE
    remains in the output directory: its contents must not be used as a complete
    observation pair. A successful retry replaces all exports and clears it.
    """
    before_rgb, before_depth_m = before
    after_rgb, after_depth_m = after
    for depth_m in (before_depth_m, after_depth_m):
        if depth_m.size == 0 or not np.isfinite(depth_m).all() or np.any(depth_m <= 0):
            raise ValueError("Depth maps must contain finite positive depths in meters")

    near_m = min(before_depth_m.min(), after_depth_m.min())
    far_m = max(before_depth_m.max(), after_depth_m.max())

    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output, prefix=".observations-") as directory:
        staging = Path(directory)
        for label, rgb, depth_m in (
            ("before", before_rgb, before_depth_m),
            ("after", after_rgb, after_depth_m),
        ):
            Image.fromarray(rgb).save(staging / f"{label}_rgb.png")
            np.save(staging / f"{label}_depth_m.npy", depth_m)

            if far_m == near_m:
                gray = np.full(depth_m.shape, 255, dtype=np.uint8)
            else:
                gray = np.rint(
                    255 * (1 - (depth_m - near_m) / (far_m - near_m))
                ).astype(np.uint8)
            Image.fromarray(gray).save(staging / f"{label}_depth.png")

        comparison = Image.new("RGB", (1920, 752), "white")
        comparison.paste(Image.fromarray(before_rgb), (0, 32))
        comparison.paste(Image.fromarray(after_rgb), (960, 32))
        draw = ImageDraw.Draw(comparison)
        draw.text((12, 10), "Before - Can at A", fill="black")
        draw.text((972, 10), "After - Can at B", fill="black")
        comparison.save(staging / "comparison.png")

        # Each replacement is atomic; the checkpoint covers the multi-file update.
        checkpoint = output / "INCOMPLETE"
        checkpoint.write_text("Observation export interrupted; rerun the experiment.\n")
        for export in staging.iterdir():
            export.replace(output / export.name)
        checkpoint.unlink()


# Prints how far the can moved
def print_summary(
    position_a_m: np.ndarray, position_b_m: np.ndarray, output: Path
) -> None:
    """Report the verified world-frame displacement and saved output directory."""
    displacement_m = position_b_m - position_a_m
    print("PickPlace / Panda: Can body positions in world meters")
    print(f"A: {position_a_m.round(6)}")
    print(f"B: {position_b_m.round(6)}")
    print(
        f"B - A: {displacement_m.round(6)}; distance={np.linalg.norm(displacement_m):.6f} m"
    )
    print(
        "Verified: settled, floor-supported, clear of objects/walls; robot pose unchanged"
    )
    print(f"Saved RGB, metric depth (.npy), depth previews, and comparison to {output}")


# Opens the viewer and closes after
@contextmanager
def open_viewer(
    env, advance: Event, *, interactive: bool, egocentric: bool, side_by_side: bool
) -> Iterator[mujoco.viewer.Handle | SideBySideViewer | None]:
    """Own viewer creation, camera configuration, and cleanup, including failures."""
    if not interactive:
        yield None
        return

    window = None
    try:
        if side_by_side:
            window = SideBySideViewer(env, advance)
        else:
            sim = env.sim
            scene_state = sim.get_state()

            # Starts the move on Enter
            def on_key(key: int) -> None:
                if key == glfw.KEY_ENTER:
                    advance.set()

            window = mujoco.viewer.launch_passive(
                sim.model._model,
                sim.data._data,
                key_callback=on_key,
                show_left_ui=not egocentric,
                show_right_ui=not egocentric,
            )
            # The native viewer initializes data on load; preserve our episode.
            sim.set_state(scene_state)
            sim.forward()
            with window.lock():
                window.opt.geomgroup[0] = 0
                window.opt.geomgroup[1] = 1
                window.cam.lookat[:] = [0.1, 0, 0.85]
                window.cam.distance = 1.7
                window.cam.azimuth = 180
                window.cam.elevation = -40
                if egocentric:
                    window.cam.type = mujoco.mjtCamera.mjCAMERA_FIXED
                    window.cam.fixedcamid = sim.model.camera_name2id(
                        "robot0_eye_in_hand"
                    )
        yield window
    finally:
        if window is not None:
            window.close()


# Prints how still objects are
def print_settling(stability: tuple[float, float]) -> None:
    """Format measured pose stability without making the simulation print."""
    drift_m, rotation_rad = stability
    print(
        f"Settled 2 s: last 0.2 s drift={drift_m:.6f} m, rotation={rotation_rad:.6f} rad"
    )


# Runs the full can moving experiment
def run_experiment(*, interactive: bool, egocentric: bool, side_by_side: bool) -> None:
    """Orchestrate simulator, viewing, capture, and reporting with explicit options."""
    camera_name = "robot0_eye_in_hand" if egocentric else "agentview"
    output = Path(__file__).resolve().parents[1] / "outputs" / "displacement"
    if egocentric:
        output = output / camera_name

    advance = Event()
    env = suite.make(
        env_name="PickPlace",
        robots="Panda",
        has_renderer=False,
        has_offscreen_renderer=not interactive,
        use_camera_obs=False,
        seed=42,
    )
    try:
        env.reset()
        sim = env.sim
        if egocentric or side_by_side:
            # Keep the wrist mount; widen only the lens to cover the bin/route.
            sim.model.cam_fovy[sim.model.camera_name2id("robot0_eye_in_hand")] = 100

        obj = next(obj for obj in env.objects if obj.name == "Can")
        robot = env.robots[0]
        joint_names = robot.robot_model.joints + robot.gripper["right"].joints
        fixed_robot_joints = {
            name: float(sim.data.get_joint_qpos(name)) for name in joint_names
        }

        print_settling(settle(env, obj, fixed_robot_joints))
        position_a_m = sim.data.get_body_xpos(obj.root_body).copy()
        before = capture(env, camera_name)
        with open_viewer(
            env,
            advance,
            interactive=interactive,
            egocentric=egocentric,
            side_by_side=side_by_side,
        ) as window:
            if isinstance(window, SideBySideViewer):
                window.sync(save_path=output / "side_by_side_before.png")
                prompt = "BEFORE: external left, wrist right. Press Enter to watch both views move."
            else:
                prompt = "BEFORE: inspect with the mouse; press Enter in the viewer to move the can. Close to cancel."
                if interactive:
                    print(f"Live camera: {camera_name}", flush=True)
            if window is not None and not inspect_scene(window, advance, prompt):
                return

            # Preserve quaternion and settled height; change world-frame x/y.
            target_pose = sim.data.get_joint_qpos(obj.joints[0]).copy()
            target_pose[:2] = env.bin1_pos[:2] + [0.12, -0.16]
            check_placement(env, obj, target_pose[:3])

            if window is not None and not animate_displacement(
                env, obj, target_pose, window
            ):
                return

            position_b_m, stability = displace_can(
                env, obj, target_pose, position_a_m, fixed_robot_joints
            )
            print_settling(stability)
            after = capture(env, camera_name)

            save_observations(output, before, after)
            if isinstance(window, SideBySideViewer):
                window.sync(save_path=output / "side_by_side_after.png")
            print_summary(position_a_m, position_b_m, output)
            if window is not None:
                inspect_scene(
                    window,
                    advance,
                    "AFTER: inspect the displaced can. Press Enter or close the viewer to finish.",
                )
    finally:
        env.close()


# Starts the can moving experiment
def main() -> None:
    """Translate CLI options into the experiment's explicit inputs."""
    arguments = parse_arguments()
    run_experiment(
        interactive=arguments.interactive,
        egocentric=arguments.egocentric,
        side_by_side=arguments.side_by_side,
    )


if __name__ == "__main__":
    main()

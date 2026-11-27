"""Verify the seeded tabletop route using real physics without a viewer."""

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

import numpy as np
import robosuite as suite
from PIL import Image

from toys.displace_object import (
    SideBySideViewer,
    animate_displacement,
    displace_can,
    open_viewer,
    parse_arguments,
    run_experiment,
    save_observations,
    settle,
)


# Tests moving the can
class DisplacementTests(unittest.TestCase):
    # Tests the route avoids objects
    def test_visible_route_avoids_contacts_and_keeps_robot_fixed(self) -> None:
        env = suite.make(
            "PickPlace",
            robots="Panda",
            has_renderer=False,
            has_offscreen_renderer=False,
            use_camera_obs=False,
            seed=42,
        )
        try:
            env.reset()
            obj = next(obj for obj in env.objects if obj.name == "Can")
            robot = env.robots[0]
            joint_names = robot.robot_model.joints + robot.gripper["right"].joints
            frozen = {
                name: float(env.sim.data.get_joint_qpos(name)) for name in joint_names
            }
            settle(env, obj, frozen)
            start = env.sim.data.get_joint_qpos(obj.joints[0]).copy()
            target = start.copy()
            target[:2] = env.bin1_pos[:2] + [0.12, -0.16]
            poses = [start]
            can_geoms = {env.sim.model.geom_name2id(name) for name in obj.contact_geoms}
            floor = env.sim.model.body_geomadr[env.sim.model.body_name2id("bin1")]

            # Checks each picture for bumps
            def inspect_frame(**_kwargs) -> None:
                poses.append(env.sim.data.get_joint_qpos(obj.joints[0]).copy())
                for contact in env.sim.data.contact[: env.sim.data.ncon]:
                    if contact.geom1 in can_geoms or contact.geom2 in can_geoms:
                        other = (
                            contact.geom2
                            if contact.geom1 in can_geoms
                            else contact.geom1
                        )
                        self.assertEqual(other, floor)
                        self.assertGreaterEqual(contact.dist, -0.001)

            window = SimpleNamespace(is_running=lambda: True, sync=inspect_frame)
            with patch("toys.displace_object.time.sleep"):
                self.assertTrue(animate_displacement(env, obj, target, window))

            self.assertGreater(len(poses), 100)
            np.testing.assert_allclose(poses[-1], target)
            distances = np.linalg.norm(np.diff(np.stack(poses)[:, :3], axis=0), axis=1)
            self.assertLessEqual(distances.max(), 0.004001)
            for name, position in frozen.items():
                self.assertEqual(env.sim.data.get_joint_qpos(name), position)

            # The core finishes the same displacement without printing or saving.
            with redirect_stdout(io.StringIO()) as terminal:
                final_position, stability = displace_can(
                    env, obj, target, start[:3], frozen
                )
            self.assertEqual(terminal.getvalue(), "")
            np.testing.assert_allclose(final_position[:2], target[:2], atol=0.002)
            self.assertLessEqual(stability[0], 0.0005)
            self.assertLessEqual(stability[1], 0.01)

            invalid_target = target.copy()
            invalid_target[0] = 10
            state_before = env.sim.data.qpos.copy()
            with self.assertRaisesRegex(RuntimeError, "walls"):
                displace_can(env, obj, invalid_target, start[:3], frozen)
            np.testing.assert_array_equal(env.sim.data.qpos, state_before)
        finally:
            env.close()


# Tests the moving experiment options
class ExperimentBoundaryTests(unittest.TestCase):
    # Tests a closed viewer does nothing
    def test_closed_viewer_sync_does_not_call_glfw(self) -> None:
        window = SideBySideViewer.__new__(SideBySideViewer)
        window.window = None
        with patch("toys.displace_object.glfw.make_context_current") as bind_context:
            window.sync()
        bind_context.assert_not_called()

    # Tests bad options are rejected
    def test_argument_validation(self) -> None:
        arguments = parse_arguments(["--interactive", "--side-by-side"])
        self.assertTrue(arguments.interactive)
        self.assertTrue(arguments.side_by_side)
        self.assertFalse(arguments.egocentric)
        for flags in (["--side-by-side"], ["--egocentric", "--side-by-side"]):
            with self.subTest(flags=flags), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    parse_arguments(flags)
                self.assertEqual(error.exception.code, 2)

    # Tests saved pictures keep their data
    def test_save_observations_preserves_data_and_shared_depth_scale(self) -> None:
        before_rgb = np.full((720, 960, 3), [10, 20, 30], dtype=np.uint8)
        after_rgb = np.full((720, 960, 3), [40, 50, 60], dtype=np.uint8)
        before_depth = np.ones((720, 960), dtype=np.float32)
        after_depth = np.full((720, 960), 3, dtype=np.float32)
        with TemporaryDirectory() as directory:
            output = Path(directory) / "observations"
            save_observations(
                output, (before_rgb, before_depth), (after_rgb, after_depth)
            )

            np.testing.assert_array_equal(
                np.load(output / "before_depth_m.npy"), before_depth
            )
            np.testing.assert_array_equal(
                np.load(output / "after_depth_m.npy"), after_depth
            )
            with Image.open(output / "before_depth.png") as image:
                self.assertEqual(image.getextrema(), (255, 255))
            with Image.open(output / "after_depth.png") as image:
                self.assertEqual(image.getextrema(), (0, 0))
            with Image.open(output / "comparison.png") as image:
                self.assertEqual(image.size, (1920, 752))
                self.assertEqual(image.getpixel((0, 32)), (10, 20, 30))
                self.assertEqual(image.getpixel((960, 32)), (40, 50, 60))

    # Tests the viewer closes on errors
    def test_viewer_closes_when_camera_setup_fails(self) -> None:
        env = Mock()
        window = MagicMock()
        window.lock.return_value.__enter__.side_effect = RuntimeError(
            "camera setup failed"
        )
        with (
            patch(
                "toys.displace_object.mujoco.viewer.launch_passive", return_value=window
            ),
            self.assertRaisesRegex(RuntimeError, "camera setup failed"),
            open_viewer(
                env, Event(), interactive=True, egocentric=False, side_by_side=False
            ),
        ):
            self.fail("Viewer configuration should fail before yielding")
        window.close.assert_called_once()

    # Tests flat distance saves white pictures
    def test_constant_depth_exports_white_previews_without_numeric_errors(self) -> None:
        rgb = np.zeros((8, 8, 3), dtype=np.uint8)
        depth = np.full((8, 8), 2, dtype=np.float32)
        with TemporaryDirectory() as directory, np.errstate(all="raise"):
            output = Path(directory)
            save_observations(output, (rgb, depth), (rgb, depth))

            for label in ("before", "after"):
                with Image.open(output / f"{label}_depth.png") as image:
                    self.assertEqual(image.getextrema(), (255, 255))
            self.assertFalse((output / "INCOMPLETE").exists())

    # Tests bad distance pictures are rejected
    def test_invalid_depth_is_rejected_before_creating_output(self) -> None:
        rgb = np.zeros((8, 8, 3), dtype=np.uint8)
        depth = np.ones((8, 8), dtype=np.float32)
        for invalid_depth in (np.array([]), np.array([np.nan]), np.array([0.0])):
            with self.subTest(depth=invalid_depth), TemporaryDirectory() as directory:
                output = Path(directory) / "observations"
                with self.assertRaisesRegex(ValueError, "finite positive depths"):
                    save_observations(output, (rgb, depth), (rgb, invalid_depth))
                self.assertFalse(output.exists())

    # Tests failed saves keep old files
    def test_staging_failure_preserves_previous_exports(self) -> None:
        rgb = np.zeros((8, 8, 3), dtype=np.uint8)
        depth = np.ones((8, 8), dtype=np.float32)
        with TemporaryDirectory() as directory:
            output = Path(directory)
            save_observations(output, (rgb, depth), (rgb, depth))
            previous = {path.name: path.read_bytes() for path in output.iterdir()}

            with (
                patch("toys.displace_object.np.save", side_effect=OSError("disk full")),
                self.assertRaisesRegex(OSError, "disk full"),
            ):
                save_observations(output, (rgb + 1, depth), (rgb + 1, depth))

            self.assertEqual(
                {path.name: path.read_bytes() for path in output.iterdir()}, previous
            )

    # Tests failed saves can be retried
    def test_publication_failure_leaves_checkpoint_until_successful_retry(self) -> None:
        rgb = np.zeros((8, 8, 3), dtype=np.uint8)
        depth = np.ones((8, 8), dtype=np.float32)
        replace = Path.replace
        replacements = 0

        # Makes the second save fail
        def fail_after_first_export(source, target):
            nonlocal replacements
            replacements += 1
            if replacements == 2:
                raise OSError("publication failed")

            return replace(source, target)

        with TemporaryDirectory() as directory:
            output = Path(directory)
            with (
                patch.object(Path, "replace", new=fail_after_first_export),
                self.assertRaisesRegex(OSError, "publication failed"),
            ):
                save_observations(output, (rgb, depth), (rgb, depth))

            self.assertTrue((output / "INCOMPLETE").exists())
            self.assertFalse(any(output.glob(".observations-*")))

            save_observations(output, (rgb, depth), (rgb, depth))
            self.assertFalse((output / "INCOMPLETE").exists())
            self.assertEqual(len(list(output.iterdir())), 7)

    # Tests the simulator closes on errors
    def test_environment_closes_when_reset_fails(self) -> None:
        env = Mock()
        env.reset.side_effect = RuntimeError("reset failed")
        with (
            patch("toys.displace_object.suite.make", return_value=env),
            self.assertRaisesRegex(RuntimeError, "reset failed"),
        ):
            run_experiment(interactive=False, egocentric=False, side_by_side=False)
        env.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()

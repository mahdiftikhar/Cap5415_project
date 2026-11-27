"""Check demo failures and cleanup without requiring a simulator or window."""

import os
import runpy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from toys import viewer


# Tests the robot picture demo
class RenderFrameTests(unittest.TestCase):
    # Sets up a pretend simulator
    def setUp(self) -> None:
        self.suite = SimpleNamespace(make=Mock())
        script = Path(__file__).resolve().parents[1] / "toys" / "render_frame.py"
        with patch.dict(sys.modules, {"robosuite": self.suite}):
            self.main = runpy.run_path(str(script))["main"]

        self.suite.make.assert_not_called()
        self.environment = self.suite.make.return_value
        self.environment.action_dim = 7
        self.environment.sim.data.qpos = np.zeros(7)
        self.environment.step.return_value = (
            {"agentview_image": np.zeros((720, 960, 3), dtype=np.uint8)},
            0,
            False,
            {},
        )

    # Tests bad results stop and close
    def test_invalid_simulator_outputs_fail_and_close(self) -> None:
        cases = [
            (np.array([np.nan]), np.zeros((720, 960, 3)), "joint positions"),
            (np.zeros(7), np.zeros((720, 960, 3)), "camera frame"),
            (np.zeros(7), np.zeros((10, 10, 3)), "camera frame"),
        ]
        for joint_positions, frame, message in cases:
            with self.subTest(message=message, shape=frame.shape):
                self.environment.reset_mock()
                self.environment.sim.data.qpos = joint_positions
                self.environment.step.return_value = (
                    {"agentview_image": frame},
                    0,
                    False,
                    {},
                )
                with self.assertRaisesRegex(RuntimeError, message):
                    self.main()

                self.assertEqual(self.environment.step.call_count, 20)
                self.environment.close.assert_called_once()

    # Tests failed starts close the simulator
    def test_reset_failure_propagates_and_closes(self) -> None:
        self.environment.reset.side_effect = RuntimeError("reset failed")
        with self.assertRaisesRegex(RuntimeError, "reset failed"):
            self.main()

        self.environment.close.assert_called_once()


# Tests the viewer on macOS
class ViewerTests(unittest.TestCase):
    # Sets up the macOS tests
    def setUp(self) -> None:
        self.enterContext(patch.object(sys, "argv", ["viewer.py"]))
        self.enterContext(patch.object(sys, "platform", "darwin"))

    # Tests opening the moving viewer
    def test_displacement_handoff_uses_interactive_script(self) -> None:
        for camera_flags in ([], ["--egocentric"]):
            with (
                self.subTest(camera_flags=camera_flags),
                patch.object(viewer.shutil, "which", return_value="/demo/mjpython"),
                patch.object(
                    viewer.sysconfig, "get_config_var", return_value="/python/lib"
                ),
                patch.object(viewer.runpy, "run_path") as launch,
                patch.dict(os.environ),
                patch.object(sys, "argv", ["viewer.py", "--displace", *camera_flags]),
            ):
                viewer.main()

                script = Path(viewer.__file__).with_name("displace_object.py").resolve()
                self.assertEqual(
                    sys.argv, ["mjpython", str(script), "--interactive", *camera_flags]
                )
                self.assertEqual(os.environ["MUJOCO_GL"], "cgl")
                launch.assert_called_once_with("/demo/mjpython", run_name="__main__")

    # Tests a missing program changes nothing
    def test_missing_launcher_does_not_change_process_state(self) -> None:
        original_arguments = sys.argv[:]
        original_environment = os.environ.copy()
        with (
            patch.object(viewer.shutil, "which", return_value=None),
            self.assertRaisesRegex(FileNotFoundError, "uv sync --locked"),
        ):
            viewer.main()

        self.assertEqual(sys.argv, original_arguments)
        self.assertEqual(dict(os.environ), original_environment)

    # Tests the side by side viewer
    def test_side_by_side_handoff_uses_main_thread(self) -> None:
        with (
            patch.object(viewer.shutil, "which") as find_mjpython,
            patch.object(viewer.runpy, "run_path") as launch,
            patch.object(sys, "argv", ["viewer.py", "--displace", "--side-by-side"]),
        ):
            viewer.main()

            script = Path(viewer.__file__).with_name("displace_object.py").resolve()
            self.assertEqual(sys.argv, [str(script), "--interactive", "--side-by-side"])
            launch.assert_called_once_with(str(script), run_name="__main__")
            find_mjpython.assert_not_called()

    # Tests missing files stop the viewer
    def test_missing_library_directory_fails_before_launch(self) -> None:
        with (
            patch.object(viewer.shutil, "which", return_value="/demo/mjpython"),
            patch.object(viewer.sysconfig, "get_config_var", return_value=None),
            patch.object(viewer.runpy, "run_path") as launch,
            self.assertRaisesRegex(RuntimeError, "LIBDIR"),
        ):
            viewer.main()

        launch.assert_not_called()

    # Tests old settings are kept
    def test_handoff_preserves_existing_library_paths(self) -> None:
        with (
            patch.object(viewer.shutil, "which", return_value="/demo/mjpython"),
            patch.object(
                viewer.sysconfig, "get_config_var", return_value="/python/lib"
            ),
            patch.object(viewer.runpy, "run_path") as launch,
            patch.dict(os.environ, {"DYLD_FALLBACK_LIBRARY_PATH": "/existing/lib"}),
            patch.object(sys, "argv", ["viewer.py"]),
        ):
            viewer.main()

            self.assertEqual(
                os.environ["DYLD_FALLBACK_LIBRARY_PATH"],
                os.pathsep.join(["/python/lib", "/existing/lib"]),
            )
            self.assertEqual(
                sys.argv, ["mjpython", "-m", "robosuite.demos.demo_random_action"]
            )
            launch.assert_called_once_with("/demo/mjpython", run_name="__main__")


# Tests the viewer on Windows
class WindowsViewerTests(unittest.TestCase):
    # Sets up the Windows tests
    def setUp(self) -> None:
        self.enterContext(patch.object(sys, "platform", "win32"))
        self.which = self.enterContext(patch.object(viewer.shutil, "which"))
        self.enterContext(patch.dict(os.environ))

    # Tests the demo opens
    def test_demo_runs(self) -> None:
        with (
            patch.object(sys, "argv", ["viewer.py"]),
            patch.object(viewer.runpy, "run_module") as launch,
        ):
            viewer.main()

            launch.assert_called_once_with(
                "robosuite.demos.demo_random_action",
                run_name="__main__",
                alter_sys=True,
            )
        self.which.assert_not_called()
        self.assertNotIn("DYLD_FALLBACK_LIBRARY_PATH", os.environ)

    # Tests the moving viewer opens
    def test_displace_runs(self) -> None:
        script = Path(viewer.__file__).with_name("displace_object.py").resolve()
        env_before = os.environ.copy()
        for camera_flags in ([], ["--egocentric"]):
            with (
                self.subTest(camera_flags=camera_flags),
                patch.object(viewer.runpy, "run_path") as launch,
                patch.object(sys, "argv", ["viewer.py", "--displace", *camera_flags]),
            ):
                viewer.main()

                self.assertEqual(
                    sys.argv, [str(script), "--interactive", *camera_flags]
                )
                launch.assert_called_once_with(str(script), run_name="__main__")
        self.which.assert_not_called()
        self.assertEqual(dict(os.environ), env_before)


if __name__ == "__main__":
    unittest.main()

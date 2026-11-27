"""Camera-only contracts and interrupted cache handling without a window server."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from object_restore.observations.camera import (
    Calibration,
    Observation,
    ObservationWriter,
    calibration_from_camera,
    capture,
    load_observations,
    prepare_observation_directory,
)
from object_restore.simulation.environment import DEFAULT_CAMERA


# Tests saving camera pictures
class ObservationTests(unittest.TestCase):
    # Creates test camera pictures
    def setUp(self):
        self.rgb = np.tile(np.array([20, 100, 240], dtype=np.uint8), (480, 640, 1))
        self.calibration = Calibration(640, 480, np.eye(3).tolist(), np.eye(4).tolist())
        self.observation = Observation(
            0, self.rgb, np.ones((480, 640), dtype=np.float32)
        )

    # Tests saving and loading pictures
    def test_roundtrip_pixels_depth_timestamps_and_exclusive_cache(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "cache"
            with (
                patch(
                    "object_restore.observations.camera.capture",
                    return_value=self.observation,
                ),
                patch(
                    "object_restore.observations.camera.calibration_from_camera",
                    return_value=self.calibration,
                ),
                ObservationWriter(
                    output, DEFAULT_CAMERA, 15, depth=True, video=False
                ) as writer,
            ):
                writer.record(Mock(), 0)
                writer.record(Mock(), 0.068)
            calibration, observations = load_observations(output)
            self.assertEqual(calibration, self.calibration)
            frames = list(observations)
            self.assertEqual([frame.timestamp_s for frame in frames], [0, 0.068])
            np.testing.assert_array_equal(frames[0].rgb, self.rgb)
            depth = frames[0].depth_m
            assert depth is not None, "RGB-D cache lost depth during roundtrip"
            np.testing.assert_array_equal(depth, np.ones((480, 640)))
            self.assertFalse((output / "INCOMPLETE").exists())
            with (
                self.assertRaises(FileExistsError),
                ObservationWriter(output, DEFAULT_CAMERA, 15, video=False),
            ):
                pass

    # Tests failed pictures are not saved
    def test_failed_capture_is_not_a_finalized_cache(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "cache"
            with (
                self.assertRaisesRegex(RuntimeError, "capture failed"),
                ObservationWriter(output, DEFAULT_CAMERA, 15, video=False),
            ):
                raise RuntimeError("capture failed")
            with self.assertRaisesRegex(ValueError, "incomplete"):
                load_observations(output)

    # Tests replacing old pictures
    def test_overwrite_replaces_capture_and_removes_stale_artifacts(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "cache"
            with (
                patch(
                    "object_restore.observations.camera.capture",
                    return_value=self.observation,
                ) as render,
                patch(
                    "object_restore.observations.camera.calibration_from_camera",
                    return_value=self.calibration,
                ),
            ):
                with ObservationWriter(
                    output, DEFAULT_CAMERA, 15, depth=True, video=False
                ) as writer:
                    writer.record(Mock(), 0)
                    writer.record(Mock(), 1)
                (output / "video.mp4").write_bytes(b"old video")
                (output / "notes.txt").write_text("keep")
                nested = output / "robot0_eye_in_hand"
                nested.mkdir()
                (nested / "video.mp4").write_bytes(b"keep nested capture")
                render.return_value = Observation(0, self.rgb)
                with ObservationWriter(
                    output, DEFAULT_CAMERA, 15, video=False, overwrite=True
                ) as writer:
                    writer.record(Mock(), 0)
            _, frames = load_observations(output)
            self.assertEqual(len(list(frames)), 1)
            self.assertFalse((output / "frame_00001.png").exists())
            self.assertFalse(any(output.glob("*_depth_m.npy")))
            self.assertFalse((output / "video.mp4").exists())
            self.assertEqual((output / "notes.txt").read_text(), "keep")
            self.assertEqual(
                (nested / "video.mp4").read_bytes(), b"keep nested capture"
            )

    # Tests replacing only picture folders
    def test_overwrite_accepts_interrupted_capture_and_rejects_other_directories(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "cache"
            output.mkdir()
            (output / "INCOMPLETE").write_text("Observation capture in progress\n")
            (output / "frame_00000.png").write_bytes(b"partial")
            prepare_observation_directory(output, overwrite=True)
            self.assertFalse((output / "frame_00000.png").exists())
            self.assertTrue((output / "INCOMPLETE").exists())

            (output / "manifest.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "canonical dataset"):
                prepare_observation_directory(output, overwrite=True)
            (output / "manifest.json").unlink()
            (output / "INCOMPLETE").write_text("Dataset generation in progress\n")
            with self.assertRaisesRegex(ValueError, "not an observation capture"):
                prepare_observation_directory(output, overwrite=True)
            link = Path(directory) / "link"
            try:
                link.symlink_to(output, target_is_directory=True)
            except OSError as error:
                self.skipTest(f"cannot create a symlink here: {error}")
            with self.assertRaisesRegex(ValueError, "symlink"):
                prepare_observation_directory(link, overwrite=True)

    # Tests distance and picture flipping
    def test_metric_depth_and_image_origin_without_object_access(self):
        model = SimpleNamespace(
            vis=SimpleNamespace(map=SimpleNamespace(znear=0.1, zfar=10)),
            stat=SimpleNamespace(extent=1),
        )
        depth = np.zeros((480, 640))
        rgb = self.rgb.copy()
        rgb[0] = 0
        sim = SimpleNamespace(model=model, render=Mock(return_value=(rgb, depth)))
        observation = capture(sim, DEFAULT_CAMERA, 0.2, depth=True)
        np.testing.assert_array_equal(observation.rgb[-1], rgb[0])
        assert observation.depth_m is not None, "Depth capture returned RGB only"
        np.testing.assert_allclose(observation.depth_m, 0.1)
        depth[0, 0] = np.nan
        with self.assertRaisesRegex(RuntimeError, "normalized depth"):
            capture(sim, DEFAULT_CAMERA, 0, depth=True)

    # Tests the camera settings math
    def test_calibration_axes_and_projection(self):
        sim = SimpleNamespace(
            model=SimpleNamespace(
                camera_name2id=lambda _: 0, cam_fovy=np.array([45.0])
            ),
            data=SimpleNamespace(
                cam_xmat=np.eye(3).reshape(1, 9), cam_xpos=np.array([[1, 2, 3]])
            ),
        )
        calibration = calibration_from_camera(sim, DEFAULT_CAMERA)
        transform = np.array(calibration.camera_to_world)
        np.testing.assert_array_equal(transform @ [0, 0, 1, 1], [1, 2, 2, 1])
        intrinsic = np.array(calibration.intrinsic_matrix)
        np.testing.assert_array_equal(intrinsic @ [0, 0, 1], [320, 240, 1])

    # Tests the hand camera settings
    def test_wrist_selection_and_calibration_use_actual_lens(self):
        sim = SimpleNamespace(
            model=SimpleNamespace(
                camera_name2id=lambda name: {"agentview": 0, "robot0_eye_in_hand": 1}[
                    name
                ],
                cam_fovy=np.array([45.0, 75.0]),
            ),
            data=SimpleNamespace(
                cam_xmat=np.tile(np.eye(3).reshape(1, 9), (2, 1)),
                cam_xpos=np.array([[1, 2, 3], [4, 5, 6]]),
            ),
        )
        with TemporaryDirectory() as directory:
            output = Path(directory) / "wrist"
            with (
                patch(
                    "object_restore.observations.camera.capture",
                    return_value=self.observation,
                ) as render,
                ObservationWriter(
                    output, DEFAULT_CAMERA, 15, video=False, egocentric=True
                ) as writer,
            ):
                writer.record(SimpleNamespace(sim=sim), 0)
            self.assertEqual(sim.model.cam_fovy.tolist(), [45, 100])
            self.assertEqual(
                render.call_args.kwargs["camera_name"], "robot0_eye_in_hand"
            )
            calibration, _ = load_observations(output)
            np.testing.assert_allclose(
                np.array(calibration.camera_to_world)[:3, 3], [4, 5, 6]
            )
            self.assertAlmostEqual(
                calibration.intrinsic_matrix[0][0], 240 / np.tan(np.deg2rad(50))
            )
            self.assertEqual(DEFAULT_CAMERA.name, "agentview")

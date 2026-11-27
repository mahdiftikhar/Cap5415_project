"""Regression checks for instance assignment and collision-free planning."""

import unittest
from itertools import pairwise
from types import SimpleNamespace
from unittest.mock import create_autospec, patch

import numpy as np

from object_restore.observations.camera import Calibration
from object_restore.perception.instances import Instance, match_instances, world_points
from object_restore.planning.motion import joint_path
from object_restore.planning.scene import CAMERA, WRIST_CAMERA, PlanningTabletop
from object_restore.planning.visualization import displacement_route


# Tests vision and arm moves
class PlanningTests(unittest.TestCase):
    # Tests hand pictures update settings
    def test_perception_samples_wrist_pixels_and_recalibrates_every_capture(self):
        sim = SimpleNamespace(data=SimpleNamespace(time=0.25))
        env = create_autospec(PlanningTabletop, instance=True)
        env.sim = sim
        with (
            patch("object_restore.planning.scene.capture") as capture,
            patch("object_restore.planning.scene.calibration_from_camera") as calibrate,
        ):
            first, second = object(), object()
            calibrate.side_effect = [first, second]
            self.assertEqual(
                PlanningTabletop.wrist_rgbd(env), (capture.return_value, first)
            )
            sim.data.time = 0.5
            self.assertEqual(
                PlanningTabletop.wrist_rgbd(env), (capture.return_value, second)
            )

        self.assertEqual(capture.call_args_list[0].args, (sim, CAMERA, 0.25))
        self.assertEqual(capture.call_args.args, (sim, CAMERA, 0.5))
        self.assertEqual(
            capture.call_args.kwargs, {"depth": True, "camera_name": WRIST_CAMERA}
        )
        calibrate.assert_called_with(sim, CAMERA, camera_name=WRIST_CAMERA)

    # Tests picture spots become table spots
    def test_rgbd_projection_uses_world_transform(self):
        calibration = Calibration(
            100,
            100,
            [[100, 0, 50], [0, 100, 50], [0, 0, 1]],
            [[1, 0, 0, 1], [0, -1, 0, 2], [0, 0, -1, 3], [0, 0, 0, 1]],
        )
        np.testing.assert_allclose(
            world_points(calibration, [60], [70], [0.5]), [[1.05, 1.90, 2.50]]
        )

    # Tests matching two same objects
    def test_matching_distinguishes_two_instances_of_same_category(self):
        # Creates a test can
        def can(x, appearance):
            center = np.array([x, 0, 0.85])
            return Instance(
                "can",
                np.zeros((2, 2), dtype=bool),
                center,
                center,
                center,
                np.asarray(appearance, dtype=float),
            )

        before = [can(-0.2, [1, 0]), can(0.0, [0, 1])]
        after = [can(0.0, [0, 1]), can(0.2, [1, 0])]
        pairs = match_instances(before, after)

        self.assertIs(pairs[0][1], after[1])
        self.assertIs(pairs[1][1], after[0])

    # Tests the planner goes around blocks
    def test_planner_routes_around_a_blocked_direct_path(self):
        # Checks a position avoids the block
        def valid(q):
            return not (abs(q[0]) < 0.25 and abs(q[1]) < 0.5)

        start, goal = np.array([-0.9, 0.0]), np.array([0.9, 0.0])
        limits = np.array([[-1, 1], [-1, 1]])
        path = joint_path(start, goal, limits, valid, np.random.default_rng(23))

        self.assertIsNotNone(path)
        assert path is not None
        self.assertGreater(len(path), 2)
        np.testing.assert_array_equal(path[0], start)
        np.testing.assert_array_equal(path[-1], goal)
        for a, b in pairwise(path):
            self.assertTrue(all(valid(q) for q in np.linspace(a, b, 35)))

    # Tests the planner rejects blocked goals
    def test_planner_refuses_goal_in_collision(self):
        limits = np.array([[-1, 1]])
        path = joint_path(
            np.array([-0.9]),
            np.array([0.9]),
            limits,
            lambda q: q[0] < 0,
            np.random.default_rng(1),
        )
        self.assertIsNone(path)

    # Tests routes go around objects
    def test_displacement_preview_goes_around_a_tabletop_obstacle(self):
        start, end = np.array([-0.17, 0, 0.84]), np.array([0.16, 0, 0.84])
        obstacle = np.array([[0, 0]])
        path = displacement_route(start, end, obstacle, np.array([0.06]), 0.025)

        self.assertIsNotNone(path)
        assert path is not None
        self.assertEqual(len(path), 3)
        np.testing.assert_array_equal(path[0], start)
        np.testing.assert_array_equal(path[-1], end)
        for a, b in pairwise(path):
            distances = np.linalg.norm(np.linspace(a, b, 100)[:, :2], axis=1)
            self.assertGreater(float(np.min(distances)), 0.093)

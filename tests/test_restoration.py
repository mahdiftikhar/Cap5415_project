"""Verify physics-driven restoration without an offscreen renderer."""

import unittest
from dataclasses import replace

import numpy as np

from object_restore.episodes.generator import (
    GeneratorConfig,
    generate_episode,
    software_versions,
)
from object_restore.evaluation.evaluator import oracle_prediction
from object_restore.simulation.environment import open_environment
from object_restore.simulation.restoration import restore


# Tests returning objects with the robot
class RestorationTests(unittest.TestCase):
    # Creates a test episode
    @classmethod
    def setUpClass(cls):
        software = software_versions()
        bootstrap = generate_episode(GeneratorConfig(), 1, {"bootstrap": 0.0}, software)
        with open_environment(
            bootstrap.scene, bootstrap.objects, bootstrap.camera
        ) as env:
            joints = env.robot_configuration()
        cls.episode = generate_episode(GeneratorConfig(), 1, joints, software)
        cls.prediction = oracle_prediction(cls.episode)

    # Tests the robot lifts and places objects
    def test_panda_lifts_and_releases_at_the_requested_position(self):
        goal = np.add(self.prediction.original_position_m, [0.01, 0, 0]).tolist()
        result = restore(
            self.episode, replace(self.prediction, original_position_m=goal)
        )

        self.assertTrue(result.success, result)
        self.assertGreater(result.lifted_m, 0.08)
        self.assertLess(result.max_other_cube_shift_m, 0.001)
        np.testing.assert_allclose(result.final_position_m, goal, atol=0.006)

    # Tests missing the object fails
    def test_missing_the_cube_fails_at_grasp(self):
        empty_pickup = np.add(self.prediction.final_position_m, [0, -0.10, 0]).tolist()
        result = restore(
            self.episode, replace(self.prediction, final_position_m=empty_pickup)
        )

        self.assertFalse(result.success)
        self.assertEqual(result.failure, "no_grasp:grasp")
        self.assertEqual(result.lifted_m, 0)
        self.assertGreater(result.position_error_m, 0.02)

    # Tests off table pickups are rejected
    def test_rejects_off_table_pickup(self):
        prediction = replace(self.prediction, final_position_m=[1, 0, 0.825])
        with self.assertRaisesRegex(ValueError, "pickup is outside"):
            restore(self.episode, prediction)

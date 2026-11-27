"""Replay timing and final states against real MuJoCo, without rendering."""

import unittest
from dataclasses import replace

import numpy as np

from object_restore.episodes.generator import (
    GeneratorConfig,
    generate_episode,
    software_versions,
)
from object_restore.episodes.replay import poses_at, replay
from object_restore.simulation.environment import open_environment


# Tests replaying episodes
class ReplayTests(unittest.TestCase):
    # Creates test episodes and robot
    @classmethod
    def setUpClass(cls):
        cls.software = software_versions()
        bootstrap = generate_episode(
            GeneratorConfig(), 1, {"bootstrap": 0.0}, cls.software
        )
        with open_environment(
            bootstrap.scene, bootstrap.objects, bootstrap.camera
        ) as env:
            cls.joints = env.robot_configuration()

    # Tests objects hold, move, then hold
    def test_initial_hold_linear_movement_final_hold(self):
        episode = generate_episode(GeneratorConfig(), 1, self.joints, self.software)
        moving = next(
            o for o in episode.objects if o.object_id == episode.moved_object_id
        )
        for time in (0, 0.5, 1):
            np.testing.assert_allclose(
                poses_at(episode, time)[moving.object_id].position,
                moving.initial_pose.position,
            )
        midpoint = np.mean(
            [moving.initial_pose.position, moving.final_pose.position], axis=0
        )
        np.testing.assert_allclose(
            poses_at(episode, 2)[moving.object_id].position, midpoint
        )
        for time in (3, 3.5, 4):
            np.testing.assert_allclose(
                poses_at(episode, time)[moving.object_id].position,
                moving.final_pose.position,
            )
        for time in (-0.1, 4.1, float("nan")):
            with self.assertRaises(ValueError):
                poses_at(episode, time)

    # Tests replays repeat the same way
    def test_replay_selected_episodes_and_repeat(self):
        for index in (1, 5, 10, 1):
            episode = generate_episode(
                GeneratorConfig(), index, self.joints, self.software
            )
            observed_times = []

            # Checks each replay picture
            def inspect(env, timestamp, observed_times=observed_times):
                observed_times.append(timestamp)
                self.assertEqual(env.robot_configuration(), self.joints)
                self.assertAlmostEqual(env.sim.data.time, timestamp, places=8)

            result = replay(episode, observation_hz=15, on_frame=inspect)
            self.assertEqual(result.steps, 2000)
            self.assertAlmostEqual(result.time_s, 4, places=8)
            self.assertEqual(len(observed_times), 61)
            self.assertEqual(observed_times[0], 0)
            self.assertEqual(observed_times[-1], 4)
            self.assertLessEqual(result.max_position_error_m, 1e-9)
            for index_in_sequence, timestamp in enumerate(observed_times):
                self.assertGreaterEqual(timestamp + 1e-10, index_in_sequence / 15)
                self.assertLess(timestamp - index_in_sequence / 15, 0.002 + 1e-10)
            for obj in episode.objects:
                np.testing.assert_allclose(
                    result.final_poses[obj.object_id].position,
                    obj.final_pose.position,
                    atol=1e-9,
                )
                np.testing.assert_allclose(
                    result.final_poses[obj.object_id].quaternion,
                    obj.final_pose.quaternion,
                    atol=1e-9,
                )

    # Tests wrong robots are rejected
    def test_wrong_robot_and_version_rejected(self):
        episode = generate_episode(GeneratorConfig(), 1, self.joints, self.software)
        with self.assertRaisesRegex(ValueError, "joint names"):
            replay(replace(episode, robot_joints_rad={"missing": 0.0}))
        with self.assertRaisesRegex(ValueError, "requires recorded"):
            replay(replace(episode, software={**self.software, "mujoco": "0.0"}))
        with self.assertRaisesRegex(ValueError, "Observation rate"):
            replay(episode, observation_hz=0)

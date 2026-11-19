"""Check gust-driven motion with the real simulator and no rendering."""

import unittest
from dataclasses import asdict

import numpy as np

from object_restore.episodes.generator import GeneratorConfig, generate_episode
from object_restore.simulation.environment import open_environment
from object_restore.simulation.storm import simulate_storm


class StormTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = GeneratorConfig()
        bootstrap = generate_episode(config, 1, {"bootstrap": 0.0}, {})
        with open_environment(
            bootstrap.scene, bootstrap.objects, bootstrap.camera
        ) as env:
            joints = env.robot_configuration()
        cls.episode = generate_episode(config, 1, joints, {})

    def test_seeded_gusts_move_objects_and_leave_the_episode_intact(self):
        episode = self.episode
        original = asdict(episode)
        samples = {}

        def inspect(env, timestamp):
            self.assertEqual(env.robot_configuration(), episode.robot_joints_rad)
            samples[timestamp] = env.object_poses()

        calm = simulate_storm(episode, gust_force_n=0)
        storm = simulate_storm(episode, observation_hz=20, on_frame=inspect)
        repeated = simulate_storm(episode)
        different = simulate_storm(episode, seed=episode.seed + 1)

        self.assertEqual(asdict(episode), original)
        self.assertEqual(storm.steps, 2000)
        self.assertAlmostEqual(storm.time_s, 4)
        self.assertEqual(len(samples), 81)
        self.assertEqual(samples[0], storm.initial_poses)
        self.assertEqual(samples[4], storm.final_poses)
        displacements = []
        alternate_displacements = []
        for name, initial in storm.initial_poses.items():
            np.testing.assert_allclose(
                samples[1][name].position, initial.position, atol=0.001
            )
            np.testing.assert_allclose(
                calm.final_poses[name].position, initial.position, atol=0.001
            )
            final = storm.final_poses[name].position
            self.assertAlmostEqual(final[2], initial.position[2], delta=0.001)
            np.testing.assert_allclose(
                repeated.final_poses[name].position, final, atol=1e-7
            )
            displacements.append(np.linalg.norm(np.subtract(final, initial.position)))
            alternate_displacements.append(
                np.linalg.norm(np.subtract(final, different.final_poses[name].position))
            )

        self.assertGreater(max(displacements), 0.025)
        self.assertGreater(max(alternate_displacements), 0.01)

    def test_mixed_objects_respond_differently_to_the_same_gust(self):
        calm = simulate_storm(self.episode, mixed=True, wind_speed_m_s=0)
        storm = simulate_storm(self.episode, mixed=True)
        self.assertIsNotNone(storm.objects)
        assert storm.objects is not None
        props = {value.geometry: (name, value) for name, value in storm.objects.items()}
        block, block_props = props["primitive:box"]
        cylinder, cylinder_props = props["primitive:cylinder"]
        ball, ball_props = props["primitive:sphere"]
        self.assertLess(block_props.mass_kg, ball_props.mass_kg)
        self.assertLess(ball_props.mass_kg, cylinder_props.mass_kg)
        self.assertEqual(
            len({obj.drag_coefficient for obj in storm.objects.values()}), 3
        )

        distances_xy = {}
        for name, initial_pose in storm.initial_poses.items():
            initial_xy = initial_pose.position[:2]
            np.testing.assert_allclose(
                calm.final_poses[name].position[:2], initial_xy, atol=0.001
            )
            distances_xy[name] = np.linalg.norm(
                np.subtract(storm.final_poses[name].position[:2], initial_xy)
            )
        self.assertLess(distances_xy[cylinder], 0.01)
        self.assertGreater(distances_xy[block], 0.03)
        self.assertGreater(distances_xy[ball], distances_xy[block])
        self.assertLess(storm.final_poses[ball].position[2], 0.5)

    def test_rejects_invalid_settings(self):
        for force in (-1, float("inf"), float("nan")):
            with (
                self.subTest(force=force),
                self.assertRaisesRegex(ValueError, "Gust force"),
            ):
                simulate_storm(self.episode, gust_force_n=force)
        with self.assertRaisesRegex(ValueError, "Storm seed"):
            simulate_storm(self.episode, seed=-1)
        with self.assertRaisesRegex(ValueError, "Observation rate"):
            simulate_storm(self.episode, observation_hz=501)
        with self.assertRaisesRegex(ValueError, "Wind speed must be finite"):
            simulate_storm(self.episode, mixed=True, wind_speed_m_s=float("nan"))
        with self.assertRaisesRegex(ValueError, "Wind speed requires mixed"):
            simulate_storm(self.episode, wind_speed_m_s=14)
        with self.assertRaisesRegex(ValueError, "Use wind speed"):
            simulate_storm(self.episode, mixed=True, gust_force_n=1)

"""Serialization, continuous geometry, deterministic generation, and publication."""

import json
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from object_restore.episodes.generator import (
    GeneratorConfig,
    episode_seed,
    generate_dataset,
    generate_episode,
    load_dataset,
    regenerate_episode,
)
from object_restore.episodes.schema import Episode, Keyframe, Pose


# Tests making and checking episodes
class EpisodeTests(unittest.TestCase):
    # Creates one test episode
    def setUp(self):
        self.config = GeneratorConfig()
        self.episode = generate_episode(self.config, 1, {"joint": 0.0}, {"test": "1"})

    # Tests saving and loading episodes
    def test_roundtrip_and_exclusive_save(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "episode.json"
            self.episode.save(path)
            self.assertEqual(Episode.load(path), self.episode)
            with self.assertRaises(FileExistsError):
                self.episode.save(path)

    # Tests episodes are the same every time
    def test_deterministic_seeds_and_episode_bytes(self):
        repeated = generate_episode(self.config, 1, {"joint": 0.0}, {"test": "1"})
        self.assertEqual(asdict(self.episode), asdict(repeated))
        self.assertNotEqual(episode_seed(5415, 1), episode_seed(5415, 2))
        for index in range(1, 101):
            episode = generate_episode(self.config, index, {"joint": 0.0}, {})
            episode.validate()
            self.assertEqual(len(episode.objects), 3)
            self.assertEqual(
                sum(o.initial_pose != o.final_pose for o in episode.objects), 1
            )

    # Check that a two-red episode has one mover and regenerates from its seed.
    def test_two_red_scene_keeps_one_mover_and_can_be_regenerated(self):
        config = replace(self.config, colors="two-red")
        episode = generate_episode(config, 1, {"joint": 0.0}, {"test": "1"})

        first, second, blue = episode.objects
        self.assertEqual(
            [obj.observable_id for obj in episode.objects],
            ["red_box_1", "red_box_2", "blue_box"],
        )
        self.assertEqual(first.rgba, second.rgba)
        self.assertNotEqual(first.rgba, blue.rgba)
        self.assertEqual(episode.moved_object_id, self.episode.moved_object_id)
        self.assertEqual(episode.trajectory, self.episode.trajectory)
        movers = [
            obj.object_id for obj in episode.objects if obj.initial_pose != obj.final_pose
        ]
        self.assertEqual(movers, [episode.moved_object_id])
        self.assertNotIn("colors", self.episode.generation_config)
        self.assertEqual(episode.generation_config["colors"], "two-red")
        with TemporaryDirectory() as directory:
            output = Path(directory) / "episode.json"
            regenerate_episode(episode, output)
            self.assertEqual(Episode.load(output), episode)

    # Check the number of red cubes in each preset.
    def test_red_count_presets(self):
        episodes = {}
        for preset, reds, total in (
            ("three-red", 3, 5),
            ("five-red", 5, 6),
            ("all-red", 6, 6),
        ):
            with self.subTest(preset=preset):
                config = replace(self.config, colors=preset)
                episode = generate_episode(config, 1, {"joint": 0.0}, {})
                red_ids = [
                    obj.object_id
                    for obj in episode.objects
                    if obj.observable_id.startswith("red_")
                ]
                self.assertEqual(len(episode.objects), total)
                self.assertEqual(len(red_ids), reds)
                self.assertIn(episode.moved_object_id, red_ids)
                episodes[preset] = episode

        five, all_red = episodes["five-red"], episodes["all-red"]
        self.assertEqual(five.moved_object_id, all_red.moved_object_id)
        self.assertEqual(five.trajectory, all_red.trajectory)
        self.assertEqual(
            [obj.initial_pose for obj in five.objects],
            [obj.initial_pose for obj in all_red.objects],
        )

    # Tests bad positions and times are rejected
    def test_invalid_poses_and_times_rejected(self):
        invalid_poses = [
            Pose([0, 0, float("nan")], [1, 0, 0, 0]),
            Pose([0, 0, 0.825], [2, 0, 0, 0]),
            Pose([10, 0, 0.825], [1, 0, 0, 0]),
        ]
        for pose in invalid_poses:
            objects = self.episode.objects.copy()
            stationary_index = next(
                i
                for i, o in enumerate(objects)
                if o.object_id != self.episode.moved_object_id
            )
            objects[stationary_index] = replace(
                objects[stationary_index], initial_pose=pose, final_pose=pose
            )
            with self.subTest(pose=pose), self.assertRaises(ValueError):
                replace(self.episode, objects=objects).validate()
        for time in (0, -1, float("nan"), self.episode.duration_s + 1):
            frames = self.episode.trajectory.copy()
            frames[1] = replace(frames[1], time_s=time)
            with self.subTest(time=time), self.assertRaises(ValueError):
                replace(self.episode, trajectory=frames).validate()
        with self.assertRaisesRegex(ValueError, "endpoints"):
            replace(
                self.episode,
                trajectory=[
                    *self.episode.trajectory[:-1],
                    Keyframe(self.episode.duration_s, self.episode.trajectory[0].pose),
                ],
            ).validate()

    # Tests paths through objects are rejected
    def test_continuous_path_collision_rejected(self):
        poses = [
            Pose([x, y, 0.825], [1, 0, 0, 0])
            for x, y in ((-0.2, 0), (0, 0), (0, 0.2), (0.2, 0))
        ]
        moving, stationary, other = self.episode.objects
        objects = [
            replace(moving, initial_pose=poses[0], final_pose=poses[3]),
            replace(stationary, initial_pose=poses[1], final_pose=poses[1]),
            replace(other, initial_pose=poses[2], final_pose=poses[2]),
        ]
        frames = [
            Keyframe(0, poses[0]),
            Keyframe(1, poses[0]),
            Keyframe(3, poses[3]),
            Keyframe(4, poses[3]),
        ]
        with self.assertRaisesRegex(ValueError, "overlaps"):
            replace(
                self.episode,
                objects=objects,
                moved_object_id=moving.object_id,
                trajectory=frames,
            ).validate()

    # Tests bad settings are rejected
    def test_config_boundaries(self):
        for changes in (
            {"count": 0},
            {"master_seed": -1},
            {"version": 2},
            {"movement_s": float("inf")},
            {"movement_s": 0.003},
            {"observation_hz": 501},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(self.config, **changes).validate()

    # Tests datasets cannot be changed
    def test_manifest_integrity_immutability_and_partial_rejection(self):
        with TemporaryDirectory() as directory:
            config = replace(
                self.config, output=str(Path(directory) / "dataset"), count=2
            )
            output = generate_dataset(config)
            episodes = load_dataset(output)
            self.assertEqual(len(episodes), 2)
            before = {p.name: p.read_bytes() for p in output.iterdir()}
            with self.assertRaises(FileExistsError):
                generate_dataset(config)
            self.assertEqual(before, {p.name: p.read_bytes() for p in output.iterdir()})

            manifest = json.loads((output / "manifest.json").read_text())
            path = output / manifest["episodes"][0]["file"]
            path.write_text(path.read_text() + " ")
            with self.assertRaisesRegex(ValueError, "Checksum"):
                load_dataset(output)
            (output / "INCOMPLETE").touch()
            with self.assertRaisesRegex(ValueError, "incomplete"):
                load_dataset(output)

    # Tests episodes can be remade
    def test_generation_can_rebuild_episode_from_recorded_config(self):
        repeated = generate_episode(
            GeneratorConfig(**self.episode.generation_config),
            1,
            self.episode.robot_joints_rad,
            self.episode.software,
        )
        self.assertEqual(self.episode, repeated)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "regenerated.json"
            regenerate_episode(self.episode, path)
            self.assertEqual(Episode.load(path), self.episode)
            with self.assertRaises(FileExistsError):
                regenerate_episode(self.episode, path)
        np.testing.assert_allclose(
            self.episode.trajectory[0].pose.position,
            self.episode.trajectory[1].pose.position,
        )

    # Tests bents path generations
    def test_bent_paths(self):
        for shape, frames in (("detour", 5), ("zigzag", 7)):
            config = GeneratorConfig(path=shape)
            for index in range(1, 21):
                with self.subTest(shape=shape, index=index):
                    episode = generate_episode(config, index, {"joint": 0.0}, {})
                    episode.validate()
                    self.assertEqual(len(episode.trajectory), frames)
                    self.assertEqual(episode.generation_config["path"], shape)
                    times = [frame.time_s for frame in episode.trajectory]
                    self.assertAlmostEqual(times[-2], 3.0)
            with TemporaryDirectory() as directory:
                path = Path(directory) / "regenerated.json"
                regenerate_episode(episode, path)
                self.assertEqual(Episode.load(path), episode)

    # Changes path settings and checks if exists
    def test_path_setting(self):
        self.assertNotIn("path", self.episode.generation_config)
        self.assertEqual(len(self.episode.trajectory), 4)
        with self.assertRaisesRegex(ValueError, "path must be"):
            GeneratorConfig(path="circle").validate()

    # Tests same ends for different paths
    def test_paths_share_ends(self):
        for index in range(1, 11):
            straight = generate_episode(self.config, index, {"joint": 0.0}, {})
            for shape in ("detour", "zigzag"):
                bent = generate_episode(
                    GeneratorConfig(path=shape), index, {"joint": 0.0}, {}
                )
                with self.subTest(shape=shape, index=index):
                    self.assertEqual(
                        [(o.initial_pose, o.final_pose) for o in bent.objects],
                        [(o.initial_pose, o.final_pose) for o in straight.objects],
                    )

    # Tests near passes and checks their gaps
    def test_near_passes(self):
        self.assertNotIn("near_m", self.episode.generation_config)
        self.assertGreater(self.episode.closest_gap(), 0.015)
        for near in (0.01, 0.03, 0.06):
            config = GeneratorConfig(near_m=near)
            for index in range(1, 6):
                with self.subTest(near=near, index=index):
                    episode = generate_episode(config, index, {"joint": 0.0}, {})
                    self.assertGreater(episode.closest_gap(), near)
                    self.assertLessEqual(episode.closest_gap(), near + 0.01)
                    self.assertEqual(episode.generation_config["near_m"], near)
                    self.assertEqual(episode.margin(), min(near, 0.015))
        for bad in (0.001, 0.5):
            with self.assertRaisesRegex(ValueError, "near_m"):
                GeneratorConfig(near_m=bad).validate()

    # Tests erratic path generations
    def test_erratic_paths(self):
        config = GeneratorConfig(path="erratic")
        starts = set()
        for index in range(1, 21):
            with self.subTest(index=index):
                episode = generate_episode(config, index, {"joint": 0.0}, {})
                episode.validate()
                frames = episode.trajectory
                self.assertGreaterEqual(len(frames), 6)
                self.assertEqual(episode.duration_s, 4.0)
                self.assertTrue(0.3 <= frames[1].time_s <= 1.5)
                self.assertTrue(2.5 <= frames[-2].time_s <= 3.7)
                starts.add(round(frames[1].time_s, 2))
        self.assertGreater(len(starts), 10)

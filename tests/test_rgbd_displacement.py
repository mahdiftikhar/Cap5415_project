import unittest

import numpy as np

from object_restore.observations.camera import Calibration, Observation
from object_restore.perception.displacement import (
    ClipPredictor,
    RgbdDisplacementPredictor,
)


# Tests guessing moved objects
class RgbdDisplacementTests(unittest.TestCase):
    # Creates a test camera
    def setUp(self):
        # Camera looks downward from z=2 m. Depth=1 m puts cube tops at z=1 m.
        self.calibration = Calibration(
            100,
            80,
            [[200, 0, 50], [0, 200, 40], [0, 0, 1]],
            [[1, 0, 0, 0.15], [0, -1, 0, 0.3], [0, 0, -1, 2], [0, 0, 0, 1]],
        )
        self.predictor = RgbdDisplacementPredictor()

    # Creates a test camera picture
    def observation(self, timestamp_s: float, green_x: int) -> Observation:
        rgb = np.full((80, 100, 3), 180, dtype=np.uint8)
        rgb[5:15, 70:80] = (220, 20, 20)
        rgb[30:40, green_x : green_x + 10] = (20, 220, 20)
        rgb[60:70, 60:70] = (20, 20, 220)
        depth = np.ones((80, 100), dtype=np.float32)
        depth[30, green_x] = np.nan
        depth[39, green_x + 9] = 0
        return Observation(timestamp_s, rgb, depth)

    # Tests finding the moved object
    def test_selects_moving_track_and_transforms_both_centers_to_world(self):
        observations = [
            self.observation(0.0, 20),
            self.observation(0.1, 20),
            self.observation(0.5, 65),
            self.observation(0.9, 40),
            self.observation(1.0, 40),
        ]
        prediction = self.predictor.predict("example", observations, self.calibration)

        self.assertEqual(prediction.episode_id, "example")
        self.assertEqual(prediction.observable_id, "green_box")
        np.testing.assert_allclose(
            prediction.original_position_m, [0.0225, 0.3275, 0.975]
        )
        np.testing.assert_allclose(prediction.final_position_m, [0.1225, 0.3275, 0.975])

    # Check that instance tracking identifies the red cube that moved.
    def test_instance_mode_selects_the_moving_red_cube(self):
        steps = [(0.0, 20), (0.1, 20), (0.2, 20), (0.3, 20)]
        steps += [(0.4, 25), (0.5, 30), (0.6, 35), (0.7, 40)]
        steps += [(0.8, 40), (0.9, 40), (1.0, 40)]
        observations = []
        for t, x in steps:
            frame = self.observation(t, x)
            frame.rgb[30:40, x : x + 10] = (220, 20, 20)
            observations.append(frame)

        for predictor_class in (RgbdDisplacementPredictor, ClipPredictor):
            with self.subTest(predictor=predictor_class.__name__):
                predictor = predictor_class(tracking="instance")
                prediction = predictor.predict("example", observations, self.calibration)
                self.assertRegex(prediction.observable_id or "", r"^red_track_\d+$")
                np.testing.assert_allclose(
                    prediction.original_position_m, [0.0225, 0.3275, 0.975]
                )
                np.testing.assert_allclose(
                    prediction.final_position_m, [0.1225, 0.3275, 0.975]
                )

    # Tests missing distance is rejected
    def test_rejects_missing_depth_and_unusable_endpoint_depth(self):
        frame = self.observation(0.0, 20)
        with self.assertRaisesRegex(ValueError, "expected aligned calibrated RGB-D"):
            self.predictor.predict(
                "example", [Observation(0.0, frame.rgb)], self.calibration
            )

        end = Observation(1.0, frame.rgb, np.zeros((80, 100)))
        with self.assertRaisesRegex(ValueError, "usable depth at both endpoints"):
            self.predictor.predict("example", [frame, end], self.calibration)

    # Tests clip predictor with late moves
    def test_clip_handles_late_move(self):
        steps = [(0.0, 20), (0.1, 20), (0.2, 20), (0.3, 20)]
        steps += [(0.5, 25), (0.8, 30), (0.9, 35), (1.0, 40)]
        observations = [self.observation(t, x) for t, x in steps]

        snapshot = self.predictor.predict("example", observations, self.calibration)
        clip = ClipPredictor().predict("example", observations, self.calibration)

        self.assertEqual(clip.observable_id, "green_box")
        np.testing.assert_allclose(clip.original_position_m, [0.0225, 0.3275, 0.975])
        np.testing.assert_allclose(clip.final_position_m, [0.1225, 0.3275, 0.975])
        self.assertGreater(
            abs(snapshot.final_position_m[0] - clip.final_position_m[0]), 0.01
        )

"""Metric values, strict coverage, and clearly labeled oracle predictions."""

import unittest
from dataclasses import replace

from object_restore.episodes.generator import GeneratorConfig, generate_episode
from object_restore.evaluation.evaluator import evaluate, oracle_prediction


# Tests scoring the guesses
class EvaluationTests(unittest.TestCase):
    # Creates test episodes
    def setUp(self):
        self.episodes = [
            generate_episode(GeneratorConfig(), i, {"joint": 0.0}, {}) for i in (1, 2)
        ]
        self.predictions = [oracle_prediction(e) for e in self.episodes]

    # Tests correct answers score perfectly
    def test_oracle_has_zero_errors_and_perfect_accuracy(self):
        result = evaluate(self.episodes, self.predictions)
        self.assertEqual(result["success_rate"], 1)
        self.assertEqual(result["identity_accuracy"], 1)
        self.assertEqual(result["mean_original_position_error_m"], 0)
        self.assertEqual(result["mean_final_position_error_m"], 0)

    # Tests distance errors and limits
    def test_position_error_and_spatial_tolerance(self):
        prediction = self.predictions[0]
        offset = [v + d for v, d in zip(prediction.final_position_m, [0.03, 0.04, 0])]
        changed = replace(prediction, final_position_m=offset)
        result = evaluate(self.episodes[:1], [changed], tolerance_m=0.049)
        self.assertAlmostEqual(result["mean_final_position_error_m"], 0.05)
        self.assertEqual(result["success_rate"], 0)
        self.assertEqual(
            evaluate(self.episodes[:1], [changed], tolerance_m=0.051)["success_rate"], 1
        )

    # Tests wrong objects cannot succeed
    def test_wrong_or_missing_identity_cannot_claim_overall_success(self):
        for identity, accuracy in (("unknown", 0), (None, None)):
            result = evaluate(
                self.episodes[:1],
                [replace(self.predictions[0], observable_id=identity)],
            )
            self.assertEqual(result["identity_accuracy"], accuracy)
            self.assertEqual(result["spatial_success_rate"], 1)
            self.assertEqual(result["success_rate"], 0)

    # Tests bad guesses are rejected
    def test_missing_duplicate_extra_and_nonfinite_predictions_rejected(self):
        invalid = [
            self.predictions[:1],
            self.predictions * 2,
            [*self.predictions, replace(self.predictions[0], episode_id="extra")],
            [
                replace(self.predictions[0], original_position_m=[float("nan"), 0, 0]),
                self.predictions[1],
            ],
        ]
        for predictions in invalid:
            with self.subTest(predictions=predictions), self.assertRaises(ValueError):
                evaluate(self.episodes, predictions)
        with self.assertRaises(ValueError):
            evaluate(self.episodes, self.predictions, tolerance_m=-1)

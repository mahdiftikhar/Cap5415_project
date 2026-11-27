"""Ground truth belongs here; the oracle is deliberately not a perception method."""

import json
import math
from dataclasses import asdict
from pathlib import Path

import numpy as np

from object_restore.episodes.schema import Episode, canonical_json, vector
from object_restore.perception.base import Prediction


# Gets the correct answer for an episode
def oracle_prediction(episode: Episode) -> Prediction:
    """TEST ORACLE: reads privileged ground truth; never use as a vision baseline."""
    moving = next(
        obj for obj in episode.objects if obj.object_id == episode.moved_object_id
    )
    return Prediction(
        episode.episode_id,
        moving.observable_id,
        moving.initial_pose.position.copy(),
        moving.final_pose.position.copy(),
    )


# Saves the correct answers
def write_oracle_predictions(episodes: list[Episode], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as stream:
        stream.write(
            canonical_json(
                {
                    "schema_version": 1,
                    "predictor": "TEST_ORACLE_PRIVILEGED_GROUND_TRUTH",
                    "predictions": [
                        asdict(oracle_prediction(episode)) for episode in episodes
                    ],
                }
            )
        )


# Loads the guesses from a file
def load_predictions(path: Path) -> list[Prediction]:
    data = json.loads(path.read_text())
    if data["schema_version"] != 1:
        raise ValueError("Unsupported prediction version")
    return [Prediction(**item) for item in data["predictions"]]


# Scores the guesses
def evaluate(
    episodes: list[Episode], predictions: list[Prediction], *, tolerance_m=0.02
) -> dict:
    # Checks the inputs are okay
    if not math.isfinite(tolerance_m) or tolerance_m <= 0:
        raise ValueError("Spatial tolerance must be positive and finite")

    if not episodes or len({e.episode_id for e in episodes}) != len(episodes):
        raise ValueError("Evaluation needs uniquely identified episodes")

    by_id = {prediction.episode_id: prediction for prediction in predictions}

    if len(by_id) != len(predictions):
        raise ValueError("Duplicate predictions")

    if set(by_id) != {episode.episode_id for episode in episodes}:
        raise ValueError("Exactly one prediction per dataset episode is required")
    results = []

    # Scores each episode
    for episode in episodes:
        prediction = by_id[episode.episode_id]
        vector(prediction.original_position_m, 3, "predicted original position")
        vector(prediction.final_position_m, 3, "predicted final position")
        if prediction.observable_id is not None and not isinstance(
            prediction.observable_id, str
        ):
            raise ValueError("Predicted identity must be a string or null")
        truth = oracle_prediction(episode)
        original_error = float(
            np.linalg.norm(
                np.subtract(prediction.original_position_m, truth.original_position_m)
            )
        )
        final_error = float(
            np.linalg.norm(
                np.subtract(prediction.final_position_m, truth.final_position_m)
            )
        )
        correct = (
            prediction.observable_id == truth.observable_id
            if prediction.observable_id is not None
            else None
        )
        spatial_success = original_error <= tolerance_m and final_error <= tolerance_m
        results.append(
            {
                "episode_id": episode.episode_id,
                "identity_correct": correct,
                "original_position_error_m": original_error,
                "final_position_error_m": final_error,
                "spatial_success": spatial_success,
                "success": spatial_success and correct is True,
            }
        )
    # Adds up the total scores
    applicable = [
        result["identity_correct"]
        for result in results
        if result["identity_correct"] is not None
    ]
    return {
        "tolerance_m": tolerance_m,
        "episode_count": len(results),
        "identity_evaluated_count": len(applicable),
        "identity_accuracy": sum(applicable) / len(applicable) if applicable else None,
        "mean_original_position_error_m": float(
            np.mean([r["original_position_error_m"] for r in results])
        ),
        "mean_final_position_error_m": float(
            np.mean([r["final_position_error_m"] for r in results])
        ),
        "spatial_success_rate": sum(r["spatial_success"] for r in results)
        / len(results),
        "success_rate": sum(r["success"] for r in results) / len(results),
        "episodes": results,
    }

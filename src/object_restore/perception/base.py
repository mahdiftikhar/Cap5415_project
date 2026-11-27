"""Future perception boundary: camera observations in, world-position estimates out."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from object_restore.observations.camera import Calibration, Observation


# Stores which object moved and where
@dataclass(frozen=True)
class Prediction:
    episode_id: str
    observable_id: str | None
    original_position_m: list[float]
    final_position_m: list[float]


# Describes what a guesser does
class Predictor(Protocol):
    # Guesses which object moved
    def predict(
        self,
        episode_id: str,
        observations: Iterable[Observation],
        calibration: Calibration,
    ) -> Prediction:
        """Use pixels/calibration only. V1 labels: red_box, green_box, blue_box.

        Positions use world XYZ meters. None means identity is not estimated.
        Episode ID is an opaque association token, not a vision feature.
        """
        ...

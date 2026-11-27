"""Inference with the published Cornell GG-CNN depth checkpoint."""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from object_restore.observations.camera import Calibration, Observation
from object_restore.perception.instances import Instance, world_points


# Stores one way to grab
@dataclass(frozen=True)
class Grasp:
    position_m: np.ndarray
    rotation: np.ndarray
    score: float


# Finds ways to grab objects
class GraspModel:
    # Loads the grabbing tool
    def __init__(self, weights: Path, *, device: str = "cpu"):
        import torch

        self.torch = torch
        self.device = device
        self.weights = torch.load(weights, map_location="cpu", weights_only=True)
        self.weights = {key: value.to(device) for key, value in self.weights.items()}

    # Suggests ways to grab an object
    def propose(
        self, frame: Observation, calibration: Calibration, target: Instance
    ) -> list[Grasp]:
        depth = frame.depth_m
        if depth is None:
            raise ValueError("GG-CNN requires metric depth")

        # Cornell's network takes a 300 px depth crop with the mean removed.
        size = 300
        rows, cols = np.nonzero(target.mask)
        x = int(
            np.clip((cols.min() + cols.max()) / 2 - size / 2, 0, depth.shape[1] - size)
        )
        y = int(
            np.clip((rows.min() + rows.max()) / 2 - size / 2, 0, depth.shape[0] - size)
        )
        crop = depth[y : y + size, x : x + size]
        values = self.torch.from_numpy(
            np.clip(crop - crop.mean(), -1, 1).astype(np.float32)
        )[None, None].to(self.device)
        functional = self.torch.nn.functional
        with self.torch.inference_mode():
            for index, (stride, padding) in enumerate(((3, 3), (2, 2), (2, 1)), 1):
                key = f"conv{index}"
                values = functional.relu(
                    functional.conv2d(
                        values,
                        self.weights[f"{key}.weight"],
                        self.weights[f"{key}.bias"],
                        stride=stride,
                        padding=padding,
                    )
                )
            for index, (stride, padding) in enumerate(((2, 1), (2, 2), (3, 3)), 1):
                key = f"convt{index}"
                values = functional.relu(
                    functional.conv_transpose2d(
                        values,
                        self.weights[f"{key}.weight"],
                        self.weights[f"{key}.bias"],
                        stride=stride,
                        padding=padding,
                        output_padding=1,
                    )
                )
            quality, cosine, sine, _width = (
                functional.conv2d(
                    values,
                    self.weights[f"{key}_output.weight"],
                    self.weights[f"{key}_output.bias"],
                )
                .squeeze()
                .cpu()
                .numpy()
                for key in ("pos", "cos", "sin", "width")
            )

        quality = cv2.GaussianBlur(quality, (0, 0), 2)
        cosine = cv2.GaussianBlur(cosine, (0, 0), 2)
        sine = cv2.GaussianBlur(sine, (0, 0), 2)
        valid = (
            cv2.erode(
                target.mask[y : y + size, x : x + size].astype(np.uint8),
                np.ones((9, 9), np.uint8),
            )
            > 0
        )
        quality[~valid] = -np.inf
        proposals = []
        for _ in range(12):
            row, column = np.unravel_index(quality.argmax(), quality.shape)
            score = float(quality[row, column])
            if not np.isfinite(score) or score <= 0:
                break

            angle = 0.5 * np.arctan2(sine[row, column], cosine[row, column])
            pixel = np.array([column + x, row + y], dtype=float)
            end = pixel + 8 * np.array([np.cos(angle), -np.sin(angle)])
            sample_depth = depth[int(pixel[1]), int(pixel[0])]
            points = world_points(
                calibration, [pixel[0], end[0]], [pixel[1], end[1]], [sample_depth] * 2
            )
            closing_axis = points[1] - points[0]
            closing_axis[2] = 0
            closing_axis /= np.linalg.norm(closing_axis)
            down = np.array([0, 0, -1])
            point = points[0]
            # The fingers need to surround the object below the visible surface.
            point[2] = max(target.lower_m[2] + 0.021, point[2] - 0.022)
            for axis in (closing_axis, -closing_axis):
                proposals.append(
                    Grasp(
                        point.copy(),
                        np.column_stack((axis, np.cross(down, axis), down)),
                        score,
                    )
                )
            quality[
                max(0, row - 8) : row + 9, max(0, column - 8) : column + 9
            ] = -np.inf
        return proposals

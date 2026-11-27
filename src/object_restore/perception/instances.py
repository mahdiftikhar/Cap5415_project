"""Detect, segment and associate tabletop instances using calibrated RGB-D."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment

from object_restore.observations.camera import Calibration, Observation

PROMPTS = {
    "can": ("red soda can", "red cylinder"),
    "lemon": ("lemon",),
    "bread": ("bread", "loaf of bread"),
    "cereal": ("cereal box",),
}
DETECTOR = "IDEA-Research/grounding-dino-tiny"
SEGMENTER = "facebook/sam2.1-hiera-tiny"
DETECTOR_REVISION = "a2bb814dd30d776dcf7e30523b00659f4f141c71"
SEGMENTER_REVISION = "de431c4043854a71d8101e17995dfe596bf101a5"


# Stores one found object
@dataclass(frozen=True)
class Instance:
    category: str
    mask: np.ndarray
    center_m: np.ndarray
    lower_m: np.ndarray
    upper_m: np.ndarray
    appearance: np.ndarray


# Stores one box around an object
@dataclass(frozen=True)
class DetectionBox:
    category: str
    score: float
    xyxy: list[float]


# Turns picture spots into table spots
def world_points(calibration: Calibration, columns, rows, depth_m) -> np.ndarray:
    intrinsics = np.asarray(calibration.intrinsic_matrix)
    transform = np.asarray(calibration.camera_to_world)
    pixels = np.stack((columns, rows, np.ones_like(columns)), axis=-1)
    optical = (pixels @ np.linalg.inv(intrinsics).T) * np.asarray(depth_m)[..., None]
    return optical @ transform[:3, :3].T + transform[:3, 3]


# Finds objects in pictures
class InstanceModel:
    """Grounding DINO boxes and SAM 2 masks. Weights load from the local cache."""

    # Loads the vision tools
    def __init__(self, cache_dir: Path, *, device: str = "cpu"):
        import torch
        from transformers import (
            AutoModelForZeroShotObjectDetection,
            AutoProcessor,
            Sam2Model,
            Sam2Processor,
        )

        self.torch = torch
        self.device = device
        self.detector_processor = AutoProcessor.from_pretrained(
            DETECTOR,
            cache_dir=cache_dir,
            local_files_only=True,
            revision=DETECTOR_REVISION,
        )
        self.detector = (
            AutoModelForZeroShotObjectDetection.from_pretrained(
                DETECTOR,
                cache_dir=cache_dir,
                local_files_only=True,
                revision=DETECTOR_REVISION,
            )
            .to(device)
            .eval()
        )
        self.segmenter_processor = Sam2Processor.from_pretrained(
            SEGMENTER,
            cache_dir=cache_dir,
            local_files_only=True,
            revision=SEGMENTER_REVISION,
        )
        self.segmenter = (
            Sam2Model.from_pretrained(
                SEGMENTER,
                cache_dir=cache_dir,
                local_files_only=True,
                revision=SEGMENTER_REVISION,
            )
            .to(device)
            .eval()
        )

    # Finds objects in one picture
    def observe(
        self,
        frame: Observation,
        calibration: Calibration,
        table_z_m: float,
        categories: set[str],
        *,
        on_predictions: Callable[[list[DetectionBox], np.ndarray], None] | None = None,
    ) -> list[Instance]:
        if frame.depth_m is None:
            raise ValueError("Instance localization requires metric depth")

        image = frame.rgb
        query = (
            ". ".join(
                phrase
                for category, phrases in PROMPTS.items()
                if category in categories
                for phrase in phrases
            )
            + "."
        )
        inputs = self.detector_processor(
            images=image, text=query, return_tensors="pt"
        ).to(self.device)
        with self.torch.inference_mode():
            detections = self.detector_processor.post_process_grounded_object_detection(
                self.detector(**inputs),
                inputs.input_ids,
                threshold=0.21,
                text_threshold=0.18,
                target_sizes=[image.shape[:2]],
            )[0]

            entries = []
            for box, text, score in zip(
                detections["boxes"].tolist(),
                detections["text_labels"],
                detections["scores"].tolist(),
            ):
                tokens = text.lower().split()
                aliases = {"cylinder": "can", "box": "cereal"}
                labels = {aliases.get(token, token) for token in tokens} & categories
                if len(labels) == 1:
                    entries.append(DetectionBox(labels.pop(), score, box))
            entries.sort(key=lambda entry: -entry.score)
            if not entries:
                if on_predictions is not None:
                    on_predictions(entries, np.empty((0, *image.shape[:2]), dtype=bool))
                return []

            inputs = self.segmenter_processor(
                images=image,
                input_boxes=[[entry.xyxy for entry in entries]],
                return_tensors="pt",
            ).to(self.device)
            masks = self.segmenter_processor.post_process_masks(
                self.segmenter(**inputs, multimask_output=False).pred_masks.cpu(),
                inputs["original_sizes"].cpu(),
            )[0][:, 0].numpy()

        if on_predictions is not None:
            on_predictions(entries, masks)
        instances = []
        for detection, mask in zip(entries, masks):
            category = detection.category
            rows, columns = np.nonzero(mask)
            points = world_points(
                calibration, columns, rows, frame.depth_m[rows, columns]
            )
            on_table = (
                np.isfinite(points).all(axis=1)
                & (points[:, 2] > table_z_m + 0.005)
                & (points[:, 2] < table_z_m + 0.18)
                & (np.abs(points[:, 0]) < 0.39)
                & (np.abs(points[:, 1]) < 0.39)
            )
            rows, columns, points = rows[on_table], columns[on_table], points[on_table]
            if len(points) < 60:
                continue

            # Separate visually touching masks in the tabletop plane, where objects
            # with overlapping image projections can be many centimeters apart.
            cells = np.floor((points[:, :2] + 0.4) / 0.004).astype(np.int32)
            occupied = np.zeros((200, 200), dtype=np.uint8)
            occupied[cells[:, 1], cells[:, 0]] = 1
            expanded = cv2.dilate(occupied, np.ones((3, 3), np.uint8))
            count, labels = cv2.connectedComponents(expanded)
            pixel_labels = labels[cells[:, 1], cells[:, 0]]
            for label in range(1, count):
                group = pixel_labels == label
                size = np.count_nonzero(group)
                if size < 60:
                    continue

                lower, upper = np.percentile(points[group], [1, 99], axis=0)
                lower[2] = table_z_m
                height = upper[2] - table_z_m
                # Broad height bands distinguish the tall carton from round cans.
                if (category == "can" and height > 0.11) or (
                    category == "cereal" and height < 0.11
                ):
                    continue

                clean_mask = np.zeros(image.shape[:2], dtype=bool)
                clean_mask[rows[group], columns[group]] = True
                if any(
                    np.count_nonzero(clean_mask & other.mask)
                    > 0.6 * min(np.count_nonzero(other.mask), size)
                    for other in instances
                ):
                    continue

                appearance = cv2.calcHist(
                    [np.ascontiguousarray(image)],
                    [0, 1, 2],
                    clean_mask.astype(np.uint8),
                    [6, 6, 6],
                    [0, 256] * 3,
                ).ravel()
                appearance = appearance.astype(float) / float(appearance.sum())
                instances.append(
                    Instance(
                        category,
                        clean_mask,
                        (lower + upper) / 2,
                        lower,
                        upper,
                        appearance,
                    )
                )
        return instances


# Matches objects between two looks
def match_instances(
    reference: list[Instance], current: list[Instance]
) -> list[tuple[Instance, Instance]]:
    """Associate by category and appearance with a weak tabletop-distance tie-break."""
    if not reference or not current:
        return []

    cost = np.full((len(reference), len(current)), 10.0)
    for row, before in enumerate(reference):
        for column, after in enumerate(current):
            if before.category == after.category:
                appearance = np.linalg.norm(
                    np.sqrt(before.appearance) - np.sqrt(after.appearance)
                )
                displacement = np.linalg.norm(before.center_m[:2] - after.center_m[:2])
                cost[row, column] = appearance + 0.5 * displacement

    rows, columns = linear_sum_assignment(cost)
    return [
        (reference[i], current[j]) for i, j in zip(rows, columns) if cost[i, j] < 0.95
    ]

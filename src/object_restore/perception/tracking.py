"""RGB segmentation and track association for the unique-color tabletop scene."""

from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np

# OpenCV encodes hue on [0, 179]. Red spans the hue wraparound.
HUE_RANGES = {
    "red": ((0, 10), (170, 179)),
    "green": ((35, 85),),
    "blue": ((90, 135),),
}


# Stores one found colored object
@dataclass(frozen=True)
class Detection:
    color: str
    mask: np.ndarray
    bbox_xywh: tuple[int, int, int, int]
    center_xy: tuple[int, int]


# Stores a found object with its number
@dataclass(frozen=True)
class TrackedDetection:
    detection: Detection
    track_id: int
    trail_xy: tuple[tuple[int, int], ...]


# Finds each colored object in a picture
def detect_boxes(rgb: np.ndarray) -> list[Detection]:
    """Find the largest credible connected region of each color in one frame."""
    return _detect_color_components(rgb, largest_only=True)


# Keep every separate region that passes the size filter.
def detect_box_instances(rgb: np.ndarray) -> list[Detection]:
    return _detect_color_components(rgb, largest_only=False)


def _detect_color_components(rgb: np.ndarray, *, largest_only: bool) -> list[Detection]:
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    min_area = max(1, round(rgb.shape[0] * rgb.shape[1] * 0.00015))
    detections = []

    for color, ranges in HUE_RANGES.items():
        mask = np.zeros(rgb.shape[:2], dtype=np.uint8)
        for low, high in ranges:
            lower = np.array([low, 90, 45], dtype=np.uint8)
            upper = np.array([high, 255, 255], dtype=np.uint8)
            mask |= np.asarray(cv2.inRange(hsv, lower, upper), dtype=np.uint8)

        count, labels, stats, centers = cv2.connectedComponentsWithStats(mask)
        if count <= 1:
            continue

        component_ids = range(1, count)
        if largest_only:
            largest = int(np.argmax(stats[1:, cv2.CC_STAT_AREA])) + 1
            component_ids = range(largest, largest + 1)

        for label in component_ids:
            x, y, width, height, area = (int(value) for value in stats[label])
            if area < min_area:
                continue

            cx, cy = (round(float(value)) for value in centers[label])
            detections.append(
                Detection(color, labels == label, (x, y, width, height), (cx, cy))
            )

    return detections


# Follows objects by their color
class ColorTracker:
    """Associate one detection per color, retaining its ID through missed frames."""

    # Starts with no objects
    def __init__(self) -> None:
        self._ids: dict[str, int] = {}
        self._trails: dict[str, deque[tuple[int, int]]] = {}

    # Updates objects with a new picture
    def update(self, detections: list[Detection]) -> list[TrackedDetection]:
        visible = {detection.color for detection in detections}
        assert len(visible) == len(detections), "Expected one detection per color"

        for color, trail in self._trails.items():
            if color not in visible:
                trail.clear()

        tracks = []
        for detection in detections:
            color = detection.color
            if color not in self._ids:
                self._ids[color] = len(self._ids) + 1
                self._trails[color] = deque(maxlen=24)

            trail = self._trails[color]
            trail.append(detection.center_xy)
            tracks.append(TrackedDetection(detection, self._ids[color], tuple(trail)))

        return tracks

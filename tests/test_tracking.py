import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path

import numpy as np
from PIL import Image

from object_restore.cli import main
from object_restore.observations.camera import Calibration
from object_restore.perception.tracking import (
    ColorTracker,
    InstanceTracker,
    detect_box_instances,
    detect_boxes,
)


# Creates a test picture with objects
def scene(red_x: int | None) -> np.ndarray:
    rgb = np.full((96, 128, 3), 180, dtype=np.uint8)
    rgb[15:27, 40:52] = (30, 200, 30)
    rgb[65:77, 90:102] = (30, 30, 200)
    rgb[55, 5] = (200, 10, 40)
    if red_x is not None:
        rgb[40:52, red_x : red_x + 12] = (200, 10, 40)
    return rgb


# Tests finding and tracking objects
class TrackingTests(unittest.TestCase):
    # Tests finding objects and ignoring specks
    def test_detects_connected_regions_and_rejects_speckle(self):
        detections = {
            detection.color: detection for detection in detect_boxes(scene(12))
        }

        self.assertEqual(set(detections), {"red", "green", "blue"})
        self.assertEqual(detections["red"].bbox_xywh, (12, 40, 12, 12))
        self.assertEqual(detections["red"].mask.sum(), 144)
        self.assertFalse(detections["red"].mask[55, 5])
        self.assertNotIn(
            "red", [detection.color for detection in detect_boxes(scene(None))]
        )

    # Keep separate detections for both red cubes.
    def test_keeps_both_red_regions_in_instance_detector(self):
        rgb = scene(12)
        rgb[40:50, 65:75] = (200, 10, 40)

        instances = [item for item in detect_box_instances(rgb) if item.color == "red"]
        self.assertCountEqual(
            [item.bbox_xywh for item in instances],
            [(12, 40, 12, 12), (65, 40, 10, 10)],
        )
        self.assertTrue(all(not item.mask[55, 5] for item in instances))
        baseline = [item for item in detect_boxes(rgb) if item.color == "red"]
        self.assertEqual([item.bbox_xywh for item in baseline], [(12, 40, 12, 12)])

    # Tests objects keep their number
    def test_preserves_identity_and_breaks_trail_at_missed_detection(self):
        tracker = ColorTracker()
        first = tracker.update(detect_boxes(scene(12)))
        second = tracker.update(list(reversed(detect_boxes(scene(22)))))
        self.assertEqual(first[0].track_id, second[-1].track_id)
        self.assertEqual(len(second[-1].trail_xy), 2)

        missed = tracker.update(detect_boxes(scene(None)))
        self.assertNotIn(first[0].track_id, [track.track_id for track in missed])
        reappeared = tracker.update(detect_boxes(scene(42)))

        self.assertEqual(reappeared[0].track_id, first[0].track_id)
        self.assertEqual(reappeared[0].trail_xy, (reappeared[0].detection.center_xy,))

    # Keep track IDs when detections arrive in a different order.
    def test_instance_tracker_keeps_ids_when_detection_order_changes(self):
        tracker = InstanceTracker(max_distance_m=0.05)
        rgb = scene(12)
        rgb[40:50, 65:75] = (200, 10, 40)
        left, right = [
            item for item in detect_box_instances(rgb) if item.color == "red"
        ]

        first = tracker.update([(left, (0.10, 0.0)), (right, (0.30, 0.0))])
        second = tracker.update([(right, (0.30, 0.0)), (left, (0.12, 0.0))])

        self.assertNotEqual(first[0].track_id, first[1].track_id)
        self.assertEqual(
            [track.track_id for track in second], [first[1].track_id, first[0].track_id]
        )

    # Reject distant matches and expire missing tracks.
    def test_instance_tracker_rejects_jumps_and_expires_missing_ids(self):
        tracker = InstanceTracker(max_distance_m=0.05)
        red = detect_boxes(scene(12))[0]
        first = tracker.update([(red, (0.10, 0.0))])[0]
        far = tracker.update([(red, (0.30, 0.0))])[0]
        self.assertNotEqual(first.track_id, far.track_id)

        returned = tracker.update([(red, (0.10, 0.0))])[0]
        self.assertEqual(returned.track_id, first.track_id)
        self.assertEqual(returned.trail_xy, (red.center_xy,))

        tracker.update([])
        tracker.update([])
        later = tracker.update([(red, (0.10, 0.0))])[0]
        self.assertNotEqual(later.track_id, first.track_id)

    # Tests the object path command
    def test_cli_uses_rgb_frames_without_reading_depth_or_overwriting_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "capture"
            source.mkdir()
            output = Path(directory) / "annotated"
            calibration = Calibration(128, 96, np.eye(3).tolist(), np.eye(4).tolist())
            Image.fromarray(scene(12)).save(source / "rgb.png")
            (source / "observations.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "calibration": asdict(calibration),
                        "frames": [
                            {
                                "timestamp_s": 0.0,
                                "rgb": "rgb.png",
                                "depth_m": "intentionally_missing.npy",
                            }
                        ],
                    }
                )
            )

            args = [
                "track",
                "--observations",
                str(source),
                "--output",
                str(output),
                "--no-video",
            ]
            main(args)
            with self.assertRaises(FileExistsError):
                main(args)

            frames = json.loads((output / "tracks.json").read_text())["frames"]
            self.assertEqual(len(frames), 1)
            self.assertEqual(len(frames[0]["detections"]), 3)
            with Image.open(output / frames[0]["image"]) as annotated:
                self.assertFalse(np.array_equal(np.asarray(annotated), scene(12)))
            self.assertFalse((output / "INCOMPLETE").exists())

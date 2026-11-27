"""Annotate saved observations with visible detections and track IDs."""

import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from object_restore.episodes.schema import canonical_json
from object_restore.observations.camera import load_observations
from object_restore.perception.tracking import (
    ColorTracker,
    TrackedDetection,
    detect_boxes,
)

OVERLAY_COLORS = {
    "red": (255, 95, 97),
    "green": (109, 245, 151),
    "blue": (104, 178, 255),
}


# Draws object paths on pictures
def visualize_tracks(source: Path, output: Path, *, video: bool = True) -> int:
    """Run the RGB baseline and write annotated frames, track records, and video."""
    # Checks tools and prepares the folder
    encoder = shutil.which("ffmpeg") if video else None
    if video and encoder is None:
        raise FileNotFoundError("MP4 encoding requires ffmpeg; use --no-video")

    _, observations = load_observations(source, include_depth=False)
    output.mkdir(parents=True)
    marker = output / "INCOMPLETE"
    marker.write_text("Track visualization in progress\n")

    # Finds and draws objects on each picture
    tracker = ColorTracker()
    frames = []
    for index, observation in enumerate(observations):
        tracks = tracker.update(detect_boxes(observation.rgb))
        name = f"frame_{index:06d}.png"
        annotate(observation.rgb, observation.timestamp_s, tracks).save(output / name)
        frames.append(
            {
                "timestamp_s": observation.timestamp_s,
                "image": name,
                "detections": [
                    {
                        "track_id": track.track_id,
                        "color": track.detection.color,
                        "bbox_xywh": track.detection.bbox_xywh,
                        "center_xy": track.detection.center_xy,
                    }
                    for track in tracks
                ],
            }
        )

    if not frames:
        raise ValueError("Observation cache contains no frames")

    # Turns the pictures into a video
    if encoder:
        rate_hz = 1.0
        if len(frames) > 1:
            duration_s = frames[-1]["timestamp_s"] - frames[0]["timestamp_s"]
            rate_hz = (len(frames) - 1) / duration_s
        subprocess.run(
            [
                encoder,
                "-nostdin",
                "-v",
                "error",
                "-n",
                "-framerate",
                str(rate_hz),
                "-i",
                str(output / "frame_%06d.png"),
                "-vf",
                "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(output / "tracks.mp4"),
            ],
            check=True,
        )

    # Saves the object paths
    (output / "tracks.json").write_text(canonical_json({"frames": frames}))
    marker.unlink()
    return len(frames)


# Draws boxes and paths on one picture
def annotate(
    rgb: np.ndarray, timestamp_s: float, tracks: list[TrackedDetection]
) -> Image.Image:
    overlay = rgb.copy()
    for track in tracks:
        color = OVERLAY_COLORS[track.detection.color]
        mask = track.detection.mask
        overlay[mask] = 0.65 * rgb[mask] + 0.35 * np.asarray(color)

    image = Image.fromarray(overlay)
    draw = ImageDraw.Draw(image)
    draw.text(
        (8, 8),
        f"{timestamp_s:.2f} s  |  {len(tracks)} visible",
        fill="white",
        stroke_width=3,
        stroke_fill="#101820",
    )
    for track in tracks:
        detection = track.detection
        color = OVERLAY_COLORS[detection.color]
        x, y, width, height = detection.bbox_xywh
        cx, cy = detection.center_xy

        draw.line(track.trail_xy, fill=color, width=2)
        draw.rectangle((x, y, x + width - 1, y + height - 1), outline=color, width=2)
        draw.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=color)
        draw.text(
            (x, max(0, y - 14)),
            f"#{track.track_id} {detection.color}",
            fill=color,
            stroke_width=2,
            stroke_fill="#101820",
        )

    return image

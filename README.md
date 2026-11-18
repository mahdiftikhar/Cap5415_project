# CAP5415 — Computer Vision Systems

A group project working toward a robot arm that detects displaced objects and
returns them to their original positions.

**Current milestone:** reproducible three-object tabletop episodes in robosuite +
MuJoCo on Apple Silicon, with optional RGB-D observations and evaluation.
Perception, grasping, planning, and restoration are not implemented.

## Episode dataset

Run from the repository root with Python 3.11 and uv:

```bash
uv sync --locked
uv run python -m object_restore generate --config configs/dataset.toml --count 10
uv run python -m object_restore replay --episode outputs/datasets/dataset_001/episode_0001.json
uv run python -m object_restore replay --episode outputs/datasets/dataset_001/episode_0001.json --render --depth
uv run python -m object_restore oracle --dataset outputs/datasets/dataset_001 --output outputs/evaluations/oracle_predictions.json
uv run python -m object_restore evaluate --dataset outputs/datasets/dataset_001 --predictions outputs/evaluations/oracle_predictions.json --output outputs/evaluations/oracle_metrics.json
```

The dataset contains scene/trajectory JSON and a checksummed manifest; images are
optional. `--render` writes PNG frames and an MP4, not a live viewer. MP4 encoding
needs `ffmpeg` on PATH; `--no-video` captures frames without it. `--depth` adds
metric depth arrays. macOS rendering needs desktop/window-server access.
Dataset generation refuses existing directories, including interrupted attempts.
Replay captures also refuse existing directories by default; add `--overwrite`
to replace the frames/video in an existing observation cache, or choose a new
`--output`.

To capture the same episode from Panda's wrist camera:

```bash
uv run python -m object_restore replay --episode outputs/datasets/dataset_001/episode_0001.json --render --depth --egocentric
```

This uses the built-in `robot0_eye_in_hand` mount with a 100° vertical field of
view. Frames, calibration, and video go into the episode observation directory's
`robot0_eye_in_hand/` subdirectory. Wrist/gripper geometry can occlude objects.
Add `--overwrite` to repeat an existing capture in place:

```bash
uv run python -m object_restore replay --episode outputs/datasets/dataset_001/episode_0001.json --render --depth --egocentric --overwrite
```

Each four-second episode has three distinct colored boxes, randomized upright
poses, one straight-line displacement, and one-second holds before and after the
two-second movement. Seeds derive deterministically from master seed and index.
Replay uses only recorded scene/pose metadata, advances physics every 2 ms, pins
all objects and robot joints to their prescribed poses, and checks contacts.
This is scripted visual motion, not unconstrained manipulation physics.

| Location | Responsibility |
| --- | --- |
| `configs/dataset.toml` | Versioned generation parameters; TOML uses Python's standard library |
| `src/object_restore/simulation/environment.py` | Standard robosuite table, Panda, box construction, and simulator state |
| `src/object_restore/episodes/` | Validated episode schema, deterministic generation, manifests, replay |
| `src/object_restore/observations/camera.py` | Camera pixels, calibration, timestamps, cache, optional MP4 |
| `src/object_restore/perception/base.py` | Pixel/calibration-to-prediction protocol only |
| `src/object_restore/evaluation/evaluator.py` | Position errors, identity accuracy, tolerance success, test oracle |
| `src/object_restore/cli.py` | Small argparse CLI, exposed through `python -m object_restore` |
| `tests/` | Schema, seeds, continuous clearance, real replay, observations, and metrics |
| `toys/` | Preserved installation demos and exploratory displacement experiment |
| `outputs/` | Ignored datasets, observations, and evaluations, kept separately |

No separate object factory or metrics layer is needed at this size. See the
[dataset contract and reproducibility guide](docs/DATASET.md) for formats,
regeneration, identity conventions, limitations, and verification commands.
See [dataset limitations and possible extensions](docs/DATASET.md#dataset-limitations-and-possible-extensions)
for the current benchmark assumptions and ideas for harder episodes.
The oracle reads ground truth solely to test the evaluator; it is not a vision method.

Validation artifacts on this machine:
[10-episode manifest](outputs/datasets/dataset_001/manifest.json),
[sample MP4](outputs/observations/dataset_001/episode_0001_desktop/video.mp4),
[RGB-D metadata](outputs/observations/dataset_001/episode_0001_desktop/observations.json),
[oracle metrics](outputs/evaluations/dataset_001/oracle_metrics.json).
These ignored files must be generated locally after cloning.

## Exploratory demos

Requires [uv](https://docs.astral.sh/uv/getting-started/installation/).
Run from the project root:

```bash
uv sync --locked
uv run python toys/viewer.py
```

Choose **6: PickPlace**, then **5: Panda**. Press **Ctrl+C** to stop.

To save a rendered frame instead:

```bash
uv run python toys/render_frame.py
```

The image is saved to `outputs/panda_pickplace.png` (ignored by Git).
`toys/` contains installation demos and smoke checks.

To watch external and robot wrist views side by side:

```bash
uv run python toys/viewer.py --displace --side-by-side
```

Both panes show the same scene and movement. Press **Enter** to start; drag/scroll
in the left pane to orbit/zoom. Enter again, Escape, or window close finishes.

To use the original single external view:

```bash
uv run python toys/viewer.py --displace
```

Drag the mouse to orbit and scroll to zoom. Press **Enter in the viewer** to watch
the can travel along a clear tabletop route over about five seconds; inspect the
result, then press Enter again or close the window to finish.

For the robot's wrist-mounted egocentric view of the same movement:

```bash
uv run python toys/viewer.py --displace --egocentric
```

This uses `robot0_eye_in_hand` with a wider 100° vertical field of view. Its
RGB/depth captures are saved separately in `outputs/displacement/robot0_eye_in_hand/`.

To run the same experiment offscreen and capture before/after views:

```bash
uv run python toys/displace_object.py
```

This offscreen experiment moves the can within its source bin, keeps the robot
pose fixed, and saves RGB, depth, and `comparison.png` to `outputs/displacement/`.
See [displacement details](docs/LOCAL_SETUP.md#object-displacement).

## Project notes

- [Local setup details and known limitations](docs/LOCAL_SETUP.md)
- [Work log](docs/WORK_LOG.md) · [Decisions](docs/DECISIONS.md)
- [Team documentation guide](docs/README.md) · [Agent guidance](AGENTS.md)

# CAP5415 — Computer Vision Systems

A group project working toward a robot arm that detects displaced objects and
returns them to their original positions.

**Current milestone:** the simulated Panda can pick up a displaced cube and
return it using positions estimated from RGB-D observations. The three-object
tabletop dataset, perception, and restoration run in robosuite and MuJoCo on
Apple Silicon.

The [vision-guided planning experiment](docs/PLANNING.md) adds a can, lemon,
and bread, pretrained object and grasp models, and collision-checked Panda
motion. It runs separately from the cube baseline.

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

To generate two red cubes and one blue cube for a same-color experiment, use
`generate --colors two-red` with a fresh output directory.
See the [dataset guide](docs/DATASET.md#generate-a-dataset).
The `three-red`, `five-red`, and `all-red` presets add larger scenes
for comparing the trackers.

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

Each default four-second episode has three distinct colored boxes, randomized upright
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
| `src/object_restore/perception/` | RGB detection, tracking, visualization, and RGB-D displacement prediction |
| `src/object_restore/simulation/restoration.py` | Panda pick-and-place and placement verification |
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

## Visualize detections and tracks

Generate a dataset first, then capture and annotate an episode from the repository root:

```bash
uv run python -m object_restore replay \
  --episode outputs/datasets/dataset_001/episode_0001.json --render --no-video \
  --output outputs/observations/tracking_demo
uv run python -m object_restore track \
  --observations outputs/observations/tracking_demo \
  --output outputs/perception/tracking_demo
open outputs/perception/tracking_demo/tracks.mp4
```

The video shows segmentation overlays, bounding boxes, stable IDs, and recent
center trails. The output directory also contains annotated PNGs and
`tracks.json` with per-frame timestamps, colors, IDs, boxes, and centers in
pixels. Add `--no-video` to `track` to use it without ffmpeg. Choose a new output
directory for each run. Keep the original RGB PNGs in the observation cache.

The detector selects the largest sufficiently sized connected region for each
of red, green, and blue. The tracker associates by color because the dataset
has one box of each color. Missing detections leave a gap in the visual trail
and the ID is reused when the color reappears. Same-colored objects and similarly
colored backgrounds can cause incorrect associations.

For saved RGB-D recordings, `predict --tracking instance` keeps separate
same-color regions and follows them by their tabletop positions. See
[prediction modes and labels](docs/DATASET.md#visualize-detections-and-tracks).

## Return a displaced cube

Follow the [RGB-D capture and prediction steps](docs/DATASET.md#evaluation), then
run this with the same episode and prediction file:

```bash
uv run python -m object_restore restore \
  --episode outputs/datasets/dataset_001/episode_0001.json \
  --predictions outputs/evaluations/dataset_001/rgbd_vision_predictions.json
```

The command starts from the episode's displaced scene. It uses the predicted
cube identity and tabletop positions to approach, grasp, lift, carry, release,
and retreat under MuJoCo physics. It prints JSON with lift height, final
position error, and the largest shift of either neighboring cube. A failed
attempt returns exit code 1. To save RGB frames and an MP4, add
`--capture outputs/restoration/episode_0001_demo` with a fresh output path.
Video capture requires ffmpeg and macOS desktop access.

This controller is for the simulated upright 5 cm cubes. It uses a fixed
top-down grasp and the known table height. It restores the cube's position
and leaves its original yaw unscored.

For a two-red scene, use the same command with the episode JSON and the
prediction file from `predict --tracking instance`. Add `--capture` to record
the return as `video.mp4` in a fresh capture directory.

## Path shapes and near passes

Set `path` in a dataset config to `straight` (default), `detour`, `zigzag`, or
`erratic`. Set `near_m` to make the path pass close to another object. Episode N
keeps the same objects, start, and end for every path shape.

```bash
uv run python -m object_restore generate --config configs/erratic.toml
```

`predict --method clip` uses the whole video instead of only the start and end.
To run every path setup, score both methods, and have the robot return each object:

```bash
uv run python scripts/path_experiment.py --restore --output outputs/experiments/paths_004
```

Use a new `--output` folder each run. Scores are saved in its `summary.json` and
`results.csv`. Add `--sweep` to test when the move starts instead of path shapes.
See [path settings](docs/DATASET.md#path-shapes-and-near-passes).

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

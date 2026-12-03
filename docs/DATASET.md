# Tabletop dataset v1

## What you get

The default run writes 10 episodes to `outputs/datasets/dataset_001/`.

- `episode_0001.json` through `episode_0010.json` describe the scenes. Each file
  records the cube poses, which cube moved, its timed path, and the robot and
  camera settings needed to replay the scene.
- `manifest.json` lists the episodes, generation settings, software versions,
  and file checksums.

In a default replay, you’ll see three cubes on a table. For example, in `episode_0001`
the red cube stays still for 1 second, slides to a new spot over 2 seconds,
then stays there for 1 second. The other two cubes stay put. Starting poses,
the moving cube, and its destination are sampled for each episode.

Generation writes JSON. Use `replay --render` to turn an episode into camera
frames and video. The episode JSON also serves as ground truth for evaluation.

## Generate a dataset

The [generator](../src/object_restore/episodes/generator.py) uses the checked-in
[seed configuration](../configs/dataset.toml) to reproduce the benchmark locally.

```bash
uv run python -m object_restore generate --config configs/dataset.toml --count 10
```

- Use `--output` to generate into a new directory. An `INCOMPLETE` marker means
  generation did not finish.
- The master seed and episode index make sampling repeatable. The generator
  retries scenes where the full path fails the clearance check.

For a same-color experiment, generate two red cubes and one blue cube:

```bash
uv run python -m object_restore generate --colors two-red --count 1 --output outputs/datasets/two_red_001
```

The scene still has one mover. The episode records `red_box_1` and
`red_box_2` separately for ground truth. The equivalent setting is
`colors = "two-red"`. Replay with RGB-D, then run `predict` with
`--tracking color` and `--tracking instance` on the same recordings, using
separate prediction files. Compare the predicted endpoints with the episode
JSON. The existing evaluator expects the distinct-color identity labels.

For a larger scene, pass `--colors three-red` (three red, one green, one
blue), `--colors five-red` (five red, one blue), or `--colors all-red`
(six red). Each scene moves one red cube. With matching seeds and episode
indices, the two six-cube presets use the same layout and moving cube.

## Replay and observations

```bash
uv run python -m object_restore replay --episode outputs/datasets/dataset_001/episode_0001.json --render
```

Without `--render`, replay runs without capturing images. With it, replay saves
RGB frames, camera calibration, timestamps, and an MP4 (requires `ffmpeg`).

- `--depth` saves metric depth arrays. `--no-video` skips the MP4.
- `--egocentric` uses the wrist camera. The default is an external view.
- `--output` selects a capture directory. `--overwrite` replaces an existing capture.

Replay interpolates the saved keyframes and pins the objects and robot to their
scripted poses. Positions are in world meters, with Z up and quaternion order WXYZ.

## Visualize detections and tracks

With the saved RGB PNGs from a replay, run:

```bash
uv run python -m object_restore track \
  --observations outputs/observations/dataset_001/episode_0001 \
  --output outputs/perception/tracking_demo
```

The output includes an MP4 with masks, IDs, bounding boxes, and recent center
trails. It also contains annotated PNGs and a timestamped `tracks.json`.
Use `--no-video` for PNG and JSON output without ffmpeg.

The `track` command and the default `predict` mode use one detection per color.
The perception module provides `detect_box_instances()`, which returns regions
of the same color that pass the size filter. `InstanceTracker` takes each
detection and its tabletop XY position, then matches nearby detections of the
same color to individual track IDs. It keeps an ID for one missed frame.
Use `predict --tracking instance` to run this detector and tracker together.
It matches detections up to 5 cm from their last position and outputs a label
like `red_track_2` for the selected track. The label is local to a recording.
The existing identity evaluator expects labels such as `red_box`.
For cube restoration, pass the instance prediction to `restore`. It looks up
a unique same-color cube within 2 cm of the predicted pickup in the displaced
simulator scene. The predicted positions still guide pickup and return.
Regions that touch can merge, and objects that pass close together can swap IDs.

## Evaluation

The RGB-D baseline receives camera observations and calibration. It predicts
which object moved and its start and end positions in world meters. The evaluator
checks identity and both position errors against the ground truth. The default
position tolerance is 2 cm.

From the repository root, capture RGB-D frames into one directory per episode
named after the episode ID, such as `episode_0001`:

```bash
for episode in outputs/datasets/dataset_001/episode_*.json; do
  name=${episode##*/}
  uv run python -m object_restore replay --episode "$episode" \
    --render --depth --no-video --observation-hz 5 \
    --output "outputs/observations/dataset_001_rgbd_eval/${name%.json}" || break
done
uv run python -m object_restore predict \
  --observations outputs/observations/dataset_001_rgbd_eval \
  --output outputs/evaluations/dataset_001/rgbd_vision_predictions.json
uv run python -m object_restore evaluate --dataset outputs/datasets/dataset_001 \
  --predictions outputs/evaluations/dataset_001/rgbd_vision_predictions.json \
  --output outputs/evaluations/dataset_001/rgbd_vision_metrics.json
```

Choose fresh output paths when repeating the run. For wrist-camera scoring, add
`--egocentric` during capture and use separate capture and result paths. Treat
each camera as a separate run with one prediction per episode. The predictor
assumes upright 5 cm cubes, unique colors, visibility near both endpoints, and
one moved object. It compares median positions over the first and last 20% of
the observed duration.

## Path shapes and near passes

| Setting | Values | Effect |
| --- | --- | --- |
| `path` | `straight` (default) | One straight line at constant speed. |
| | `detour` | One bend 5–12 cm off the straight line. |
| | `zigzag` | Three bends 3–8 cm off the line, alternating sides. |
| | `erratic` | 2–5 random bends, random speeds and pauses. With default timing the move starts at 0.3–1.5 s and stops at 2.5–3.7 s. |
| `near_m` | 0.005–0.1 | The closest gap to another object is between `near_m` and `near_m` + 1 cm. |

Ready-made configs are in `configs/detour.toml`, `configs/zigzag.toml`, and
`configs/erratic.toml`. Add `near_m = 0.01` to any config for a 1 cm pass.

`predict --method snapshot` (default) compares the first and last 20% of the
video. `predict --method clip` uses the frames where each object is still at the
start and end, wherever they fall.

`scripts/path_experiment.py` runs straight, detour, zigzag, erratic, and near
passes at 1, 3, and 6 cm, then scores both methods. Options:

| Option | Default | Meaning |
| --- | --- | --- |
| `--output` | `outputs/experiments/paths_001` | New folder for this run |
| `--count` | 10 | Episodes per setup |
| `--hz` | 5 | Camera frames per second |
| `--restore` | off | Have the robot return each object for both methods |
| `--sweep` | off | Test move start times from 0.1 to 1.9 s instead of path shapes |
| `--wrist` | off | Record with the robot hand camera instead of the fixed camera |

Each run saves `summary.json` and `results.csv` (mean, spread, and worst error per setup).

## Dataset limitations and possible extensions

### Current limits

- Three to six identical 5 cm cubes. The default scene has three distinct colors.
- One cube moves per episode without turning. It moves straight at constant speed
  unless `path` is set.
- Every default clip lasts 4 seconds. The move starts at 1 second and lasts 2,
  except on erratic paths.
  Timing is configurable per dataset and shared across its episodes.
- Moves are at least 5 cm and must clear the other cubes and table edge.
- The Panda and camera stay fixed during each episode.

### Possible extensions

- Vary object count, size, and shape. Add bananas, cans, and bowls, and reuse
  colors so appearance alone becomes a harder cue.
- Move multiple objects, in sequence or at the same time. Update the evaluator
  to match predictions to each moved object.
- Generate longer clips and vary when moves begin and how long they last.
- Add smaller moves, rotation, physics-driven pushes, and moving cameras.

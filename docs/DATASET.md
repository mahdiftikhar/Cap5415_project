# Tabletop dataset v1

## What you get

The default run writes 10 episodes to `outputs/datasets/dataset_001/`.

- `episode_0001.json` through `episode_0010.json` describe the scenes. Each file
  records the cube poses, which cube moved, its timed path, and the robot and
  camera settings needed to replay the scene.
- `manifest.json` lists the episodes, generation settings, software versions,
  and file checksums.

In a replay, you’ll see three cubes on a table. For example, in `episode_0001`
the red cube stays still for 1 second, slides to a new spot over 2 seconds,
then stays there for 1 second. The other two cubes stay put. Starting poses,
the moving cube, and its destination are sampled for each episode.

Generation writes JSON. Use `replay --render` to turn an episode into camera
frames and video. The episode JSON also serves as ground truth for evaluation.

## Generate a dataset

```bash
uv run python -m object_restore generate --config configs/dataset.toml --count 10
```

- Use `--output` to generate into a new directory. An `INCOMPLETE` marker means
  generation did not finish.
- The master seed and episode index make sampling repeatable. The generator
  retries scenes where the full path fails the clearance check.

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

## Evaluation

A perception method receives camera observations and calibration. It predicts
which object moved and its start and end positions in world meters. The evaluator
checks identity and both position errors against the ground truth. The default
position tolerance is 2 cm. See the [README](../README.md) for the evaluator and
test oracle commands.

## Dataset limitations and possible extensions

### Current limits

- Exactly three identical 5 cm cubes, each a different color.
- One cube moves per episode. It slides straight at constant speed without turning.
- Every default clip lasts 4 seconds. The move starts at 1 second and lasts 2.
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

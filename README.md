# Putting Objects Back

CAP5415 Computer Vision Systems project. A simulated Franka Panda identifies a
displaced tabletop object with RGB-D and returns it to its original position.
The cube baseline uses OpenCV color tracking and a top-down grasp. The
mixed-object pipeline uses pretrained models and collision-checked motion.

## Install

Use Python 3.11 and [uv](https://docs.astral.sh/uv/getting-started/installation/).
Run from the repository root.

```sh
uv sync --locked
```

The baseline uses NumPy, OpenCV, Pillow, robosuite 1.5.2, and MuJoCo 3.3.7.
The optional `vision` extra adds SciPy, PyTorch, torchvision, and Transformers.
Versions are recorded in [uv.lock](uv.lock). Camera rendering was tested on
Apple Silicon in a desktop session. Install `ffmpeg` for MP4 export.

## Generate the dataset and test the cube pipeline

The [dataset guide](docs/DATASET.md#generate-a-dataset) links the generator,
documents the scene format, and shows how to recreate the synthetic data.
The repository ships the code and seed configuration. Generated episode
files, camera frames, and model weights belong under the Git-ignored
`outputs/` directory.

This example generates one episode, records it at 5 FPS, scores the RGB-D
prediction against simulator ground truth, and runs the robot return.
Use a fresh `run` directory each time.

```sh
run=outputs/quickstart_001
uv run --locked python -m object_restore generate --config configs/dataset.toml --count 1 --output "$run/dataset"
episode="$run/dataset/episode_0001.json"
uv run --locked python -m object_restore replay --episode "$episode" --render --depth --no-video --observation-hz 5 --output "$run/observations/episode_0001"
uv run --locked python -m object_restore predict --observations "$run/observations" --method clip --output "$run/predictions.json"
uv run --locked python -m object_restore evaluate --dataset "$run/dataset" --predictions "$run/predictions.json" --output "$run/metrics.json"
uv run --locked python -m object_restore restore --episode "$episode" --predictions "$run/predictions.json"
```

`metrics.json` reports object identification and 3D start and end errors.
The return command prints placement error, lift height, and the largest
neighboring-cube shift. Add `--capture "$run/return"` to save a video of the
return. To reproduce the trajectory experiments, see the
[path experiment commands](docs/DATASET.md#path-shapes-and-near-passes).
For same-color scenes, see [instance tracking](docs/DATASET.md#visualize-detections-and-tracks).

## Run mixed-object restoration

The project has no training step. The cube baseline uses hand-written
tracking rules. The mixed-object pipeline runs inference with pretrained
Grounding DINO, SAM 2, and GG-CNN weights.

Follow the [model setup](docs/PLANNING.md#setup) to install the vision
dependencies and download the pinned weights. Then run this command from
the same shell so the model cache setting is available.

```sh
uv run --locked --extra vision python -m object_restore plan-restore --seed 5 --move can --device cpu
```

Use `--move lemon` or `--move bread` for other targets and `--clutter` to add
a cereal-box obstacle. The command prints the selected object, visual and
simulator placement errors, and any failure reason.

## Run the tests

```sh
uv run --locked python -m unittest discover -s tests -v
```

For a live simulator demo, run
`uv run --locked python toys/viewer.py --displace --side-by-side` and press
Enter in the viewer. See [local setup](docs/LOCAL_SETUP.md) for rendering
details and troubleshooting, or the [course report](report/main.tex) for
the experiments and scoring criteria.

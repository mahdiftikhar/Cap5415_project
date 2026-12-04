# Putting Objects Back

CAP5415 Computer Vision Systems Project

This project uses a simulated Franka Panda robot to identify objects that have been moved on a tabletop and return them to their original positions using RGB-D camera data.

## Installation

Python 3.11 and [uv](https://docs.astral.sh/uv/getting-started/installation/) are required. All commands should be run from the root directory of the project.

Install the required dependencies:

```sh
uv sync --locked
```

The main libraries used are:

- NumPy
- OpenCV
- Pillow
- robosuite (1.5.2)
- MuJoCo (3.3.7)
- SciPy
- PyTorch
- torchvision
- Transformers

Library versions are specified in `uv.lock`. FFmpeg is also required if exporting MP4 videos.

## Dataset Generation and Cube Pipeline

The dataset is generated through simulation, so no external dataset is required. Generated data, camera observations, and results are stored in the `outputs/` directory.

Run the following commands to generate a test episode, capture camera observations, identify the displaced object, evaluate the predictions, and return the object to its original position.

```sh
run=outputs/quickstart_001

uv run --locked python -m object_restore generate --config configs/dataset.toml --count 1 --output "$run/dataset"

episode="$run/dataset/episode_0001.json"

uv run --locked python -m object_restore replay --episode "$episode" --render --depth --no-video --observation-hz 5 --output "$run/observations/episode_0001"

uv run --locked python -m object_restore predict --observations "$run/observations" --method clip --output "$run/predictions.json"

uv run --locked python -m object_restore evaluate --dataset "$run/dataset" --predictions "$run/predictions.json" --output "$run/metrics.json"

uv run --locked python -m object_restore restore --episode "$episode" --predictions "$run/predictions.json"
```

Use a new output directory for each run. The evaluation results are saved in `metrics.json`, which contains object identification results and 3D position errors.

To record the restoration process, add `--capture "$run/return"` to the restore command.

To test cubes of the same color, set `colors = "two-red"` in the configuration file and add `--tracking instance` to the prediction command.

## Mixed-Object Pipeline

The mixed-object pipeline uses pretrained Grounding DINO, SAM 2, and GG-CNN models to identify and manipulate different objects.

Install the additional vision dependencies and download the pretrained model weights:

```sh
uv sync --locked --extra vision

mkdir -p outputs/planning/models

export HF_HOME="$PWD/outputs/planning/models/hf"

uv run --locked --extra vision hf download IDEA-Research/grounding-dino-tiny config.json model.safetensors preprocessor_config.json tokenizer.json tokenizer_config.json special_tokens_map.json vocab.txt --revision a2bb814dd30d776dcf7e30523b00659f4f141c71

uv run --locked --extra vision hf download facebook/sam2.1-hiera-tiny config.json model.safetensors preprocessor_config.json --revision de431c4043854a71d8101e17995dfe596bf101a5

curl -fL https://github.com/dougsm/ggcnn/releases/download/v0.1/ggcnn_weights_cornell.zip -o outputs/planning/models/ggcnn_weights_cornell.zip

unzip -jn outputs/planning/models/ggcnn_weights_cornell.zip ggcnn_weights_cornell/ggcnn_epoch_23_cornell_statedict.pt -d outputs/planning/models
```

From the same terminal, run:

```sh
uv run --locked --extra vision python -m object_restore plan-restore --seed 5 --move can --device cpu
```

Replace `--move can` with `--move lemon` or `--move bread` to test different objects. Add `--clutter` to include an obstacle in the scene.

The program outputs the identified object, placement errors, and the reason for failure if the restoration is unsuccessful.

## Model Training

No additional model training is required for this project. The cube pipeline uses OpenCV-based tracking, while the mixed-object pipeline uses pretrained models.

## Experiments

Run the following commands to reproduce the trajectory and movement timing experiments:

```sh
uv run --locked python scripts/path_experiment.py --output outputs/experiments/paths_001 --restore

uv run --locked python scripts/path_experiment.py --output outputs/experiments/sweep_001 --sweep --restore
```

## Testing

Run all unit tests:

```sh
uv run --locked python -m unittest discover -s tests -v
```

To view a live demonstration in the simulator, run:

```sh
uv run --locked python toys/viewer.py --displace --side-by-side
```

Press Enter in the simulator window to begin the demonstration.
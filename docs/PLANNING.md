# Vision-guided restoration

`plan-restore` runs a mixed-object scene in MuJoCo. It compares settled
reference and displaced RGB-D views, selects the displaced object, proposes
grasps from depth, and plans motions for the Panda. A fresh RGB-D view checks
where the object landed. Physics supplies grasp contact feedback and independent
benchmark measurements.

## Setup

Use the root uv environment on Apple Silicon with desktop access for MuJoCo
camera rendering. The optional models run on CPU.

```bash
uv sync --locked --extra vision
mkdir -p outputs/planning/models
export HF_HOME="$PWD/outputs/planning/models/hf"
uv run --locked --extra vision hf download \
  --revision a2bb814dd30d776dcf7e30523b00659f4f141c71 \
  IDEA-Research/grounding-dino-tiny config.json model.safetensors \
  preprocessor_config.json tokenizer.json tokenizer_config.json \
  special_tokens_map.json vocab.txt
uv run --locked --extra vision hf download \
  --revision de431c4043854a71d8101e17995dfe596bf101a5 \
  facebook/sam2.1-hiera-tiny config.json model.safetensors preprocessor_config.json
curl -fL https://github.com/dougsm/ggcnn/releases/download/v0.1/ggcnn_weights_cornell.zip \
  -o outputs/planning/models/ggcnn_weights_cornell.zip
unzip -jn outputs/planning/models/ggcnn_weights_cornell.zip '*statedict.pt' \
  -d outputs/planning/models
```

The Hugging Face downloads total about 806 MiB. If the download service has
trouble with Xet, set `HF_HUB_DISABLE_XET=1` before running the downloads.
Inference reads the local snapshots and the GG-CNN state dictionary. The model
artifacts and videos live under ignored `outputs/`.

## Run

```bash
uv run --locked --extra vision python -m object_restore plan-restore --seed 5 --move can
uv run --locked --extra vision python -m object_restore plan-restore --seed 5 --move lemon
uv run --locked --extra vision python -m object_restore plan-restore --seed 5 --move bread
uv run --locked --extra vision python -m object_restore plan-restore --seed 5 \
  --clutter --capture outputs/planning/clutter_capture
```

`--clutter` places a tall cereal box between the starting and destination
areas. `--capture` writes RGB frames and MP4 from the displaced scene onward
and needs ffmpeg and a fresh output directory. The final JSON reports
recognition, number of grasp proposals, lift, carry path segments, visual
placement error, and simulator-scored placement and neighbor errors.
A failed trial exits with status 1 and gives the stage or criterion that failed.

## Pipeline

1. Grounding DINO finds configured object categories. SAM 2 segments each
   candidate box. The system associates reference and current instances using
   category, appearance, and tabletop distance. Metric depth and external
   camera calibration provide world coordinates and obstacle bounds.
2. The pretrained Cornell GG-CNN ranks candidate grasp centers and closing
   angles from the current depth crop. Panda inverse kinematics filters
   candidates that cannot reach the pickup and return poses.
3. A joint-space planner tests the direct path and uses bidirectional
   RRT-Connect when that path intersects a collision body. It checks robot
   collision geometry against the tabletop and observed obstacle boxes in a
   private MuJoCo state. After closing the gripper, planning attaches the
   target's observed bounding box to the gripper and checks the payload
   along the carry. The live robot follows the resulting joint commands
   through robosuite's joint-position controller.
4. The gripper releases and the robot clears the view. A fresh RGB-D
   observation checks that the selected instance is back within 2.5 cm of
   its visual reference position. The evaluator also checks true 3D placement
   within 2 cm and that neighboring objects moved no more than 8 mm.

This experiment uses one movable object per episode, three known target
categories, and optionally one known obstacle category. The grasp model uses
top-down grasps with predicted yaw. The score covers object position.
Obstacle bounds come from a single stationary camera and approximate object
geometry. The implementation assumes a static scene during motion and
verifies the finish with the camera. The benchmark uses settled synthetic
layouts with small seeded variations.

See the model references for [Grounding DINO](https://arxiv.org/abs/2303.05499),
[SAM 2](https://github.com/facebookresearch/sam2), and
[GG-CNN with Cornell weights](https://github.com/dougsm/ggcnn).

# Decision log

## D001 — Use robosuite and MuJoCo for the local Mac milestone

- Date: 2026-11-15
- Status: Adopted
- Context: The previous root setup targeted RoboLab / Isaac Sim on Linux. The
  immediate requirement was a working local manipulation environment on an
  Apple Silicon Mac, before implementing project-specific behavior.
- Decision: Use robosuite's existing Panda PickPlace environment in the root
  uv project. Keep the RoboLab approach separately in Git history / branches;
  its existing submodule files are not active dependencies.
- Alternatives considered: Continue the prior Linux-targeted setup; retain a
  separate nested robosuite uv project. The user requested trying robosuite and
  subsequently consolidating it into the root setup.
- Reason and consequences: Local setup and commands are simpler. This is a
  milestone choice, not a claim that later perception or robot behavior works.
- Evidence: [Local setup and root migration](WORK_LOG.md), [dependencies](../pyproject.toml).

## D002 — Pin the tested simulator versions and support offscreen evidence

- Date: 2026-11-15
- Status: Adopted
- Context: An unconstrained install selected MuJoCo 4.0.1 and failed during
  Panda initialization. Automated viewer screenshot inspection also timed out.
- Decision: Pin robosuite 1.5.2 and MuJoCo 3.3.7, retain the official interactive
  demo, and provide a minimal offscreen frame script using the built-in task.
- Alternatives considered: Keep MuJoCo 4.0.1; rely on interactive viewing alone.
- Reason and consequences: The pinned pair passed the local simulation and
  rendering checks. The frame gives reproducible visual evidence. Dependency
  upgrades require rerunning those checks; viewer interaction remains unverified.
- Evidence: [Observed failures and successful checks](WORK_LOG.md),
  [render script](../toys/render_frame.py). Regenerate the frame with the
  command in the README; generated output is local and ignored by Git.

## D003 — Keep current instructions, work history, and decisions in Git

- Date: 2026-11-15
- Status: Adopted
- Context: This is a group project; teammates need to understand both completed
  work and why choices were made without relying on chat history.
- Decision: Maintain the README for current usage, a dated work log for evidence,
  and this decision log for consequential choices. Update relevant docs alongside
  code. AGENTS.md carries the same expectations for coding assistants.
- Alternatives considered: Keep all notes in the README or rely on chat / commit
  messages alone.
- Reason and consequences: Small Markdown files are easy to review with code
  and reuse in reports. The team must keep them accurate and distinguish verified
  outcomes from proposals. Separate decision files can be introduced later if needed.
- Evidence: [Documentation conventions and templates](README.md), [AGENTS.md](../AGENTS.md).

## D004 — Store generated results in an ignored outputs folder

- Date: 2026-11-15
- Status: Adopted
- Context: The simulator frame is a reproducible output, not a required input
  asset. The initial `artifacts/` name did not communicate that clearly.
- Decision: Write generated results to `outputs/` and ignore that folder in Git.
  Record reproduction commands and verification in the docs.
- Alternatives considered: Retain the frame in a tracked `artifacts/` folder.
- Reason and consequences: Makes disposable output explicit and keeps it out of
  source control. Teammates generate their own frames using the documented script.
- Evidence: [Output-folder change](WORK_LOG.md), [render script](../toys/render_frame.py).

## D005 — Direct object state editing with the robot pose fixed

- Date: 2026-11-16
- Status: Adopted
- Context: The displacement experiment must move one existing object, settle it,
  and capture before/after observations without robot movement or new dependencies.
- Decision: Edit the can's free-joint position using robosuite's MuJoCo bindings,
  preserve orientation, clear object velocity, and run object physics. Restore
  arm/gripper joint coordinates and zero their velocities after every physics
  step; validate settling by pose stability over a time window and floor contact.
- Alternatives considered: Robot actions/grasping exceed this step. Zero-action
  control can still move the robot slightly. Uncontrolled physics lets it fall.
  An instantaneous velocity threshold rejected persistent mesh-contact jitter.
- Reason and consequences: A single script suffices. The robot is constrained
  for this experiment, so this does not demonstrate robot control or fully free
  robot dynamics. Direct rendering avoids stale observations after state edits.
- Evidence: [Displacement experiment and checks](WORK_LOG.md),
  [script](../toys/displace_object.py), [usage](LOCAL_SETUP.md#object-displacement).

## D006 — Canonical tabletop trajectories with separate camera observations

- Date: 2026-11-17
- Status: Adopted
- Context: The first dataset milestone needs exactly three reconstructible
  objects and reproducible displacement events, without perception or manipulation.
  Existing PickPlace toys use four mesh objects and bins.
- Decision: Install `src/object_restore` through the root uv project. Assemble a
  standard robosuite table/Panda with three colored primitive boxes using a small
  scene adapter. Persist versioned scene/pose/keyframe JSON with deterministic
  per-index seeds, software/configuration provenance, and SHA-256 manifests.
  Prescribe all object poses and robot joints on each physics tick; keep optional
  RGB-D/cache/video output separate. Use standard-library TOML for configuration,
  argparse for CLI, and existing system ffmpeg for optional MP4 encoding.
- Alternatives considered: Reuse PickPlace unchanged (wrong object count/arena);
  uncontrolled dynamic pushes (unneeded contact/settling variability); image-only
  datasets (cannot reconstruct trajectories); YAML/video Python dependencies
  (unnecessary for this milestone); full simulator snapshots (redundant here).
- Reason and consequences: Explicit trajectories can be replayed without random
  state or stored pixels. Pinning guarantees scripted poses but does not represent
  unconstrained dynamics or realistic pushes. New generator behavior needs a new
  version; finalized and interrupted output directories are never overwritten.
  Replay checks simulator versions and contacts. Physics/rendering bit identity
  across versions or hardware is not promised. Future vision methods receive
  only observations/calibration; the test oracle remains in evaluation and is
  explicitly labeled as using privileged ground truth.
- Evidence: [Dataset contract](DATASET.md), [package](../src/object_restore/),
  [configuration](../configs/dataset.toml), and [validation work log](WORK_LOG.md).
  This extends the project scope; D005 still describes the preserved toy experiment.

## D007 — Allow explicit replacement of derived observation captures

- Date: 2026-11-17
- Status: Adopted
- Context: Repeated replay capture was cumbersome when existing directories were
  always refused; the user explicitly requested overwrite ability.
- Decision: Add `replay --render --overwrite` to replace recognized capture
  artifacts in the selected observation directory. Preserve unrelated files and
  nested camera captures. Mark the cache incomplete before removal and retain
  that marker if recapture fails. Dataset generation remains immutable.
- Alternatives considered: Require a fresh path every time; silently replace
  captures by default; recursively delete the entire output directory.
- Reason and consequences: Explicit replacement supports repeated experiments
  without stale frames, depth, or video from previous runs. Prior capture files
  are removed before recording, so a failed recapture does not preserve the old
  sequence. Canonical datasets, unrecognized directories, and symlink outputs
  are refused. This supersedes D006's exclusive-output behavior only for derived
  observations when the flag is supplied.
- Evidence: [Capture implementation](../src/object_restore/observations/camera.py),
  [CLI usage](DATASET.md#replay-and-observations), [tests](../tests/test_observations.py).

## D008 — Track the initial boxes by their observed colors

- Date: 2026-11-19
- Status: Adopted
- Context: The first perception milestone needs per-frame object detections,
  persistent identities, and evidence that teammates can inspect.
- Decision: Segment RGB with HSV thresholds and connected components. Keep a
  track ID per detected color and visualize its recent centers on saved frames.
  Use OpenCV at the version already resolved by the simulator dependencies.
- Alternatives considered: A pretrained detector and a position-based
  assignment algorithm. Each adds complexity for scenes where every target has
  a distinct and stable visual color.
- Consequences: This is a simple CPU baseline for the current dataset. Its
  identity assumption breaks when multiple objects share a color or a matching
  background region wins the detection. The tracker uses RGB observations
  alone. Future displacement predictions can use depth and calibration.
- Evidence: [Tracking implementation](../src/object_restore/perception/tracking.py),
  [usage](DATASET.md#visualize-detections-and-tracks), and the
  [work log](WORK_LOG.md#2026-11-19--verified-rgb-detection-and-tracking).

## D009 — Estimate cube centers from RGB-D tracks

- Date: 2026-11-19
- Status: Adopted
- Context: The evaluator needs one moved-object label and two world positions
  per episode. The RGB tracker produces per-frame masks and image coordinates.
- Decision: Back-project valid depth under each tracked mask using camera
  calibration. Estimate the center below the horizontal top face using the known
  5 cm cube height. Compare median centers from the first and last 20% of each
  sequence and select the track with the largest tabletop displacement.
- Alternatives considered: Using depth at the image centroid can return a point
  on a side face or the background. Fitting a full 3D pose adds complexity for
  upright cubes and an evaluator that scores only position and identity.
- Consequences: This is an RGB-D baseline for the scripted one-move dataset.
  Occluded tops, duplicate colors, different cube heights, or insufficient
  holds near the ends can degrade results. The predictor uses camera data and
  a shared geometry prior. The evaluator alone uses the episode ground truth.
- Evidence: [Predictor](../src/object_restore/perception/displacement.py) and
  [reproduction commands](DATASET.md#evaluation).

## D010 — Use a top-down Panda pick-and-place for the tabletop cubes

Adopted on 2026-11-19. The RGB-D predictor provides a cube identity and two
world positions. Restoration loads the recorded displaced scene once and
sends Cartesian waypoints and gripper commands through Panda's robosuite
operational-space controller. It uses the predicted tabletop coordinates and
the known cube height. MuJoCo contact verifies the grasp and release, and
the recorded original location is used to score the settled cube.

We considered extending the scripted replay and adding a general motion
planner. Driving the gripper under physics tests whether the Panda can grasp
and transport the cube. Straight, elevated waypoints cover the three-cube
benchmark without obstacle search. The policy assumes an upright 5 cm cube
in reach and scores position. It does not estimate or restore yaw.

See the [controller](../src/object_restore/simulation/restoration.py) and
[usage](../README.md#return-a-displaced-cube).

## D011 — Separate perception, grasp prediction, and motion planning

Adopted on 2026-11-19 for the mixed-object restoration experiment. Use
Grounding DINO and SAM 2 for RGB-D instance localization, a pretrained
GG-CNN depth model for grasp proposals, and joint-space path search against
depth-derived collision proxies. The grasp proposal only gives a pose.
The planner computes the individual robot motions and accounts for the
object after it is picked up. Ground truth is available for physics and
benchmark scoring.

We considered training a full manipulation policy by interaction in
simulation and running a pretrained 6-DoF grasp model. The modular approach
lets the project measure each source of error. GG-CNN permits local CPU
inference on the Apple Silicon setup and limits grasp angles to top-down yaw.
Scene association assumes the supplied categories and conservative scene
bounds. See [setup and evaluation](PLANNING.md).

## D012 — Allow up to six cubes for same-color tests

Adopted on 2026-12-01. The [original dataset](#d006--canonical-tabletop-trajectories-with-separate-camera-observations)
used three cubes. We added opt-in presets for up to six cubes with one mover.
Presets let us reuse the existing generator and replay commands instead of
maintaining a separate experiment script. The two six-cube presets share a
layout and path so we can test the effect of changing the last cube's color.
The default still uses three distinct colors.

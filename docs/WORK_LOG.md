# Work log

These initial entries were reconstructed from the setup session on 2026-11-15.
They describe local observations, not results from every group member's machine.

## 2026-11-15 — Local Panda PickPlace simulation and frame

- Inspected the existing Linux-targeted RoboLab setup and tested robosuite on
  native arm64 macOS 27.0.1 with Python 3.11.14.
- The initial robosuite 1.5.2 / MuJoCo 4.0.1 installation imported, but Panda
  initialization failed in robosuite's joint-reference bindings. MuJoCo 3.3.7
  resolved that failure.
- Ran the official `robosuite.demos.demo_random_action` through `mjpython`,
  selecting PickPlace and Panda. A `MuJoCo : base` window was detected and the
  demo completed its run. Automated window screenshot inspection timed out;
  visual interaction was not verified.
- The viewer launcher needed uv Python's library directory to resolve
  `libpython3.11.dylib`; [the launcher](../toys/viewer.py) supplies it.
- Offscreen rendering completed 20 zero-action steps, checked finite joint
  positions and a nonblank image, and saved a visually inspected 960×720
  frame (originally `artifacts/panda_pickplace.png`; now regenerated under
  `outputs/`, as recorded below).
- Rendering required running outside the automation sandbox for macOS
  window-server access. robosuite selected macOS CGL; no Linux backend was set.
- No custom environment, perception, displacement logic, or task-solving policy
  was implemented. The random-action demo does not solve PickPlace.

## 2026-11-15 — Made robosuite the root environment

- Moved the initial isolated trial into the root uv project at the user's
  request. Replaced the Linux/Isaac dependencies and setup instructions, moved
  scripts to `scripts/` and the image to `artifacts/`, and removed the nested
  project and obsolete Newton setup notes.
- The legacy RoboLab submodule remains on disk but is not a dependency.
- Verified the root environment with `uv sync --locked` and
  `uv run python scripts/render_frame.py` (using a writable temporary uv cache
  in automation). The render exited successfully after 20 steps and saved the
  frame. `git diff --check` passed.
- Current commands and limitations are in the [README](../README.md).

## 2026-11-15 — Excluded third-party code from Ruff

- Added `extend-exclude = ["third_party"]` and `force-exclude = true` to
  [pyproject.toml](../pyproject.toml) for both linting and formatting.
- Verified `ruff check --show-files .` listed only project files. Explicit
  `ruff format --check third_party` and `ruff check third_party` found no Python
  files to process. Ruff was run through a temporary uv tool environment.

## 2026-11-15 — Initialized shared documentation

- Added [AGENTS.md](../AGENTS.md) for repository guidance and
  [documentation conventions](README.md) for current instructions, work history,
  and decisions. Seeded logs with observed setup results and explicit limits.
- Documentation validation: checked relative Markdown file links and
  `git diff --check`; no simulation behavior changed.

## 2026-11-15 — Clarified generated output storage

- Renamed `artifacts/` to `outputs/`, moved the existing frame, updated the
  render destination and documentation, and ignored `outputs/` in Git.
- The frame is generated evidence, not a required simulator input. It can be
  deleted and recreated with `uv run python scripts/render_frame.py`.
- Verified the destination and Git ignore rule; `git diff --check` passed.
  Simulation behavior was unchanged and was not rerun for this path-only change.

## 2026-11-15 — Moved installation demos to toys

- Moved `scripts/viewer.py` and `scripts/render_frame.py` to `toys/` to make
  their role as installation demos and smoke checks explicit. Reserve `scripts/`
  for purposeful project utilities when needed.
- Updated current commands and file links. Earlier commands above retain their
  historical paths; use `uv run python toys/viewer.py` and
  `uv run python toys/render_frame.py` now.
- Checked Python syntax, relative documentation links, and `git diff --check`.
  This was a directory rename; simulation behavior was not changed or rerun.

## 2026-11-15 — Reviewed demos against global Python guidance

- Reviewed both project scripts, dependencies, and current documentation against
  `~/.codex/PYTHON_STYLE.md`. Kept the existing root environment and small demo
  layout; no third-party code was changed.
- Added guarded `main()` entry points, replaced simulator-output assertions with
  explicit runtime errors, and retained `finally` cleanup. The viewer now reports
  missing launcher/library configuration explicitly and preserves existing
  fallback library paths.
- `uv --cache-dir /private/tmp/cap5415-uv-cache sync --locked` passed.
  `uv --cache-dir /private/tmp/cap5415-uv-cache run python -m unittest discover -s tests -v`
  and the same command with `python -O` each passed five tests, including
  invalid output and cleanup cases. See [focused tests](../tests/test_demos.py).
- `uv --cache-dir /private/tmp/cap5415-uv-cache run python toys/render_frame.py`
  stalled at macOS window-server access in the sandbox; that process was stopped.
  Rerunning with desktop access exited successfully after 20 steps and saved
  `outputs/panda_pickplace.png`. This review did not visually inspect the PNG.
- `uv --cache-dir /private/tmp/cap5415-uv-cache run python toys/viewer.py`, with
  desktop access and selections **6: PickPlace**, **5: Panda**, reached the official
  demo loop. Ctrl+C stopped it with `KeyboardInterrupt` in the loop's frame-rate
  sleep. Visual viewer interaction remains unverified.
- The uv tool runner could not fetch Ruff because DNS was unavailable. Used the
  cached Ruff 0.17.5 executable at
  `/private/tmp/cap5415-uv-cache/archive-v0/bTXAYEiO7j2jm4co/bin/ruff` for formatting,
  `check .`, and `format --check .`; both final checks passed.
  `git diff --check` also passed. No type checker is configured in this project.

## 2026-11-15 — Explored built-in PickPlace observations and actions

- Added one `toys/explore_environment.py` reusing the
  existing Panda PickPlace setup. It prints model components, object body
  positions in world meters, available cameras, observation keys/shapes, and
  controller action bounds/semantics. It saves RGB and depth visualization PNGs,
  then resets. [API explanations](LOCAL_SETUP.md#environment-exploration) cover
  the scene structure, coordinate conventions, and depth display scaling.
- Initial execution failed importing `robosuite.utils.camera_utils` because
  optional `h5py` is absent. Replaced that import with the same clipping-plane
  conversion formula from robosuite 1.5.2; no dependency was added.
- Command: `uv --cache-dir /private/tmp/cap5415-uv-cache run python toys/explore_environment.py`,
  with macOS desktop access, existing Python 3.11 / robosuite 1.5.2 / MuJoCo 3.3.7.
  Exited successfully. At the first reset, positions rounded to four decimals:
  Milk `[0.0927, -0.3556, 0.8850]`, Bread `[0.1391, -0.2707, 0.8450]`,
  Cereal `[0.1698, -0.1555, 0.9000]`, Can `[0.0492, -0.1880, 0.8600]`.
- Observed five cameras and a seven-dimensional action with `[-1, 1]` bounds:
  base-frame OSC_POSE translation/axis-angle deltas plus gripper. Ten zero-action
  steps advanced 0.500 simulated seconds; final reward `0.0`, `done=False`,
  `info={}`. The final reset returned timestep zero and 30 observation keys.
- Saved and visually inspected [RGB](../outputs/explore_rgb.png) and
  [depth visualization](../outputs/explore_depth.png), both 960×720. Depth was
  finite and varied from 1.055 to 3.353 m along the camera axis; white is nearer.
  These generated images are ignored by Git and regenerated using the command.
- `uv --cache-dir /private/tmp/cap5415-uv-cache sync --locked` passed. Final
  cached Ruff 0.17.5 `check .`, `format --check .`, existing unit tests, and
  `git diff --check` passed. No custom task, displacement detection, grasping,
  or restoration behavior was implemented.

## 2026-11-16 — Displaced one object directly through MuJoCo state

- Removed `toys/explore_environment.py` at the user's request and replaced its
  current instructions with [one displacement experiment](../toys/displace_object.py).
  The earlier exploration entry above remains historical; its script path is now
  plain text because the file was removed. Existing viewer/render demos remain.
- Reused full PickPlace / Panda with seed 42. Selected `Can`, settled the scene,
  copied its free-joint pose, changed only x/y, cleared its six velocities, and
  called `sim.forward()`. Settled again before capturing the after frame.
  Robot arm/gripper joint coordinates were restored after each physics step;
  no robot actions or grasping were used. See [D005](DECISIONS.md#d005--direct-object-state-editing-with-the-robot-pose-fixed).
- The first velocity-based settling check failed. A diagnostic at 1, 2, 4, and
  8 simulated seconds found persistent contact-solver velocity jitter despite
  nearly constant body position. The final check measures pose over the last
  0.2 seconds after two seconds of physics: require drift below 0.5 mm and rotation
  below 0.01 rad. An initial valid destination partly hid the can behind Milk;
  the final valid destination makes the displaced can clearly visible.
- Command: `uv --cache-dir /private/tmp/cap5415-uv-cache run python toys/displace_object.py`,
  executed with macOS desktop access for offscreen rendering. Exited successfully:
  A `[0.049233, -0.187965, 0.860056]` m;
  B `[0.219962, -0.409971, 0.860047]` m;
  displacement `[0.170729, -0.222006, -0.000010]` m, magnitude `0.280062` m.
  Final settling-window drift was `0.000046` m and rotation `0.001064` rad.
- Runtime checks passed for conservative object/wall clearance, bin-floor support,
  contact penetration tolerance (1 mm), final position/height tolerance (2 mm),
  finite simulator state, and unchanged robot coordinates. These checks verify
  this fixed seeded experiment, not arbitrary placements or collision-free travel
  between A and B: the move is an instantaneous teleport.
- Saved and visually inspected [comparison](../outputs/displacement/comparison.png)
  and depth previews; verified PNG decoding, dimensions, and positive finite
  `(720, 960)` metric depth arrays. [Before RGB](../outputs/displacement/before_rgb.png)
  and [after RGB](../outputs/displacement/after_rgb.png) are 960×720; comparison is
  1920×752 including labels. Depth `.npy` files and grayscale previews share the
  camera-axis range 1.055–3.353 m. Outputs are ignored and reproducible.
- Cached Ruff 0.17.5 `check .` and `format --check .`,
  `uv --cache-dir /private/tmp/cap5415-uv-cache run python -m unittest discover -s tests -v`,
  and `git diff --check` passed. No dependencies or custom environment were added.
  Work stops at direct displacement and before/after observations.

## 2026-11-16 — Added a live displacement viewer

- Extended the existing launcher with `--displace` and the displacement script
  with `--interactive`. Command:
  `uv --cache-dir /private/tmp/cap5415-uv-cache run python toys/viewer.py --displace`.
  It opens the native viewer at A, waits for Enter, moves/settles the can and
  saves captures, then keeps B visible until Enter or window close. Physics
  does not advance during inspection; the robot remains fixed.
- Initial combined viewing/capture failed because robosuite's hidden GLFW
  window was created on mjpython's worker thread. Interactive captures now use
  native MuJoCo Renderer with macOS CGL, configured to 960×720. Offscreen mode
  retains the original robosuite capture path. No dependency was added.
- Native viewer loading reset the supplied data, initially showing an incorrect
  scene and causing the final height check to fail. Restoring the episode state
  immediately after launch and using state-only synchronization resolved it.
  N was tested first but also changes MuJoCo display colors; Enter avoids that
  conflict. Visual geometry is enabled and collision geometry hidden.
- Ran the final command with desktop access, visually inspected the actual
  live objects, and pressed Enter in the viewer. Observed the can at B with
  normal textures; terminal output confirmed all displacement checks and saved
  observations. Left that final viewer open for the user to inspect.
- Added a launcher regression test for selecting the interactive script and
  CGL. Six unit tests, cached Ruff `check .` / `format --check .`, and
  `git diff --check` passed. Existing offscreen experiment remains available.

## 2026-11-16 — Made displacement visibly move in the live viewer

- The previous live viewer showed a discontinuous jump. Added interpolation of
  the can's free-joint x/y along a hand-picked tabletop route for seed 42. The
  direct line approaches Bread, so the route follows the clear source-bin edge.
  It is a kinematic state animation with physics settling at B, not a force-driven
  slide or robot motion. Offscreen capture retains the original teleport.
- Ran `uv --cache-dir /private/tmp/cap5415-uv-cache run python toys/viewer.py --displace`
  with desktop access. Pressed Enter and observed an intermediate can position
  and the completed motion in the live viewer. Terminal confirmed 148 displayed
  poses at up to 30 frames/s; nominal speed 0.12 m/s, duration about five seconds.
- Validated the whole sampled route before moving. Added a headless simulation
  [regression test](../tests/test_displacement.py) checking each rendered pose for
  no unexpected contacts/deep penetration, small consecutive position increments,
  the requested endpoint, and unchanged robot coordinates. The test skips only
  real-time sleeps and the GUI, using the actual installed PickPlace physics.
- Seven tests, cached Ruff `check .` / `format --check .`, and `git diff --check`
  passed. No dependencies or task-solving behavior were added.

## 2026-11-16 — Added the Panda wrist-camera view

- Added `--egocentric` to the existing displacement viewer and capture script.
  It selects the built-in `robot0_eye_in_hand` camera, preserving its wrist mount
  and the fixed robot pose. The external view remains the default.
- The original 75° vertical lens cropped the can at B. Widened this mode to 100°
  and hid the native viewer side panels at launch to preserve image coverage.
  This changes camera intrinsics, not the robot or camera mounting pose.
- Ran `uv --cache-dir /private/tmp/cap5415-uv-cache run python toys/displace_object.py --egocentric`
  with desktop rendering access. It completed all placement/settling checks and
  saved wrist RGB/depth and [comparison](../outputs/displacement/robot0_eye_in_hand/comparison.png)
  separately under `outputs/displacement/robot0_eye_in_hand/`. Visually inspected
  the comparison with the can visible at both endpoints.
- Ran `uv --cache-dir /private/tmp/cap5415-uv-cache run python toys/viewer.py --displace --egocentric`.
  Observed the actual wrist-camera window and pressed Enter to view movement;
  subsequently reopened the full-width version for user inspection.
- Extended the launcher regression test to cover passing the camera flag.
  Seven tests, cached Ruff `check .` / `format --check .`, and `git diff --check`
  passed. No dependencies or perception behavior were added.

## 2026-11-16 — Displayed synchronized external and wrist views together

- Added `--side-by-side` to the displacement launcher. One GLFW window draws
  external and wrist cameras into two labeled MuJoCo viewports from the same
  model/data; no separate simulations or new dependencies. Left-camera mouse
  orbit/zoom leaves the wrist mount unchanged. Both panes retain 4:3 framing
  when resized, and the wrist uses the established 100° lens.
- Command: `uv --cache-dir /private/tmp/cap5415-uv-cache run python toys/viewer.py --displace --side-by-side`,
  with macOS desktop access. This runs ordinary Python so GLFW window creation
  stays on the main thread. Existing native single-camera modes still use
  `mjpython`. The full movement completed with 148 displayed poses and all
  endpoint, clearance, support, settling, and fixed-robot checks passing.
- Saved combined camera frames before and after movement, in addition to the
  original observations. Inspected the actual rendered
  [two-pane layout](../outputs/displacement/side_by_side_before.png). The desktop
  automation inventory did not expose the unbundled Python window; framebuffer
  snapshots verify the rendered contents without claiming automated mouse testing.
- Added a launcher regression test for main-thread side-by-side dispatch. Eight
  tests, cached Ruff `check .` / `format --check .`, and `git diff --check` passed.
  This remains the same direct-state displacement experiment.

## 2026-11-16 — Separated displacement logic from CLI and output handling

- Refactored [the existing script](../toys/displace_object.py) into cohesive
  functions in the same file. `main` connects `parse_arguments` to
  `run_experiment`; `displace_can` owns state updates, settling, and validation
  without printing, opening viewers, or writing files. `settle` returns measured
  stability for the outer reporting functions. `save_observations` owns exports.
- `open_viewer` now owns native/dual-view setup and closes its window even if
  camera configuration fails. The outer workflow retains environment cleanup
  and cancellation handling. Commands, camera modes, output names, seeded
  positions, and the animation route remain unchanged.
- Ran `uv --cache-dir /private/tmp/cap5415-uv-cache run python toys/displace_object.py`
  before and after refactoring with desktop rendering access. Compared the
  decoded pixels of five PNGs and both metric-depth NumPy arrays using
  `numpy.testing.assert_array_equal`; all seven exports matched exactly.
  Printed positions/displacement and settling measurements also matched.
- Ran a desktop side-by-side smoke test through
  `uv --cache-dir /private/tmp/cap5415-uv-cache run python -`, importing
  `run_experiment` and patching only `inspect_scene` to return True so the test
  advances without keyboard input. Both render panes, 148 animation frames,
  captures, validation, and automatic cleanup completed successfully.
- Added boundary tests for argument errors, shared depth scaling and export
  layout, viewer setup failure cleanup, and reset failure cleanup. Extended the
  physics test to verify silent core execution and rejection of invalid targets
  before state mutation. Twelve tests passed with
  `uv --cache-dir /private/tmp/cap5415-uv-cache run python -m unittest discover -s tests -v`.
  Cached Ruff `check .` / `format --check .` and `git diff --check` passed.

## 2026-11-16 — Suppressed ty missing-attribute diagnostics project-wide

- At the user's request, set `[tool.ty.rules] unresolved-attribute = "ignore"`
  in [pyproject.toml](../pyproject.toml). This suppresses missing-member reports
  for MuJoCo's compiled exports throughout the project, and also disables that
  same rule for ordinary Python attributes. Other diagnostic rules remain active.
- `ty check toys/displace_object.py --output-format concise` (ty 0.0.17) read
  the configuration successfully and emitted no `unresolved-attribute`
  diagnostics. Existing argument-type and unknown-argument diagnostics remain,
  so the command still exits with code 1. No simulation behavior changed.
- `git diff --check` passed. Simulation was not rerun for this configuration-only
  change.

## 2026-11-16 — Resolved the remaining project ty diagnostics

- Fixed the ten remaining diagnostics in the displacement script. GLFW callbacks
  now use the live handle supplied by GLFW; frame synchronization returns early
  after the window is closed. Combined snapshot calls explicitly narrow the
  viewer to `SideBySideViewer` before using its `save_path` argument.
- The default ty scan also traversed inactive RoboLab and reported missing legacy
  dependencies and vendor issues. Added `third_party/**` to ty's source exclusions,
  matching Ruff and repository scope; no third-party files were modified.
  The previously requested missing-attribute suppression remains unchanged.
- `ty check --output-format concise` passed with no diagnostics using installed
  ty 0.0.17 and cached ty 0.0.69. Documented `ty check` alongside the existing
  project checks. Added a regression test for synchronization after window close.
- `uv --cache-dir /private/tmp/cap5415-uv-cache run python -m unittest discover -s tests -v`
  passed all thirteen tests. A desktop side-by-side smoke test imported
  `run_experiment` with only `inspect_scene` patched to advance automatically;
  all 148 animation frames, state validations, image exports, and cleanup passed.
- Cached Ruff `check .`, `format --check .`, and `git diff --check` passed.
  Optional robosuite and native rendering warnings remain separate runtime
  messages; this change addresses ty diagnostics.

## 2026-11-16 — Applied Python style review fixes to displacement experiment

- Added logical code paragraphs, a live-viewer render-context assertion, and
  named animation speed/frame-rate constants in
  [the displacement script](../toys/displace_object.py). Kept simulator-result
  validation as explicit exceptions, including when Python assertions are disabled.
- Depth exports now reject empty/non-finite/nonpositive arrays and render equal
  constant-depth maps as white previews. Stage all seven RGB-D/comparison files
  before publication; replace files atomically with an `INCOMPLETE` checkpoint
  covering the multi-file update. A successful retry clears the marker.
  [Setup notes](LOCAL_SETUP.md#object-displacement) explain recovery and that
  combined viewer snapshots remain separate from this checkpoint.
- Commands: `uv --cache-dir /private/tmp/cap5415-uv-cache run python -m unittest discover -s tests -v`
  and the same discovery command with `python -O`. Both passed all 17 tests,
  including real-physics route validation and new constant-depth, invalid-depth,
  staging-failure, and interrupted-publication/retry cases in
  [the tests](../tests/test_displacement.py).
- Cached Ruff at `/private/tmp/cap5415-uv-cache/archive-v0/bTXAYEiO7j2jm4co/bin/ruff`
  passed `check .` and `format --check .`; `ty check --output-format concise`
  and `git diff --check` passed. No viewer or offscreen rendering was launched
  for this change; visual interaction remains unverified in this review.

## 2026-11-17 — Reproducible episode dataset milestone verified locally

- Implemented an installable [src package](../src/object_restore/) with versioned
  scene/pose/keyframe records, three colored tabletop boxes, deterministic seeds,
  bounded clear-route sampling, immutable output publication, checksummed manifests,
  independent scripted replay, camera-only RGB-D caches, a future prediction
  protocol, and a clearly labeled test oracle/evaluator. Preserved every toy and
  existing test. Added [TOML configuration](../configs/dataset.toml), updated the
  README/current agent scope, and documented [contracts/limits](DATASET.md).
- Environment recorded by the dataset: Python 3.11.14, robosuite 1.5.2,
  MuJoCo 3.3.7, NumPy 1.26.4, `macOS-27.0.1-arm64-arm-64bit`.
  An initial `uv --cache-dir /private/tmp/cap5415-uv-cache add numpy` attempt failed
  on DNS/network access. `uv --cache-dir /private/tmp/cap5415-uv-cache add numpy --offline`
  succeeded from cache, installed the editable package, and updated uv.lock.
- Exact generation and integration commands:

  ```bash
  uv --cache-dir /private/tmp/cap5415-uv-cache sync --locked --offline
  uv --cache-dir /private/tmp/cap5415-uv-cache run --offline python -m object_restore generate --config configs/dataset.toml --count 10
  uv --cache-dir /private/tmp/cap5415-uv-cache run --offline python -m object_restore replay --episode outputs/datasets/dataset_001/episode_0001.json
  uv --cache-dir /private/tmp/cap5415-uv-cache run --offline python -m object_restore replay --episode outputs/datasets/dataset_001/episode_0001.json --render --depth --output outputs/observations/dataset_001/episode_0001_desktop
  uv --cache-dir /private/tmp/cap5415-uv-cache run --offline python -m object_restore regenerate --episode outputs/datasets/dataset_001/episode_0001.json --output outputs/regenerated/episode_0001.json
  cmp outputs/datasets/dataset_001/episode_0001.json outputs/regenerated/episode_0001.json
  uv --cache-dir /private/tmp/cap5415-uv-cache run --offline python -m object_restore oracle --dataset outputs/datasets/dataset_001 --output outputs/evaluations/dataset_001/oracle_predictions.json
  uv --cache-dir /private/tmp/cap5415-uv-cache run --offline python -m object_restore evaluate --dataset outputs/datasets/dataset_001 --predictions outputs/evaluations/dataset_001/oracle_predictions.json --output outputs/evaluations/dataset_001/oracle_metrics.json
  ffprobe -v error -show_entries stream=codec_name,width,height,avg_frame_rate,nb_frames -show_entries format=duration -of json outputs/observations/dataset_001/episode_0001_desktop/video.mp4
  ```

- Results: finalized [10 specifications and manifest](../outputs/datasets/dataset_001/manifest.json).
  Repeating the exact generate command raised `FileExistsError`, preserving all
  finalized files; automated tests also verified every byte remained unchanged.
  Regenerated episode 1 matched byte-for-byte and by SHA-256.
  [Oracle evaluation](../outputs/evaluations/dataset_001/oracle_metrics.json)
  covered all 10: identity accuracy/success rate 1.0 and both mean position errors
  0.0 m. This verifies evaluation plumbing, not any vision capability.
- An initial sandboxed replay with `--render --depth` and the default output path
  hung after macOS window-server/Cocoa connection errors. Terminated that process;
  the failed cache retains `INCOMPLETE`. Retried with desktop access and the
  explicit `_desktop` output shown above: rendered 61 RGB PNGs and positive finite
  metric depth arrays, plus a 640×480 H.264 MP4 at 15 FPS, 4.066667 s including
  the endpoint frame. Inspected RGB frames at 0 and 3 s: the red box moved while
  green/blue boxes and Panda stayed fixed. The [video](../outputs/observations/dataset_001/episode_0001_desktop/video.mp4)
  and [calibration/timestamps](../outputs/observations/dataset_001/episode_0001_desktop/observations.json)
  are ignored local artifacts.
- A Python integration check loaded the checksummed saved dataset, called `replay`
  on episodes 1/5/10, and loaded the pixel-only cache with `load_observations`.
  All three replays completed 2,000 physics steps and approximately 4 s, with
  maximum position error 0.0 m. All 61 depth maps were finite; timestamps span
  0–4 s. RGB arrays at 0/1 s and 3/4 s were exactly equal, and the initial/final
  images differed. The generated/regenerated SHA-256 values matched. Evidence:
  [smoke-check results](../outputs/evaluations/dataset_001/smoke_checks.json).
- Exact automated/static verification commands:

  ```bash
  uv --cache-dir /private/tmp/cap5415-uv-cache run --offline python -m unittest discover -s tests -v
  /private/tmp/cap5415-uv-cache/archive-v0/bTXAYEiO7j2jm4co/bin/ruff check .
  /private/tmp/cap5415-uv-cache/archive-v0/bTXAYEiO7j2jm4co/bin/ruff format --check .
  ty check --output-format concise
  git diff --check
  ```

  All 35 tests passed (17 preserved, 18 new). Coverage includes 100 seeded scene
  samples, roundtrip/validation/clearance failures, immutable datasets and cache
  publication, regeneration, real replay timing/robot/final poses, camera axes
  and depth conversion, and metric boundary/error cases. Ruff lint/format, ty,
  and diff whitespace checks passed. Initial Ruff findings were corrected;
  ty's optional-depth test diagnostics were resolved with explicit assertions.
- Limitations: replay constrains all object and robot poses after each physics
  tick rather than simulating free pushes; version 1 supports upright boxes with
  constant orientation and one straight-line displacement. Only the existing Mac
  was tested; physics/rendering may differ across hardware/software. Replay rejects
  mismatched robosuite/MuJoCo versions. No visual detector, grasping, planning, or
  restoration was started. No commits, pushes, or branch changes were made.

## 2026-11-17 — Captured an egocentric episode observation sequence

- Added `replay --render --egocentric` to select Panda's existing
  `robot0_eye_in_hand` mount with a 100° vertical FOV, matching the preserved toy.
  The episode and robot trajectory are unchanged. Default wrist output is
  separated beneath the episode's observation directory; explicit `--output`
  retains its usual exclusive-directory behavior. Camera metadata now records
  the selected name, and calibration reads the actual selected lens and pose.
- Command (with macOS desktop rendering access):

  ```bash
  uv --cache-dir /private/tmp/cap5415-uv-cache run --offline python -m object_restore replay --episode outputs/datasets/dataset_001/episode_0001.json --render --depth --egocentric
  ```

- Result: 2,000 physics steps, 0.0 m maximum position error, and 61 RGB-D frames
  at 640×480, 15 FPS, spanning 0–4 s. Inspected frames at 0/3 s: the displaced
  red box changes position; the green/blue boxes stay fixed. The wrist housing
  partly hides the red box at the start; it is fully visible in the later frame.
  No camera mount/robot repositioning was introduced to hide this limitation.
  [Video](../outputs/observations/dataset_001/episode_0001/robot0_eye_in_hand/video.mp4)
  and [metadata](../outputs/observations/dataset_001/episode_0001/robot0_eye_in_hand/observations.json)
  are local ignored artifacts. `ffprobe` confirmed 61 frames at 15 FPS/640×480.
  A pixel-cache integration check verified positive finite depth, timestamp
  endpoints, changed initial/final RGB, 100° intrinsic calibration, and all ten
  original dataset checksums via `load_dataset`.
- Verification: `uv --cache-dir /private/tmp/cap5415-uv-cache run --offline python -m unittest discover -s tests -v`
  passed all 36 tests, including the new wrist-selection/lens/world-calibration
  regression. `ty check --output-format concise`, cached Ruff `check .` and
  `format --check .`, and `git diff --check` passed. Existing external capture
  paths and canonical episode validation remain unchanged.

## 2026-11-17 — Added explicit observation capture overwrite

- Added `replay --render --overwrite` at the user's request. It clears recognized
  frame/depth/video/log/metadata files from an existing capture directory, while
  preserving unrelated files and nested camera captures. Default exclusive
  behavior remains available without the flag. Canonical dataset generation and
  episode files remain protected. Recapture marks output `INCOMPLETE` before
  removing old artifacts; failures leave the cache visibly incomplete.
- Verified real replacement of the existing wrist RGB-D capture using desktop
  rendering access:

  ```bash
  uv --cache-dir /private/tmp/cap5415-uv-cache run --offline python -m object_restore replay --episode outputs/datasets/dataset_001/episode_0001.json --render --depth --egocentric --overwrite
  ffprobe -v error -show_entries stream=nb_frames -of json outputs/observations/dataset_001/episode_0001/robot0_eye_in_hand/video.mp4
  ```

  Replay completed 2,000 steps with 0.0 m maximum position error. The replaced
  MP4 has 61 frames; `load_observations` loaded 61 records with no `INCOMPLETE`
  marker, and `load_dataset` verified all ten original episode checksums.
- `uv --cache-dir /private/tmp/cap5415-uv-cache run --offline python -m unittest discover -s tests -v`
  passed all 38 tests. New tests cover shorter RGB-only replacement removing stale
  frames/depth/video, preserving notes/nested captures, retrying incomplete
  captures, and refusing datasets, unrelated directories, and symlink outputs.
  The first new test's mock returned depth for an RGB-only request; corrected
  the mock to match the capture contract before rerunning.
- Cached Ruff `check .` / `format --check .`, `ty check --output-format concise`,
  and `git diff --check` passed. Updated README and dataset usage. No commits or
  branch changes were made.

## 2026-11-19 — Verified RGB detection and tracking

- Added `track` to segment the three colored boxes and associate their detections
  over time. It writes annotated frames, an optional MP4, and timestamped
  detection records. The overlays show masks, IDs, boxes, and recent center
  trails. The command reads a finalized observation cache and uses RGB for
  detection and tracking.
- Ran on saved external and wrist RGB captures on the local Mac:

  ```bash
  uv --cache-dir /private/tmp/cap5415-uv-cache run --locked --offline python -m object_restore track --observations outputs/observations/dataset_001/episode_0001_desktop --output outputs/perception/episode_0001
  uv --cache-dir /private/tmp/cap5415-uv-cache run --locked --offline python -m object_restore track --observations outputs/observations/dataset_001/episode_0001/robot0_eye_in_hand --output outputs/perception/episode_0001_wrist
  ```

- Each capture had three detections with consistent IDs across all 61 frames.
  In the external view, the red center moved from (327, 213) to (288, 332)
  pixels. The green and blue centers remained fixed. Visually checked the
  overlays at 2.00 s in both views. `ffprobe` reported 640×480 at 15 FPS with
  61 frames for both MP4s, and ffmpeg decoded both without errors.
  [External video](../outputs/perception/episode_0001/tracks.mp4) and
  [wrist video](../outputs/perception/episode_0001_wrist/tracks.mp4).
- The initial batch cache attempt failed because that cache retained its
  MP4 and metadata but lacked the referenced RGB PNGs. The successful runs
  used the retained per-camera PNGs.
- Locked uv sync, all 41 unit tests, Ruff lint and format checks, ty, and
  `git diff --check` passed. The baseline assumes one object per target
  color and reports 2D tracks. Movement classification and 3D localization
  remain follow-up work.

## 2026-11-19 — Scored RGB-D displacement predictions

- Added `predict` to back-project RGB mask pixels with metric depth and camera
  calibration, estimate the centers of upright 5 cm cubes, and select the track
  with the largest change in tabletop position between endpoint windows. The
  predictor read the saved observations and camera calibration. The episode
  ground truth was read by `evaluate`.
- Captured all ten episodes from the fixed external camera and fixed wrist
  camera on macOS. Each replay used `--render --depth --no-video
  --observation-hz 5`, plus `--egocentric` for the wrist. Each capture contained
  21 frames. The capture roots were
  `outputs/observations/dataset_001_rgbd_eval` and
  `outputs/observations/dataset_001_wrist_rgbd_eval`. The [dataset guide](DATASET.md#evaluation)
  gives the capture loop and commands. Ran the following in the locked uv
  environment with `--offline` and the local uv cache:

  ```bash
  uv run python -m object_restore predict --observations outputs/observations/dataset_001_rgbd_eval --output outputs/evaluations/dataset_001/rgbd_vision_predictions.json
  uv run python -m object_restore evaluate --dataset outputs/datasets/dataset_001 --predictions outputs/evaluations/dataset_001/rgbd_vision_predictions.json --output outputs/evaluations/dataset_001/rgbd_vision_metrics.json
  uv run python -m object_restore predict --observations outputs/observations/dataset_001_wrist_rgbd_eval --output outputs/evaluations/dataset_001/wrist_rgbd_vision_predictions.json
  uv run python -m object_restore evaluate --dataset outputs/datasets/dataset_001 --predictions outputs/evaluations/dataset_001/wrist_rgbd_vision_predictions.json --output outputs/evaluations/dataset_001/wrist_rgbd_vision_metrics.json
  ```

- Both cameras scored 10/10 on identity and 10/10 overall at the 20 mm tolerance.
  Mean original/final errors were 1.54/1.54 mm for the external camera and
  2.53/1.42 mm for the wrist camera. The largest position error was 11.55 mm
  for the initial wrist estimate of episode 0003. A rerun of external
  prediction and scoring produced byte-identical JSON.
  [External metrics](../outputs/evaluations/dataset_001/rgbd_vision_metrics.json)
  and [wrist metrics](../outputs/evaluations/dataset_001/wrist_rgbd_vision_metrics.json).
- Locked uv sync, all 43 tests, Ruff lint and format checks, ty, and
  `git diff --check` passed. The scores measure ten scripted scenes with
  distinct colors and known cube dimensions. Generalization to other objects
  and camera motion remains untested.

## 2026-11-19 — Returned displaced cubes with the simulated Panda

- Added `restore` to reconstruct the episode's displaced state once and use
  the RGB-D prediction to pick up and return the cube through robosuite actions.
  Success requires grasp contact, at least 8 cm of lift, release onto the
  tabletop, placement within 2 cm of the recorded original center, and no more
  than 5 mm of movement of either neighboring cube.
- Ran the following on the Apple Silicon Mac with locked robosuite 1.5.2 and
  MuJoCo 3.3.7. The input files came from the external and wrist RGB-D runs
  above. A fresh external prediction run reproduced the same JSON.

  ```bash
  mkdir -p outputs/restoration
  for camera in rgbd_vision wrist_rgbd_vision; do
    predictions="outputs/evaluations/dataset_001/${camera}_predictions.json"
    for episode in outputs/datasets/dataset_001/episode_*.json; do
      uv run --locked python -m object_restore restore --episode "$episode" --predictions "$predictions"
    done | jq -s . > "outputs/restoration/${camera}_results.json"
  done
  uv run --locked python -m object_restore restore --episode outputs/datasets/dataset_001/episode_0001.json --predictions outputs/evaluations/dataset_001/rgbd_vision_predictions.json --capture outputs/restoration/episode_0001_demo
  ```

- External and wrist predictions each returned the correct cube in 10 of 10
  episodes. The largest settled placement errors were 6.15 mm and 9.48 mm,
  respectively. The other cubes shifted at most 0.22 mm. Episode 0001 lifted
  the red cube 12.67 cm and settled it 0.96 mm from its original position.
  [External results](../outputs/restoration/rgbd_vision_results.json),
  [wrist results](../outputs/restoration/wrist_rgbd_vision_results.json),
  [episode 0001 video](../outputs/restoration/episode_0001_demo/video.mp4).
- An initial tool yaw put the Panda near a joint limit. Aligning the top-down
  orientation with the reset yaw resolved that approach error. The first batch
  also found a retreat with lateral tracking error after successful placement.
  The retreat now checks vertical clearance, and the final batch verified it.
  The sandboxed render stalled at macOS desktop initialization. With desktop
  access the MP4 rendered 151 frames at 640×480 and 10 FPS, decoded without
  errors, and showed the displaced cube, grasp, transport, and release.
- Locked uv sync, all 46 tests, Ruff lint and format checks, ty, and
  `git diff --check` passed. The benchmark assumes known cube dimensions, a
  clear tabletop, and one displaced cube. It scores returned position. Yaw
  restoration and physical hardware remain outside the verified scope.

## 2026-11-19 — Planned mixed-object restoration from pretrained RGB-D models

- Implemented `plan-restore` on the vision-guided planning branch. Grounding
  DINO and SAM 2 identify instances and produce depth-derived obstacle bounds.
  A pretrained GG-CNN model proposes grasp centers and angles. The Panda
  follows joint-space paths computed with inverse kinematics and collision
  checks. A separate RGB-D observation verifies the released object.
- Ran on Apple Silicon in the locked environment with CPU model inference.
  [Setup and model revisions](PLANNING.md#setup).

  ```bash
  uv run --locked --extra vision python -m object_restore plan-restore --seed 5 --move can
  uv run --locked --extra vision python -m object_restore plan-restore --seed 8 --move can
  uv run --locked --extra vision python -m object_restore plan-restore --seed 5 --move lemon
  uv run --locked --extra vision python -m object_restore plan-restore --seed 5 --move bread
  uv run --locked --extra vision python -m object_restore plan-restore --seed 5 --clutter --capture outputs/planning/obstacle_demo
  ```

- All four mixed-object trials returned the selected object. Final placement
  errors ranged from 4.15 to 11.28 mm. The largest neighboring shift was
  0.74 mm. These four trials are a smoke test of the pipeline.
  [Mixed-object metrics](../outputs/planning/mixed_object_results.json).
- In the clutter trial, the direct carry edge was rejected and the planner
  generated a nine-segment carry path around the cereal box. The can settled
  8.74 mm from its original position and the largest neighboring shift was
  0.48 mm. The video decoded without errors and showed the can carried around
  the carton. [Clutter metrics](../outputs/planning/obstacle_result.json) and
  [video](../outputs/planning/obstacle_demo/video.mp4).
- Early trials measured the objects' initial drop to the table as placement and
  neighbor error. Both reference and displaced views now use settled scenes.
  In the first clutter attempt the projected masks merged the can and carton.
  Separating the mask in tabletop coordinates recovered distinct components.
  The current benchmark covers static clutter and known categories. GG-CNN
  proposes top-down grasps and the evaluator scores position.
- Locked uv sync, all 50 unit tests, Ruff lint and format checks, ty, and
  `git diff --check` passed.

## 2026-11-28 — Added detection of separate regions with the same color

- Added [`detect_box_instances()`](../src/object_restore/perception/tracking.py)
  to keep all connected regions that pass the existing size filter. The
  existing detector still keeps the largest region per color, and both
  detectors share the same HSV thresholds.

## 2026-11-28 — Added tracking for objects with the same color

- Added [`InstanceTracker`](../src/object_restore/perception/tracking.py).
  It uses tabletop distance to match nearby detections of the same color and
  keeps separate IDs for each object. An ID can survive one missed frame.

## 2026-11-28 — Added instance tracking to the predict command

- Added `predict --tracking instance` to detect separate color regions and
  track their tabletop positions. The prediction keeps the selected track's
  color and local ID. Plain `predict` still uses the original color tracker.

## 2026-11-28 — Added a two-red-cube scene option

- Added `generate --colors two-red` for scenes with two red cubes and
  one blue cube. Each red cube has a separate ground-truth label. The default
  scene uses three distinct colors.

## 2026-11-28 — Connected instance predictions to cube restoration

- Restoration resolves a track label to the same-color cube near the predicted
  pickup in the displaced simulator scene. The existing Panda controller uses
  the predicted pickup and return positions.

## 2026-12-01 — Tested tracking with more same-color cubes

- Added the presets documented in the [dataset guide](DATASET.md). Generated
  one episode per preset with
  `python -m object_restore generate --colors PRESET --count 1 --output ROOT/dataset`.
  Replayed each with `--render --depth --no-video --observation-hz 5` and ran
  `predict --tracking color` and `predict --tracking instance` on the same frames.
- Instance tracking kept both endpoint errors below 3 mm in each new
  recording. The two six-cube scenes shared a layout and path. The larger
  scenes were tested through prediction. See the [report](../report/main.tex)
  and [local metrics](../outputs/red_count_20261201/metrics.json).

## 2026-12-02 — Compared cube capture rates and reran mixed-object restoration

Ran the same ten seeded, distinct-color erratic cube episodes at 5 and 15 FPS
with external RGB-D capture. Each recording was processed with both the
snapshot and full-clip methods, then used for a Panda restoration attempt.
The recordings contain 21 or 61 frames per episode, including both endpoints.

| FPS | Method | Correct object | Mean start error (mm) | Mean end error (mm) | Returns | Mean placement error (mm) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 5 | snapshot | 10/10 | 2.43 | 1.70 | 10/10 | 3.38 |
| 5 | clip | 10/10 | 1.54 | 1.54 | 10/10 | 2.42 |
| 15 | snapshot | 10/10 | 2.43 | 1.70 | 10/10 | 3.38 |
| 15 | clip | 10/10 | 1.54 | 1.54 | 10/10 | 2.42 |

Both capture rates gave the same identification and restoration outcomes.
Clip reduced mean start error at both rates. These paired trials cover one
moved cube per scene under simulated camera conditions.

Ran the mixed-object wrist RGB-D pipeline with CPU inference, seed 5, and
no added clutter. This pipeline uses settled reference and displaced views.

| Moved object | Selected object | Visual placement error (mm) | Simulator placement error (mm) | Neighbor shift (mm) | Outcome |
| --- | --- | ---: | ---: | ---: | --- |
| Can | can | 2.94 | 2.89 | 0.05 | Passed |
| Lemon | lemon | 8.21 | 8.61 | 0.03 | Passed |
| Bread | bread | 27.67 | 27.92 | 0.24 | Failed placement verification |

The bread was identified and lifted but exceeded the 25 mm visual placement
tolerance. A repeat produced byte-identical JSON. This is one scene seed per
object, with a repeat of the failed condition.

Reproduce the cube run using the [dataset guide](DATASET.md#evaluation)
with `generate --config configs/erratic.toml --count 10`,
`replay --observation-hz 5` and `--observation-hz 15`, and
`predict --method snapshot` and `--method clip`. Evaluate each set and
run `restore` on every episode with its matching predictions.
For mixed objects, follow the [model setup](PLANNING.md#setup) and use
`plan-restore --seed 5 --move <object> --device cpu`.

Local JSON outputs are under `outputs/experiments/mahad_frame_rate_20261202_124156` and `outputs/experiments/mahad_mixed_20261202_124210`.

## 2026-12-02 — Extended the cube comparison to 1 FPS

Replayed the same ten erratic episodes with `replay --observation-hz 1` and
reran prediction, evaluation, and restoration for both methods. Each episode
had five RGB-D frames at seconds 0 through 4.

| Method | Correct object | Mean start error (mm) | Mean end error (mm) | Returns | Mean placement error (mm) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Snapshot | 10/10 | 1.54 | 1.54 | 10/10 | 2.42 |
| Full clip | 10/10 | 1.54 | 1.56 | 10/10 | 2.24 |

The snapshot estimator used a single observation at each endpoint because
its windows span the first and last 20% of the four-second clip. The capture
schedule sampled both endpoints exactly. Raw results are under
`outputs/experiments/mahad_frame_rate_20261202_124156` with the `1fps` prefix.

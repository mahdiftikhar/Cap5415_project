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

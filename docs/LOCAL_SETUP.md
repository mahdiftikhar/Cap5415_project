# Local setup notes

Run commands from the repository root. See the [quick start](../README.md)
for installation and demo commands.

No activation is needed. Python 3.11 is selected by `.python-version`; the first
sync can download it if necessary. If uv's default cache is unwritable, add
`--cache-dir /private/tmp/cap5415-uv-cache` immediately after `uv`.

## Files and APIs

`toys/` contains installation demos and smoke checks. These do not implement the
project's object detection or manipulation behavior.

- `pyproject.toml` pins robosuite 1.5.2 and MuJoCo 3.3.7; `uv.lock` records all
  dependency versions. `.venv/` is local and ignored by Git.
- `toys/viewer.py` only launches the official random-action demo through `mjpython`.
  It supplies uv Python's library directory using `sysconfig` to fix the
  observed `libpython3.11.dylib` lookup failure and preserves existing fallback
  library paths. Missing launcher or library configuration raises a descriptive
  error. It defines no environment or robot control logic.
- `toys/render_frame.py` uses documented `suite.make`, `env.reset`, `env.step`, and
  `env.close` APIs with the built-in `PickPlace` and `Panda`. It runs 20 zero-action
  simulation steps, checks finite joint positions and a nonblank RGB observation,
  then writes a PNG using Pillow. The default OpenGL image is flipped vertically
  for conventional PNG orientation. It adds no custom task, policy, or perception.

Both scripts start their workflows only when executed directly. The render
checks raise runtime errors even with `python -O`, and the environment is closed
if reset, stepping, validation, or saving fails after construction.

## Code checks

Run the focused tests without opening a simulator window:

```bash
uv run python -m unittest discover -s tests -v
uv run python -O -m unittest discover -s tests -v
uvx ruff check .
uvx ruff format --check .
ty check
git diff --check
```

The tests cover invalid simulator outputs, cleanup on failure, and viewer
configuration and handoff. They mock simulator access; the render smoke test
and interactive demo still need separate verification.

**robosuite** provides the Panda model, objects, bins, PickPlace task, default
controller, action/observation interface, and demo. **MuJoCo** supplies the physics
engine, collision/contact simulation, rendering, native viewer, and `mjpython`
launcher. Pillow only saves the image.

## Verified locally

On native arm64 macOS 27.0.1 with Python 3.11.14:

- Both packages imported successfully.
- The official random-action demo instantiated Panda PickPlace, created a
  `MuJoCo : base` window, and completed its run. Automated window screenshot
  inspection timed out, so visual viewer interaction was not verified.
- The offscreen script exited successfully after 20 steps and produced a
  visually inspected 960×720 RGB PNG showing Panda, all four objects, and bins.
- Rendering used the macOS CGL backend selected by robosuite; no Linux rendering
  environment variables were set.

The initial unconstrained install selected MuJoCo 4.0.1, which failed during
robosuite's Panda joint-reference setup. Pinning 3.3.7 resolved that failure.
Private-macro, optional `robosuite_models`, and GR1 whole-body IK warnings are
emitted by robosuite but do not prevent this Panda test.

The automation sandbox blocked native window-server access: the viewer aborted
and an offscreen attempt stalled there. Both were rerun outside that sandbox;
run the commands in a normal macOS terminal. macOS itself supports this viewer.

Official references: [installation](https://robosuite.ai/docs/installation.html),
[basic APIs](https://robosuite.ai/docs/basicusage.html),
[demo source](https://github.com/ARISE-Initiative/robosuite/blob/v1.5.2/robosuite/demos/demo_random_action.py),
[MuJoCo Python/viewer](https://mujoco.readthedocs.io/en/stable/python.html).

## Environment exploration

The terminal-only `toys/explore_environment.py` was removed on 2026-11-16 at the
user's request. Its observed results remain in the [work log](WORK_LOG.md).
The current experiment is described below.

## Object displacement

For both live views in one synchronized window, run
`uv run python toys/viewer.py --displace --side-by-side`. The left pane shows an
external camera and the right shows the fixed robot wrist camera at 100° vertical
field of view. Press Enter to start movement, and Enter again, Escape, or close
to finish. Drag/scroll in the left pane to orbit/zoom that view independently.
Both panes preserve 4:3 framing on resize and render the same simulation state.
The combined views are saved as `outputs/displacement/side_by_side_before.png`
and `side_by_side_after.png`, in addition to the existing captures.

This mode draws two MuJoCo `mjr_render` viewports with the already-installed GLFW
package; it creates its window on Python's main thread rather than using
`mjpython`. It adds no dependency. Existing single-camera modes remain available.

Run `uv run python toys/viewer.py --displace` in a normal macOS terminal for a
live view of the existing full Panda `PickPlace` scene. Orbit/zoom with the mouse;
press **Enter in the viewer** to move the can, then Enter again or close the
window to finish. Physics pauses during inspection. Closing before the move
cancels without writing new outputs. Use camera controls rather than Reset or
joint-edit controls while inspecting the experiment.

`uv run python toys/displace_object.py` retains the offscreen mode and `agentview`
captures. Both modes save `outputs/displacement/comparison.png`.

For a robot egocentric view, run
`uv run python toys/viewer.py --displace --egocentric`. This selects the existing
`robot0_eye_in_hand` camera attached to Panda's wrist, keeping its mount and the
robot pose unchanged. The default 75° vertical field of view crops the can at B;
this mode widens it to 100° to include both endpoints. The fixed camera looks
down from the gripper, so its orientation differs from the external view.
Viewer side panels start hidden to preserve the image's horizontal coverage.
Omit `--egocentric` to return to the external orbitable view.

RGB, metric depth, and comparison files for this camera go into
`outputs/displacement/robot0_eye_in_hand/`, preserving the external captures.
`uv run python toys/displace_object.py --egocentric` captures the same wrist
observations offscreen without opening a viewer.

The [single experiment script](../toys/displace_object.py) selects `Can`, lets the
initial scene settle, and records position A and RGB/depth. It copies the can's
free-joint `qpos` (`[x, y, z, qw, qx, qy, qz]`), changes only x/y to a clear
position inside the source bin, calls `sim.data.set_joint_qpos(...)`, clears its
six-component velocity with `set_joint_qvel(...)`, and calls `sim.forward()` to
refresh derived state. It then lets physics settle and records position B.
Positions are body origins in world-frame meters, obtained from simulator state.

Interactive mode interpolates through 148 intermediate poses along hand-picked
tabletop waypoints for seed 42, at up to 30 frames/s and approximately 0.12 m/s
(about five seconds). The detour avoids Bread, which lies near the direct line.
Every sampled pose is checked for object/wall clearance before movement starts.
The viewer synchronizes after each state edit so motion is visible. This is
kinematic state animation, not force-driven sliding or a robot action. Physics
settles the can at the endpoint. Offscreen mode retains the direct teleport.

Settling runs two seconds of physics before and after teleporting. No robot
controller actions are issued: each physics step restores the Panda arm/gripper
joint coordinates and clears their velocities, so the robot pose stays fixed.
This constrains the robot for this experiment; it is not a robot control policy.
Free objects still evolve under gravity and contacts. The final 0.2-second window
must stay within 0.5 mm position drift and 0.01 rad orientation change. This
allows small mesh-contact solver jitter rather than requiring exact zero velocity.

Placement uses conservative object footprint circles, source-bin bounds, and a
clearance margin. After settling the can must contact only the source-bin floor,
with no penetration deeper than 1 mm, remain within 2 mm of the requested x/y
and original height, and leave robot joint coordinates unchanged. These checks
apply to the fixed seeded setup, not arbitrary objects or placements.

Offscreen mode uses `sim.render(..., depth=True)` for fresh captures. Interactive
mode uses `mujoco.viewer.launch_passive` and native `mujoco.Renderer` for RGB and
metric depth. The launcher selects macOS CGL before importing MuJoCo: robosuite's
hidden GLFW capture window cannot be created on mjpython's worker thread. Native
viewer initialization resets data, so the script restores the settled episode
state immediately after opening it. It synchronizes state while inspecting and
shows visual geometry. Both capture paths avoid cached observations. Saved outputs:

- `before_rgb.png`, `after_rgb.png`: 960×720 RGB views.
- `comparison.png`: labeled before/after views, left/right.
- `before_depth_m.npy`, `after_depth_m.npy`: camera-axis depth arrays in meters.
- `before_depth.png`, `after_depth.png`: white-near / black-far previews using
  the same depth range for both frames. Identical constant-depth maps produce
  white previews; metric depth arrays retain their original values.

The seven RGB-D/comparison exports are staged before replacing existing files.
If `INCOMPLETE` exists in the output directory, publication was interrupted;
do not treat those files as a complete observation pair. Rerun the experiment
successfully to replace all seven exports and clear the marker. Combined viewer
snapshots are saved separately and are not covered by this checkpoint.

Offscreen depth conversion uses robosuite's clipping-plane formula locally because its
`camera_utils` import requires optional `h5py`. No dependencies were added. Both
offscreen image modalities are flipped vertically from OpenGL orientation;
native MuJoCo captures already have upright orientation and metric depth. Generated
outputs are ignored by Git; rerunning the command overwrites this experiment's
files. The environment is always closed with `finally`.

Official references: [MuJoCo free-body state manipulation](https://mujoco.readthedocs.io/en/3.2.2/overview.html),
[robosuite simulation bindings](https://github.com/ARISE-Initiative/robosuite/blob/v1.5.2/robosuite/utils/binding_utils.py),
and [depth-conversion source](https://github.com/ARISE-Initiative/robosuite/blob/v1.5.2/robosuite/utils/camera_utils.py).

This step stops at direct state displacement and before/after capture.

The script keeps responsibilities separate within the same file:
`parse_arguments` handles the CLI, `displace_can` updates/settles/validates MuJoCo
state without file or terminal I/O, `open_viewer` owns viewer setup and cleanup,
and `save_observations` writes images/depth. `run_experiment` coordinates these
operations with explicit options; `main` only connects parsed options to it.

The project disables ty's `unresolved-attribute` rule in `pyproject.toml` because
the installed MuJoCo bindings have no type stubs for their compiled exports.
This applies project-wide, including ordinary Python attributes. Other ty rules
remain enabled. `ty check` checks project-owned code and excludes the inactive
`third_party/` tree, matching Ruff's scope. Use `uvx ty check` if ty is not installed.

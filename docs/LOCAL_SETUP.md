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

This milestone stops at local installation, an existing environment, and rendering.

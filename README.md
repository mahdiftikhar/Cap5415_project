# CAP5415 Project — robosuite on Apple Silicon

Team records: [documentation guide](docs/README.md),
[work log](docs/WORK_LOG.md), and [decision log](docs/DECISIONS.md).
Repository guidance for coding assistants is in [AGENTS.md](AGENTS.md).

This branch uses robosuite and MuJoCo as its root uv environment.
Run the commands below from the repository root. The existing RoboLab submodule
is no longer a dependency; its local files have been left untouched.

## Reproduce

```bash
uv sync --locked
uv run python scripts/viewer.py
```

Choose **6 (PickPlace)**, then **5 (Panda)**. This launches the installed,
unmodified `robosuite.demos.demo_random_action` example. The demo samples random
actions for 10,000 steps; it does not solve the task. Use Ctrl+C in the terminal
to stop early. The MuJoCo window supports mouse camera interaction.

To produce a frame without an interactive viewer:

```bash
uv run python scripts/render_frame.py
```

Generated output: `outputs/panda_pickplace.png`. The script creates this folder;
it is ignored by Git and can be deleted and regenerated with the command above.

No activation is needed. Python 3.11 is selected by `.python-version`; the first
sync can download it if necessary. If uv's default cache is unwritable, add
`--cache-dir /private/tmp/cap5415-uv-cache` immediately after `uv`.

## Files and APIs

- `pyproject.toml` pins robosuite 1.5.2 and MuJoCo 3.3.7; `uv.lock` records all
  dependency versions. `.venv/` is local and ignored by Git.
- `scripts/viewer.py` only launches the official random-action demo through `mjpython`.
  It supplies uv Python's library directory using `sysconfig` to fix the
  observed `libpython3.11.dylib` lookup failure. It defines no environment or
  robot control logic.
- `scripts/render_frame.py` uses documented `suite.make`, `env.reset`, `env.step`, and
  `env.close` APIs with the built-in `PickPlace` and `Panda`. It runs 20 zero-action
  simulation steps, checks finite joint positions and a nonblank RGB observation,
  then writes a PNG using Pillow. The default OpenGL image is flipped vertically
  for conventional PNG orientation. It adds no custom task, policy, or perception.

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

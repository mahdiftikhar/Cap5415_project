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
  `libpython3.11.dylib`; [the launcher](../scripts/viewer.py) supplies it.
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

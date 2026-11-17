# CAP5415 — Computer Vision Systems

A group project working toward a robot arm that detects displaced objects and
returns them to their original positions.

**Current milestone:** local simulation with robosuite + MuJoCo on Apple Silicon.
Panda PickPlace runs and renders frames. Perception and task-solving behavior
are still to come.

## Quick start

Requires [uv](https://docs.astral.sh/uv/getting-started/installation/).
Run from the project root:

```bash
uv sync --locked
uv run python toys/viewer.py
```

Choose **6: PickPlace**, then **5: Panda**. Press **Ctrl+C** to stop.

To save a rendered frame instead:

```bash
uv run python toys/render_frame.py
```

The image is saved to `outputs/panda_pickplace.png` (ignored by Git).
`toys/` contains installation demos and smoke checks.

To watch external and robot wrist views side by side:

```bash
uv run python toys/viewer.py --displace --side-by-side
```

Both panes show the same scene and movement. Press **Enter** to start; drag/scroll
in the left pane to orbit/zoom. Enter again, Escape, or window close finishes.

To use the original single external view:

```bash
uv run python toys/viewer.py --displace
```

Drag the mouse to orbit and scroll to zoom. Press **Enter in the viewer** to watch
the can travel along a clear tabletop route over about five seconds; inspect the
result, then press Enter again or close the window to finish.

For the robot's wrist-mounted egocentric view of the same movement:

```bash
uv run python toys/viewer.py --displace --egocentric
```

This uses `robot0_eye_in_hand` with a wider 100° vertical field of view. Its
RGB/depth captures are saved separately in `outputs/displacement/robot0_eye_in_hand/`.

To run the same experiment offscreen and capture before/after views:

```bash
uv run python toys/displace_object.py
```

This offscreen experiment moves the can within its source bin, keeps the robot
pose fixed, and saves RGB, depth, and `comparison.png` to `outputs/displacement/`.
See [displacement details](docs/LOCAL_SETUP.md#object-displacement).

## Project notes

- [Local setup details and known limitations](docs/LOCAL_SETUP.md)
- [Work log](docs/WORK_LOG.md) · [Decisions](docs/DECISIONS.md)
- [Team documentation guide](docs/README.md) · [Agent guidance](AGENTS.md)

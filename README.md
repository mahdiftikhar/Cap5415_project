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

## Project notes

- [Local setup details and known limitations](docs/LOCAL_SETUP.md)
- [Work log](docs/WORK_LOG.md) · [Decisions](docs/DECISIONS.md)
- [Team documentation guide](docs/README.md) · [Agent guidance](AGENTS.md)

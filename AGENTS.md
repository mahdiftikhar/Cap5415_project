# Project guidance

## Goal and current scope

CAP5415 group project: work incrementally toward detecting displaced objects
and returning them with a robot arm. The current milestone is reproducible
three-object tabletop episode generation/replay, optional camera observations,
and evaluation on Apple Silicon. Do not start visual displacement detection,
grasping, planning, or restoration unless requested.

## Start here

- Read `README.md` for current setup, commands, and known limitations.
- Read `docs/WORK_LOG.md` for completed work and evidence.
- Read `docs/DECISIONS.md` for choices and their reasoning.
- Inspect Git status and the current branch before changes. Preserve unrelated
  work; do not assume the branch name from conversation.

## Repository and tools

- `toys/`: exploratory demos and installation checks. Reserve `scripts/` for
  project utilities with a defined operational purpose.
- `toys/viewer.py`: launches robosuite's official random-action demo.
- `toys/render_frame.py`: minimal smoke test and PNG generation.
- `outputs/`: generated simulator frames and other reproducible results; ignored
  by Git. Keep required input assets separate from generated output.
- `src/object_restore/`: episode package; see `docs/DATASET.md` for boundaries.
- Finalized datasets are immutable. Generate into new output directories;
  never overwrite episode files or clear an `INCOMPLETE` marker to fake completion.
- `third_party/RoboLab/`: legacy submodule, not an active Python dependency.
  Do not edit or format third-party code as part of routine project work.
- Use the root uv environment; do not create nested Python projects.
- Use `uv add` for dependency changes and commit the resulting `uv.lock`.
- Prefer existing robosuite environments and documented APIs. Keep scripts small.
- Do not add Newton, Slurm, CUDA, or Linux-only rendering settings to the Mac setup.

## Checks

Run from the repository root:

```bash
uv sync --locked
uv run python -m unittest discover -s tests -v
uv run python toys/render_frame.py
uvx ruff check .
uvx ruff format --check .
ty check
git diff --check
```

Ruff and ty exclude `third_party/` from project checks. If ty is not installed,
use `uvx ty check`. If Ruff is already
installed, `ruff` may replace `uvx ruff`. Use checks appropriate to the change;
documentation-only edits do not require launching a simulation.

The render smoke test should complete 20 steps and save
`outputs/panda_pickplace.png`. On macOS, rendering needs window-server access;
the automation sandbox has previously blocked it. Distinguish an environment
restriction from a simulator failure. For viewer changes, run
`uv run python toys/viewer.py`, select PickPlace and Panda, and report exactly
what was observed. A window being created does not prove visual interaction.

## Documentation is part of the change

- Follow `docs/README.md`. Update relevant docs in the same change as the work.
- Keep `README.md` accurate for a teammate cloning the project today.
- Add a dated work-log entry for meaningful implementation, experiments,
  compatibility investigations, and milestone verification. Include the change,
  exact command, observed result, limitations, and evidence links.
- Record consequential choices in `docs/DECISIONS.md`: context, decision,
  alternatives considered, reason, consequences, and status.
- Distinguish proposals, attempted work, and verified outcomes. Do not claim
  planned features, unrun tests, or group agreement as completed facts.
- Include useful failed approaches and why they were stopped. Avoid terminal
  transcripts and a log entry for every minor edit.
- Do not invent contributors, dates, commit hashes, measurements, or approvals.
  Use relative links to files. Let Git retain detailed edit history.
- Preserve historical entries. Correct errors explicitly and supersede old
  decisions with a linked new entry rather than silently rewriting the history.

## Commit messages

When asked to commit, start the subject with a type in parentheses, followed by
a concise description of the change:

- `(docs)` — documentation and repository guidance.
- `(exp-N)` — experiment work, where N is the experiment number documented in
  the work log. Use an existing number for related work; do not invent one.
- `(feat)` — new functionality.
- `(bug-fix)` — correction of broken behavior.
- `(cleanup)` — refactoring, formatting, or removal of unused code without
  changing behavior.
- `(chore)` — dependencies, tooling, and routine repository maintenance.
- `(test)` — test additions or changes.

Examples: `(docs) Add team documentation workflow` and
`(bug-fix) Resolve viewer Python library lookup`.
Choose the type matching the commit's primary purpose. Keep unrelated changes
in separate commits. This convention does not authorize committing without a
user request.

## Completion reports

Lead with what was achieved, then give reproduction commands, verification, and
material limitations. Stay within the requested milestone. Do not commit, push,
or change branches unless requested.

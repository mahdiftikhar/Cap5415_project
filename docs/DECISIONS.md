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

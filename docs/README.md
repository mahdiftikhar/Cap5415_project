# Team documentation

Use these files to make the project's work understandable to teammates and
reusable in the final report. Keep entries concise and grounded in evidence.

| File | What belongs here | When to update |
| --- | --- | --- |
| [Project README](../README.md) | Project purpose, status, and quick-start commands | When current behavior or setup changes |
| [Local setup notes](LOCAL_SETUP.md) | APIs, compatibility details, and known limitations | When setup findings change |
| [Dataset contract](DATASET.md) | Episode/observation formats, reproducibility, and benchmark interface | When dataset behavior changes |
| [Work log](WORK_LOG.md) | What we did, tested, and observed | After meaningful work or an experiment |
| [Decision log](DECISIONS.md) | What we chose and why | When a consequential choice is made or revised |
| `outputs/` (ignored by Git) | Generated frames and reproducible results | Regenerate locally using documented commands |

Update docs in the same commit or pull request as the associated work. Link to
scripts instead of copying their contents. Record commands and observed results
in the work log; generated outputs need not be committed. Keep required input
assets separate. Keep large datasets,
videos, caches, environments, and credentials out of Git.

The README describes the current state; logs retain the history. An unsuccessful
experiment is useful evidence when its conditions and failure are recorded.
Plans should be explicitly labeled as plans, and should not be logged as results.
Use Git authorship for attribution; add contributor names only when known.

## Work-log entry template

```markdown
## YYYY-MM-DD — Short outcome

- Change or question:
- Command / conditions: exact command, relevant versions and platform
- Observed result:
- Evidence: relative links to code, outputs, or a known commit / PR
- Limitations / follow-up: distinguish unverified behavior from failures
```

Append entries in chronological order. Group related work into one useful entry;
routine typo fixes do not need separate entries.

## Decision entry template

```markdown
## D00N — Decision title

- Date: YYYY-MM-DD
- Status: Adopted / Proposed / Superseded by D00N
- Context:
- Decision:
- Alternatives considered:
- Reason and consequences:
- Evidence: links to work-log entries, code, or authoritative references
```

Use increasing IDs. “Adopted” describes the implementation in this repository;
it does not imply a group vote. Keep decisions here initially. Split into
individual decision files only if the log becomes difficult to navigate.

# Brief to layout (experiment)

Does a language model writing a room programme, plus a CP-SAT solver placing the rooms, give checked house layouts more
reliably than a model drawing the rooms directly? This folder holds the code, the frozen brief sets, the reports and the
final result folders. Licence: MIT (see LICENSE).

Not in this public copy: the raw traces of the model calls, the run logs, the contact sheets and the superseded runs
(about 27 MB). The reports name those runs; to replay one you make the traces with a run of your own.

- `b2l/` the pipeline: brief and programme checks, rule packs, the solver, doors and windows, model client, the two routes, drawings.
- `checker/` the independent checker. It takes only the finished plan and the brief, and shares no code with `b2l/`.
- `data/` rule packs (one file per region, each value with its source, all `verified: false`), national minimum sizes, Vastu preferences, working defaults.
- `briefs/` 36 test briefs (frozen) and 6 dev briefs.
- `run_batch.py`, `summarise.py`, `make_pictures.py`, `solve_timing.py`, `bridge_spec.py` and `RUNBOOK.md`.

A new region is a new file in `data/packs/`; no code changes. Values are not verified against the official text.
Output is checked against the rules listed, nothing more. Concept drawings only: not for construction or submission until
reviewed, completed and signed by a registered architect or licensed engineer.

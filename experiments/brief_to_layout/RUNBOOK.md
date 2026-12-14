# Runbook: brief to layout, stage 1 experiment

> This public copy has the code, the frozen brief sets, the reports and the final result folders (`results/A-test-1-r3`, `A2-test2-1`, `B-test-1-r3`). The raw traces, run logs, dev runs and earlier result folders named below are not included; the replay commands need traces from a run of your own.

Everything runs from this folder with Python 3.13 and `ortools` (`pip install --break-system-packages ortools`).
The model key is read at run time from the line `OPENROUTER_API_KEY` of the file named by the environment variable `B2L_KEY_FILE`.
It is never printed or written. Spend is kept in `results/spend_state.json`; one row per batch goes to the CSV named by `B2L_LEDGER`. Both variables must be set for any run that calls the model; replays need neither.

Caps built into `run_batch.py`: `--max-usd` for the batch, `--day-cap` (default USD 0.95, the Rs 90 a day share), `--total-cap` (USD 4.60 for the whole experiment).
A batch stops before a call that could pass any cap, and on HTTP 402 or 429. Briefs that already have a result file are skipped, so the same command picks up where it stopped.

## What has run (13 December 2026)

See `results/*.log` and the ledger. Dev tuning (`dev-*` runs), route A once on all 36 test briefs (`A-test-1`), route B on as many test briefs as the day allowed (`B-test-1`).

## What is left

1. Route B to the end of the test set (same run name, it resumes):

       python3 run_batch.py --route B --set test --run B-test-1 --max-usd 0.60

2. Route A two more times, for a spread:

       python3 run_batch.py --route A --set test --run A-test-2 --max-usd 0.40
       python3 run_batch.py --route A --set test --run A-test-3 --max-usd 0.40

3. Tables, pictures and timing (no model calls):

       python3 summarise.py A-test-1 A-test-2 A-test-3 B-test-1 > results/summary.md
       python3 make_pictures.py A-test-2 A-test-3 B-test-1
       python3 solve_timing.py A-test-2

Replay any run without calling the model (answers come from `traces/<run>/`):

    python3 run_batch.py --route A --set test --run A-test-1 --replay

Tests (no model calls): `python3 -m pytest experiments/brief_to_layout -q` from the repository root.

Do not edit `briefs/briefs_test.json`: it was frozen before tuning (sha256 79940ceeb6db1b49c4453c259c10a385410afffdb7592da6fed40ea05703f6b8).
Tune only on `briefs/briefs_dev.json`.

Note: when B-test-1 stopped at the cap, T12 had already used some calls (USD 0.040, in the ledger) but has no result file; resuming starts T12 again and overwrites its traces.


## Round 2 (13 December, no model calls)

Code changes: walls on centre lines with clear sizes (solver and checker), a feasibility check on the brief before any model call,
an area budget for the programme (prompt version p3), short plain conflicts, a fallback on timeouts, openings that fit and never overlap,
soft scores to rank plans, and the bridge with wall thickness. Test set 2 (`briefs/briefs_test2.json`, 16 briefs,
sha256 08aef63ef15068a21c3640c4959157fb87e4c7a399a31fd10b0aa8c27e50fc79) was frozen before any of this was evaluated. Never tune on it.

Measured today by replay only:

    python3 run_batch.py --route A --set test --run A-test-1 --replay --replay-into A-test-1-walls
    python3 run_batch.py --route B --set test --run B-test-1 --replay --replay-into B-test-1-walls
    python3 replay_squeeze.py A-test-1 A-test-1-squeeze        (an estimate, see the round 2 report)

## Round 3 (13 December, no model calls)

Solver: redundant centre-line area and width bounds (on by default, `OPTS` in `b2l/solver.py`); a timeout retry with soft limits
relaxed that may use what is left of 60 s; the area budget now keeps 10% spare by code and the prompt (p4) asks for 15%
(`area_spare_min`, `area_spare_target` in `data/defaults.json`). Measured with `bench_speed.py` (results in `results/bench/`).

## Day 2, 14 December (only on the coordinator's word). Day cap USD 0.95.

Counting rule (the coordinator's): a pass is a plan with every hard check of the independent checker passing. Two columns:
within 10 s of solver time per floor (the pass mark), and within 60 s of total solver time for the brief. Plans found after
the soft limits were relaxed count by their total solver time and are marked relaxed. `summarise.py` prints both columns.

Expected costs use round 1's measured figures (route A USD 0.0082 per brief, 0.0114 on hard briefs; route B 0.041 per brief).
Briefs the feasibility check refuses cost nothing (set 1: T01, T02, T04, T05, T07, T13, T35; set 2: none).
Route A now runs longer per brief (up to 60 s of solver time on a hard brief): allow about 40 to 60 minutes for each set.

1. Dev tuning of the area budget wording (prompt p4), at most USD 0.10. One run of the 6 dev briefs is about USD 0.03 to 0.04;
   a second only if the wording is changed (look at `rounds[].programme_issues` for "area budget"):

       python3 run_batch.py --route A --set dev --run dev-A-p4 --max-usd 0.05
       python3 run_batch.py --route A --set dev --run dev-A-p4b --max-usd 0.05

2. Route A on test set 2 (the headline, unseen; 16 briefs, none refused): expected USD 0.16 to 0.25.

       python3 run_batch.py --route A --set test2 --run A2-test2-1 --max-usd 0.25

3. Route A on test set 1 with the new code (29 briefs reach the model): expected USD 0.25 to 0.35.

       python3 run_batch.py --route A --set test --run A-test-r3 --max-usd 0.35

4. Route B with what is left, continuing in the fixed order from T12 with the new checker. T13 and T35 now cost nothing.
   About USD 0.25 to 0.40 left, so about 6 to 9 more briefs:

       python3 run_batch.py --route B --set test --run B-test-1 --max-usd 0.40

   Every batch stops by itself before the day cap (`--day-cap 0.95` is the default) and before the experiment cap.

5. No model calls, afterwards:

       python3 summarise.py --set=test2 A2-test2-1 > results/summary_test2.md
       python3 make_pictures.py A2-test2-1 A-test-r3 B-test-1

   (Route A on set 1 again was postponed on day 2, so there is no day 2 summary of set 1.)

Day 2 total: about USD 0.75 to 0.95 (steps 1 to 3 about 0.45 to 0.70, route B takes the rest).

## Day 3 and after

- The rest of route B on set 1 (about 14 to 17 briefs): about USD 0.60 to 0.70.
  `python3 run_batch.py --route B --set test --run B-test-1 --max-usd 0.70`
- Route B on set 2 (16 briefs): about USD 0.65, and a second route A run on set 2 for a spread, about USD 0.20:
  `python3 run_batch.py --route B --set test2 --run B2-test2-1 --max-usd 0.70`
  `python3 run_batch.py --route A --set test2 --run A2-test2-2 --max-usd 0.25`

Whole experiment: about USD 0.90 (day 1) + 0.95 + 0.70 + 0.85 = about USD 3.40, inside the USD 4.60 cap.

# SheetZero AI-first, stage 1 experiment, round 3: solver speed with real walls, spare area, day 2 plan

Date: 13 December 2026 (IST). Branch `ai-first` (local, not pushed). **No model call in round 3.** Spend is unchanged at USD 0.8957. All the numbers come from replay of the round 1 traces with real walls (230/115 mm).

**Counting rule (the coordinator's):** a pass means every hard check of the independent checker passes. Two columns are reported: within 10 s of solver time per floor (the pass mark), and within 60 s of total solver time for the brief. A plan found after soft limits were relaxed counts by its total solver time, both attempts added, and is marked "relaxed".

## 1. Solver speed, before and after

Benchmark: the 13 programmes that passed in the round 2 wall replay (`bench_speed.py`, results in `results/bench/`). Times are to the first plan, per floor, on this 2-core machine.

| Configuration | Pass | Within 10 s/floor | Within 60 s | Relaxed | Median s/floor | Worst s/floor |
|---|---|---|---|---|---|---|
| Round 2 code (exact clear-area product only) | 13 | 8 | 13 | 5 | 6.9 | 14.4 |
| + centre-line area bound | 13 | 11 | 13 | 2 | 1.3 | 19.7 |
| + hint from a quick centre-line solve | 13 | 8 | 13 | 7 | 3.8 | 18.2 |
| + area bound + hint | 12 | 11 | 12 | 3 | 3.9 | 11.3 |
| + area bound + symmetry breaking | 12 | 11 | 12 | 1 | 1.4 | 15.4 |
| + area and width bounds | 12 | 11 | 12 | 1 | 1.2 | 10.3 |
| same, 1 worker instead of 2 | 12 | 11 | 12 | 1 | 1.2 | 10.5 |
| **Kept: area and width bounds, retry with up to 60 s in all** | **13** | **11** | **13** | 2 | **1.3** | 6.1 without relaxing; 33.6 (T26) with |

**What helped:**
- Two redundant bounds that are always true and cheap. A room's centre-line area can never be less than its clear minimum plus inside walls, and the same holds for its width. With them the solver no longer has to discover this through the clear-area product.
- Letting the relaxed retry use what is left of 60 s.

**What did not help:**
- Hints from a centre-line solve.
- Symmetry breaking between identical rooms.
- One worker instead of two.
- Last round's linear clear-area bound.

I did not get to floor-by-floor solving or a coarse-then-fine grid.

**Against the aim:** the median is 1.3 s per floor, under the 3 s aim. The worst case is 6.1 s per floor for plans found without relaxing, but two briefs still need the relaxed retry:
- T26: 34 s, single floor;
- T34: 21 s, two floors.

So the "worst under 10 s per floor" aim is **met for 11 of 13, not for all**.

## 2. Spare area

The same saved programmes: for every brief that passes the feasibility check (29), the first saved programme with no programme issue. Area minimums are lowered by code, in proportion and never below the wall-aware minimums, until each floor leaves the stated spare. Final solver configuration.

| Spare | Drawn | Within 10 s/floor | Within 60 s | Conflicts | Cannot leave that spare | Undecided | Median s/floor |
|---|---|---|---|---|---|---|---|
| 0% (just fits the budget) | 12 | 11 | 12 | 8 | 7 over budget | 2 | 1.3 |
| **10%** | **14** | 13 | 14 | 10 | 3 | 2 | 1.3 |
| 15% | 14 | 12 | 14 | 7 | 6 | 2 | 1.3 |
| 20% | 14 | 12 | 14 | 5 | 8 | 2 | 1.7 |

10, 15 and 20% draw exactly the same 14 briefs. 10% adds T18 and T22 over 0%. More spare does not draw more plans. It turns solver conflicts into early "cannot leave that spare" answers, where the rooms at their minimums already fill too much of the plot.

The remaining conflicts are mostly about doors, not area. Round 2's answers for those briefs were "a plan exists without the doors asked for between rooms".

**Set as data:**
- the prompt (p4) asks for **15% spare** (`area_spare_target`);
- code refuses a programme leaving **less than 10%** (`area_spare_min`) before the solver runs, with a named issue.

Dev tuning tomorrow checks the wording.

## 3. Pass counts, both columns (replay of A-test-1, final code, same model replies)

| Run | Within 10 s/floor (pass mark) | Within 60 s total | Relaxed among them |
|---|---|---|---|
| Route A, set 1 (36 briefs) | **11** | **14** | 3 (T26, T32, T34) |
| Route B, T01 to T11 | 0 | 0 | 0 |

Round 2 had 13 (60 s) and 8 (10 s/floor).
- Gain: T32 now draws (it gave no answer in round 1). In the spare-area study above, T18 and T22 also draw once their minimums leave spare.
- New losses: T08, T12, T18, T19 and T22 now stop at the 10% spare rule, and their next saved reply was not written for it. In a live run they would get a repair message. So this replay undercounts what route A will do tomorrow, and how much is unknown.
- Route B's replies were written without walls and all fail the setbacks or the clear sizes. Neither route's saved replies knew about walls, so the fair comparison is tomorrow's live run.

## 4. Day 2 (in RUNBOOK.md; not run). Day cap USD 0.95.

| Step | Command | Expected USD |
|---|---|---|
| 1. Dev tuning of the budget wording (p4) | `python3 run_batch.py --route A --set dev --run dev-A-p4 --max-usd 0.05` (and `dev-A-p4b` only if reworded) | 0.03 to 0.10 |
| 2. Route A, test set 2 (headline, unseen, 16 briefs) | `python3 run_batch.py --route A --set test2 --run A2-test2-1 --max-usd 0.25` | 0.16 to 0.25 |
| 3. Route A, test set 1 (29 reach the model) | `python3 run_batch.py --route A --set test --run A-test-r3 --max-usd 0.35` | 0.25 to 0.35 |
| 4. Route B from T12, new checker, the rest | `python3 run_batch.py --route B --set test --run B-test-1 --max-usd 0.40` | 0.25 to 0.40 (6 to 9 briefs) |

- Route A now takes up to 60 s of solver time on a hard brief, so allow 40 to 60 minutes per set.
- Day 3 and 4: the rest of route B on set 1 (about USD 0.65), route B on set 2 (about USD 0.65), and a second route A run on set 2 (about USD 0.20).
- Whole experiment: about USD 3.40 of the 4.60 cap.

## Other changes

- 40 tests pass, 3 of them new: the bounds keep the fixture drawable, the spare rule refuses a 95% full floor, and the prompt states the spare.
- The test fixture's minimums were lowered slightly to fit the 10% spare rule.
- Contact sheet and five-plan sheet for the round 3 replay are on the PC.

Region values are not verified against the official text. Plans are checked against the rules listed, nothing more. Concept drawings only: not for construction or submission until reviewed, completed and signed by a registered architect or licensed engineer.

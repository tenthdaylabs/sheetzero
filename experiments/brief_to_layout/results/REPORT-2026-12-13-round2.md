# SheetZero AI-first, stage 1 experiment, round 2: real walls, checks before spending, replay only

Date: 13 December 2026 (IST). Branch `ai-first` (local only, not pushed), folder `experiments/brief_to_layout/`. **No model call was made in round 2.** All the numbers below come from code, tests and replay of the round 1 traces.

## Headline

- **With real walls (230 mm outside, 115 mm inside), 13 of route A's 26 round 1 passes still pass, replaying exactly the same model replies.** Of the other 13:
  - 5 programmes now exceed the new area budget, and round 1 has no saved repair reply to continue with;
  - 8 come back with conflicts the solver proves true for that programme, because the floor is 90 to 99% full at the smallest sizes;
  - one (T28) is undecided after the relaxed retry.
- Of the 13 that pass, 5 were found only after the timeout fallback relaxed the soft limits (Vastu, area upper ends +25%, layout preferences). **Strictly within 10 s per floor, 8 of 36.** The exact clear-size arithmetic makes the solver much slower.
- **Route B replay with walls: 0 of 11.** Its 2 round 1 passes now break the setbacks and the clear minimum sizes.
- Neither route's replies were written with walls in mind: the prompt then said nothing about walls. Day 2's live runs, with prompt p3 and its area budget, are the first fair measure.
- The **brief feasibility check** refuses 7 of the 36 set 1 briefs by plain arithmetic, at no model cost: T01, T02, T04, T05, T07, T35 are too small, and T13 has no rule row. In round 1 these took 28 calls (about USD 0.11).
- **Test set 2**: 16 unseen briefs, frozen before any change was evaluated (commit 6f007df). sha256 `08aef63ef15068a21c3640c4959157fb87e4c7a399a31fd10b0aa8c27e50fc79`. All 16 pass the feasibility check. None has been run.

## What each fix changed

1. **Wall thickness.**
   - **Data:** `walls_mm` in `data/defaults.json` is 230 and 115 mm, from Dream Civil. A brief may give its own `walls`; set 2 has three briefs with 200/100 mm block.
   - **Convention, declared on every plan:** room rectangles are on wall centre lines. Clear size is the rectangle less half a wall each side, half the outside wall where a side lies on the outline. The outer face of the outside walls must stay inside the buildable area.
   - **Solver:** works on a grid anchored at the inner limit, so no grid snapping is lost. It has exact on-outline flags for each side, and minimum widths and areas are applied to clear sizes, using an exact product for clear area. The stair box grows to 2.4 x 3.1 m on centre lines, so that it stays at least 2.0 x 2.75 m clear.
   - **Checker:** the same rules again in its own code. There is a new hard check, `wall_convention`: the plan must declare the brief's walls.
   - **Drawings** show wall thickness and label clear sizes.
   - **Effect:** about 0.23 m of width and depth is lost to the outer faces, plus the clear-size losses. This is the main reason passes fell from 26 to 13.
2. **Feasibility of the brief before any model call** (`b2l/feasibility.py`). It compares the smallest centre-line area the requested rooms can take (clear minimums plus inside walls, a true lower bound) with what the floors hold after setbacks, outside walls and the stair. If it does not fit, the answer is plain words with the numbers, plus the ways out (add a floor, drop a named room, own setbacks, minimums off), each marked "enough" or "not enough". For example, T01: "need at least 55.3 m², one floor holds at most 41.6 m² … add a first floor (enough); switch the minimum sizes off (enough)". Both routes call it first. A test proves no model call is made.
3. **Area budget.** Prompt p3 now tells the model the walls, the centre-line area convention and the most each floor holds. Code refuses a programme whose floor minimums, raised to the wall-aware minimums, exceed the floor capacity, with a named issue, before the solver runs. **Finding:** the budget is necessary but not enough. Programmes that just fit (90 to 99% full) are proved impossible. A rough "lower the minimums to the budget" estimate gave 1 pass out of the 11 programmes it got to the solver (stopped after 18 briefs, files in `results/A-test-1-squeeze-partial/`). Tomorrow's dev tuning should ask for about 15% spare. That number is not tested yet.
4. **Shorter, plainer conflicts, never more than four items.**
   - Requirements are dropped one at a time within a time budget, and a small conflict is then grown from empty (sizes before doors).
   - When neither gets below four, the answer is given per kind of requirement: "a plan exists without the doors asked for between rooms". Each such line is backed by a plan the solver found.
   - Otherwise the answer says what was proved ("the solver proved there is no plan, but could not single out one kind…"), plus how full each floor is and the room with the most doors.
   - Example, T17: "a plan exists without the doors asked for between rooms". Example, T08: "no single kind of requirement is to blame; floor 0 is 95% full at the smallest room sizes; the First Floor Passage needs 5 doors".
   - All 15 conflicts in the replay are proved.
5. **Never nothing.** On a timeout the answer says "not decided in N s" and names the tightest requirements. It then tries once more with the soft limits relaxed, and returns that plan labelled with what was relaxed, or a proved conflict. T32, which returned nothing in round 1, now says: "not decided in 20 s, nor in 20 s more with the soft limits relaxed; floor 0 is 44% full …; the Dining Room needs 5 doors". So the cause on large G+1 plots is search time, not crowding.
6. **Openings.** Doors and windows are placed inside the clear part of each wall and never overlap. A new hard check, `openings_fit`, re-measures this in the checker's own code. Door widths are now data: 1000 main, 800 room and stair, 750 toilet (the app's guideline). Entrance walls need 1.4 m of front.
7. **Soft scores**, used to rank up to four candidate plans and return the best three. They are reported for every plan:
   - passage share of the floor;
   - worst toilet proportion;
   - bedrooms reached only through another bedroom or the kitchen;
   - living room at the entrance.

   For the 13 chosen plans: passage share median 9.8% (worst 17.8%, T26); toilets up to 2.5:1; one bedroom reached through another bedroom (T21); living room at the entrance in all 13.
8. **Bridge into the app.** Walls now carry their thickness. On three wall-aware plans (T20, T27, T33) the app's own rules report **no errors**. Round 1 had 3 to 5 errors each. Warnings that remain:
   - window area under 10% of floor area in two rooms, because the windows are limited by wall length;
   - two habitable rooms of 8.2 and 9.3 m² clear, under the app's 9.5 m² guideline. Our national data allows 7.5 m² for every habitable room after the first, so the sources differ.

   After the toilet door width change, the openings of these three replayed plans were placed again and re-checked: they still have zero hard failures.

Tests: 37 pass (12 new, one or more per fix), with no model calls. No region name appears in any code file.

## Replay with real walls, per brief (set 1, same model replies as round 1)

| Outcome | Briefs |
|---|---|
| Pass (13) | T09, T20, T21, T23, T25, T29, T30, T31 within the limit; T26, T27, T33, T34, T36 only after the relaxed retry |
| Refused by the brief check, no model call (7) | T01, T02, T04, T05, T07, T35 (too small with walls); T13 (no rule row) |
| Over the area budget, no saved repair reply (4) | T03, T11, T15, T16 |
| Over the area budget in every saved round (2) | T06, T10 |
| Proved conflict for that programme (8) | T08, T12, T18, T22 (floor 90 to 99% full); T14, T17, T19, T24 ("a plan exists without the doors asked for") |
| Undecided after relaxing (2) | T28, T32 (large G+1 plots, floors 25 to 44% full) |

Time to the first plan with walls: median 6.7 s, worst 27 s on a G+1, against 1.2 s and 16 s in round 1. One trial of a linear lower bound in place of the exact clear-area product was faster on 4 of 6 slow briefs but made T20 time out, so the exact product is kept. **Solver speed with walls is now the main technical risk.** Ideas for stage 1: solve floor by floor with the core fixed, give hints from the centre-line solution, or check clear sizes after the search with a repair step.

## Route B replay with walls (T01 to T11)

| | Result |
|---|---|
| Refused by the brief check | T01, T02, T04, T05, T07 |
| T03, T09 (passed in round 1) | now 2 hard failures each: outer faces in the setback, a clear size under the minimum |
| T06, T08, T10, T11 | 3 to 9 hard failures each |

## Day 2 plan (in RUNBOOK.md; not run)

Day cap USD 0.95. Costs are from round 1 per-brief figures.

| Step | Command | Expected USD |
|---|---|---|
| 1. Dev tuning of the area budget wording | `run_batch.py --route A --set dev --run dev-A-p3 --max-usd 0.05` (and `dev-A-p3b` if reworded) | 0.03 to 0.10 |
| 2. Route A, set 2 (headline, unseen) | `run_batch.py --route A --set test2 --run A2-test2-1 --max-usd 0.25` | 0.15 to 0.20 |
| 3. Route A, set 1 again (29 briefs reach the model) | `run_batch.py --route A --set test --run A-test-r2 --max-usd 0.35` | 0.25 to 0.33 |
| 4. Route B from T12, new checker | `run_batch.py --route B --set test --run B-test-1 --max-usd 0.40` | what is left, about 0.30 to 0.40 (7 to 9 briefs) |

- **Day 3:** the rest of route B on set 1 (about USD 0.60 to 0.65).
- **Day 4:** route B on set 2 (about USD 0.65) and a second route A run on set 2 (about USD 0.18).
- **Whole experiment:** about USD 3.65, inside the USD 4.60 cap.

## Spend

Round 2 made no calls. Today's total is unchanged at USD 0.8957 (Rs 85.09). The USD figures in the replay summaries are what those saved replies cost in round 1, not new spend.

## What surprised me

- Walls cut the passes in half, even though the change is only 115 mm per side. The model's programmes on narrow plots were already almost exactly full.
- A programme that fits the area budget by a hair is still impossible to draw. The budget needs a margin.
- The exact clear-size constraint makes CP-SAT several times slower. Speed, not correctness, is now what limits route A.
- With walls counted, three set 1 briefs (T02, T04, T35) turned out impossible by arithmetic alone. In round 1 those conflicts were blamed on the model's programme.

## Needs the coordinator's or Pradeep's decision

- Day 2 runs (USD 0.85 to 0.95), on the coordinator's word.
- Whether the timeout fallback may return a plan with relaxed soft limits as a "pass". It is labelled on the plan. Strictly, only 8 of 36 pass within 10 s per floor.

Region values are not verified against the official text. Plans are checked against the rules listed, nothing more. Concept drawings only: not for construction or submission until reviewed, completed and signed by a registered architect or licensed engineer.

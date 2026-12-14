# Design by brief

Describe a house in one sentence (this needs an access key), or fill in a short form (no key needed), and SheetZero
lays out up to three plans that are checked against the rules listed below. Pick one and it becomes a normal SheetZero
project: live 3D model, plans, elevations, quantities, colours and the Blender build.

A sentence or brief that names no region gets no setbacks, so the house may fill the plot: pick a region or type your
own setbacks before you press Design.

Designing from the form with the standard room list needs no key and no internet. Three things use the model service,
all off until an access key is saved: reading the sentence, the AI room list, and AI options on a project.

> Concept drawings only. Not for construction or submission until reviewed, completed and signed by a registered
> architect or licensed engineer. Region values are not verified against the official text.

## What happens when you press Design

1. **Reading your brief.** With an access key, a sentence becomes a brief by one small model call with a fixed answer
   format. You get the fields back to correct, and every value the sentence did not give is named as an assumption.
   Without a key you fill the fields yourself.
2. **Checking it can fit.** Plain arithmetic. It compares the smallest room sizes the rules allow, measured clear of the
   walls, with what the plot holds after the setbacks and the outside walls. If the rooms cannot fit, you get the
   numbers and one-click ways out: add a floor, drop a named room, use your own setbacks, or switch the minimum sizes
   off. No model is called for a brief that cannot fit.
3. **Writing the room list.** By default the **standard room list**, written by code from the fields with no model,
   with or without a key (a key is still used to read the sentence). The **AI room list** is a choice marked
   experimental, written by a model (needs the key): on small plots it often does not fit yet, and SheetZero then falls
   back to the standard list and says so. Either way it is only a list: rooms, their floor, area ranges and which rooms
   share a door. The model never writes coordinates.
4. **Placing the rooms.** A constraint solver (OR-Tools CP-SAT, an optional library) places the rooms as rectangles on
   a 100 mm grid that fill one footprint per floor. Every requirement has a name, so when a list cannot be laid out the
   answer names what conflicts, in at most four plain lines. With the AI room list, a conflict goes back to the model
   for up to three repairs.
5. **Checking every plan.** An independent checker (`shared/layout_check/`) measures each plan again in its own code
   and passes it only if every hard check passes. The plan is then turned into a SheetZero spec and the app's own rules
   run on it: a plan with any error there is not offered.
6. **Drawing.** One drawing per floor with wall thickness and clear room sizes.

## Rule sets

One data file per rule set in `shared/layout/data/packs/`. Each row carries its source and `verified: false`. A new
region is a new file; no code changes.

| Rule set | Source | Status |
|---|---|---|
| Telangana (Rule 5 Table III) | Studio Matrx summary, secondary | not verified against the official text |
| Bengaluru (RMP 2015 Table 8, 2026 substitution) | Studio Matrx summary, secondary | not verified against the official text |
| Tamil Nadu (TNCDBR 2019 rule 35) | Studio Matrx summary, secondary | not verified against the official text |
| Maharashtra UDCPR 2020 Table 6-D (not Mumbai) | UDCPR copy hosted by GRIHA | not verified against the official text |
| My own setbacks | the brief | values you type |
| None | | the whole plot may be built on |

National minimum room sizes (`min_sizes_national.json`) come from a summary of NBC 2016 Part 3 and are also marked not
verified. A brief may switch them off. Vastu is optional (none, prefer, strict) and soft except for the few "never"
rules at the strict level.

## Walls and clear sizes

Rooms are drawn on wall centre lines. Walls default to 230 mm outside and 115 mm inside, and a brief may give its own
(for example 200 and 100 mm block). Every minimum size and width is checked **clear of the walls**, and the outer face of
the outside walls must stay inside the setbacks.

## The checks

Hard checks. A plan is offered only when all of them pass:
- every requested room is there;
- no rooms overlap, and they fill the footprint;
- the outer wall faces are inside the setbacks;
- every room is reached from the main door;
- doors sit on shared walls;
- no toilet opens into the kitchen or dining room;
- habitable rooms, the kitchen and toilets have an outside wall;
- minimum sizes, clear of the walls;
- the stair fits its box for the floor height and is the same on both floors;
- toilets sit above toilets and none sits over the pooja room;
- parking is on the road side;
- no long narrow rooms;
- doors and windows fit their walls and do not overlap;
- the plan uses the wall thickness the brief asks for.

Soft scores rank the valid plans: passage share of the floor, toilet proportions, bedrooms reached through another
bedroom or the kitchen, and the living room at the entrance.

## Measured, with dates

All on a 2-core computer. The test sets are frozen in `experiments/brief_to_layout/briefs/`.

| Date | What | Result |
|---|---|---|
| 13 Dec 2026 | Route A (model room list + solver), 36 test briefs, rooms on centre lines without walls | 26 of 36 drawn with zero hard failures, USD 0.0082 per brief |
| 13 Dec 2026 | Route B (a model drawing rectangles directly), 11 of the same briefs | 2 of 11; it dropped requested rooms in 3 |
| 13 Dec 2026 | Route A replayed with real walls (230/115 mm) and the final solver | 11 within 10 s of solver time per floor, 14 within 60 s |
| 13 Dec 2026 | Solver speed with walls, 13 programmes | first plan in a median 1.3 s per floor (6.9 s before the speed work) |
| 14 Dec 2026 | Route A on test set 2 (16 unseen briefs) | see `experiments/brief_to_layout/results/` and the set 2 report |
| 14 Dec 2026 | The standard room list (no model) on both test sets | see the set 2 report |
| 14 Dec 2026 | Twelve briefs of my own through the endpoints, standard room list, no key | 9 gave plans (11 to 57 s), 1 refused correctly in 1 s, 1 named conflict, 1 undecided; the 29 projects made from them had no rule error |

The full reports are in `experiments/brief_to_layout/results/REPORT-*.md`.

## What it cannot do

- Only ground, or ground plus one. Only rectangular plots and rectangular rooms (no L-shaped rooms).
- No corner plots and no stilt parking.
- Region rules are a few setback tables from secondary sources. Coverage, FAR and height limits are mostly not encoded.
- The checks are geometric. Light, privacy and how the house feels to live in stay a human judgement.
- On large two-floor plots the solver can take up to a minute; it may then relax soft preferences (Vastu, the upper end
  of area ranges, layout preferences) and says so on the plan.
- A brief that only just fits is often impossible to lay out. The room lists keep about 15% spare area, and code refuses
  a list that leaves less than 10%.
- Some briefs give one or two plans instead of three: on a narrow plot only one or two arrangements may fit.
- The AI room list is experimental and often does not fit on small plots yet. SheetZero then uses the standard room
  list and says so.
- A balcony is drawn covered, with open sides. Terraces open to the sky are not drawn, and a sit-out is drawn as a
  closed room. One stair type, a dog-leg.
- Plans are simple: rectangular rooms, and the second and third plan can have a narrow living room.
- An upstairs toilet may not sit over a toilet below. The plan card says so when it happens.
- A big house is slow. A four-bedroom house with a study, a store, a pooja room and parking on a 50 x 80 ft plot was not decided within the minute in three runs out of three on a two-core computer; the same with fewer extra rooms on 40 x 60 ft gave two plans in 57 seconds.
- The same brief can give different plans on different runs or computers, because the search stops on a clock.
- The three plans can be close variants of one arrangement, for example all three with the living room on the left and the parking on the right.
- The first-floor plan shows the stair well without a stair symbol.

## Installing the solver

    python -m pip install -r requirements-design.txt

Without it, everything else in SheetZero works as in 0.5.0, and the design page says how to install it.

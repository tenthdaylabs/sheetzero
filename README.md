<p align="center"><img src="web/brand/logo-mark.svg" alt="Tenth Day Labs" height="56"></p>

# SheetZero

**New in 0.7.0: [see the house inside and out in 360](#see-the-house-inside-and-outside), clearer Blender renders, and [an object catalogue you drag into the rooms](#objects-you-drag-in).**
Write one sentence (this needs an access key) or fill in a few fields (no key needed). Pick a plan and you are standing in its 3D model, with drawings, quantities and colours, and you can step inside every room, drop furniture into it, and build a render that looks like a real house.

> **Draftworks is now SheetZero.** Same project, same code, a new name since 10 December 2026. The old address, github.com/tenthdaylabs/draftworks, forwards here. If you used it under the old name: the command is now `sheetzero.py`, and the settings are `SHEETZERO_BLENDER`, `SHEETZERO_PROJECTS` and `SHEETZERO_PORT` (the old `DRAFTWORKS_` names still work). To point an old clone at the new address: `git remote set-url origin https://github.com/tenthdaylabs/sheetzero.git`

**Concept 3D design of buildings and bridges, from a checked spec.** Type a few sizes in the browser. SheetZero checks them against building and road rules, draws dimensioned plans and elevations, works out rough quantities, then has Blender build the 3D model and renders. It measures the built model against what you asked for.

By [Tenth Day Labs](https://tenthdaylabs.com). MIT licence (the `engine/` folder is GPL v3 or later, see Licence). Runs on your own computer, with no account and no internet. Designing a house from the fields with the standard room list needs no key and no internet. Three things use a model service, and all three are off until you save an access key: reading your sentence, the AI room list, and AI options. Then the app calls the model service for those, and only for those.

> These are **concept models**, for explaining an idea and comparing options. They are not construction drawings, not a structural design and not a sanctioned plan. A real building or bridge needs an architect and a structural engineer, and your city's rules decide what you may build.

<table>
<tr>
<td><img src="docs/img/house_30x40-hero.jpg" alt="House on a 30 by 40 ft plot, rendered by Blender"></td>
<td><img src="docs/img/cable_stayed-hero.jpg" alt="Cable-stayed bridge, rendered by Blender"></td>
</tr>
<tr>
<td><img src="docs/img/screen-design.png" alt="Design tab with size fields and a live floor plan"></td>
<td><img src="docs/img/screen-quantities.png" alt="Quantities tab with areas, brickwork and concrete"></td>
</tr>
</table>

## Demo

[![The full walkthrough on YouTube, recorded under the old name Draftworks](docs/img/demo-cover.jpg)](https://youtu.be/7Txg27BzSYo)

The full walkthrough is on YouTube (4 min 51 s): https://youtu.be/7Txg27BzSYo . There is also a [one minute version](https://youtube.com/shorts/x88Lej3lpbY).

Both videos were recorded under the old name, Draftworks. The app in them is this one.

## Who it is for

- **Small builders, contractors and site engineers** who want a quick concept model, a dimensioned plan, a rule check and rough quantities to show a client before paying for full drawings. Plot size, setbacks, coverage and FSI are on the Design tab, and the units can be feet and inches.
- **Civil engineering and architecture students and teachers.** Change a room size, a stair bay or a span and see how the rules respond: clear room sizes, stair risers and treads, parapets, carriageway widths, girder and truss depth for a span.
- **Developers who want to drive Blender from a checked spec** instead of loose scripts. Spec in, rules, build, then the built model is measured against the spec. Everything except the engine is plain Python with no dependencies.
- **People planning a house** who want to see roughly what a plot can hold before they talk to an architect.

## Quick start

You need **Python 3.10 or newer** and **Blender 5.2 LTS** ([blender.org](https://www.blender.org/download/)). Nothing else. The app finds Blender in its usual install folder; if it does not, put the full path in `config.json` under `"blender"`.

Get the files: press **Code, Download ZIP** on [github.com/tenthdaylabs/sheetzero](https://github.com/tenthdaylabs/sheetzero) and unzip it, or

```
git clone https://github.com/tenthdaylabs/sheetzero.git
```

**Windows.** Open the folder and double-click `start_app.bat`. Your browser opens at http://127.0.0.1:8777. Keep the black window open while you work.

**macOS and Linux.** In a terminal in the folder:

```
./start_app.sh
```

(or `sh start_app.sh`). Your browser opens at http://127.0.0.1:8777. Keep the terminal open while you work.

Then press **New design** and pick a starting point. Without Blender you can still design, edit a building in the live 3D model, check, draw, export DXF and see quantities; only the renders and the built model need it.

Starting points: house (ground plus one), single-storey gable house, house on a 30 by 40 ft plot, walk-up block (ground plus three), two-lane girder flyover, steel truss river bridge, cable-stayed bridge.

<table>
<tr>
<td><img src="docs/img/screen-site-plan.png" alt="Site plan in feet and inches with setback lines"></td>
<td><img src="docs/img/screen-paste-spec.png" alt="Paste a spec, with two rule errors shown beside it"></td>
</tr>
<tr>
<td><img src="docs/img/screen-checks.png" alt="Checks tab: the built L-shaped house measured against its spec"></td>
<td><img src="docs/img/screen-3d-model.png" alt="3D model tab showing a steel truss river bridge"></td>
</tr>
</table>

More renders: [house](docs/img/house_g1-hero.jpg), [its front view](docs/img/house_g1-front.jpg), [gable house](docs/img/house_gable-hero.jpg), [walk-up block](docs/img/apartment_g3-hero.jpg), [girder flyover](docs/img/flyover-hero.jpg), [truss bridge](docs/img/truss_river-hero.jpg), [cable-stayed bridge from above](docs/img/cable_stayed-top.jpg). All rendered on 11 December 2026 at draft quality, with the render colours described below.

## What each tab does

| Tab | What you get |
|---|---|
| Design | Size fields and a live drawing. Metres or feet and inches. For buildings, an optional plot with setbacks, road side and your own coverage and FSI limits. Changes save as you make them. |
| 3D model | Buildings: a live model you can edit, with no build. Spin round it, step inside any room and look round, or see a cutaway of each storey. Built model: orbit view of the Blender build, GLB download. |
| Renders | Hero, rear or deck, front or side, and top views. Optional turntable video, 360 pictures of the rooms with a viewer, a cutaway of each storey, a dusk picture and a walkthrough video. Blender file download. |
| Drawings | Floor plan per storey with clear room sizes, the four elevations of a building (in a line style and a colour style), site plan, or bridge side elevation. Every sheet has a title block. Download as SVG, or as DXF for CAD programs. |
| Quantities | Built-up and carpet areas, wall lengths, brickwork, plaster, slab concrete, flooring, parapet, a door and window schedule; for bridges deck, girders, piers, pylons, cables and truss members. CSV download. Type your own unit rates for a rough cost; none are built in. |
| Checks | Rule errors and guidelines before a build, and the built model measured against the spec after it. |
| Spec | The whole design as JSON. Edit it, or paste a spec written by hand or by any assistant: the rule check runs beside it and decides whether it is used. |
| Activity | Build progress and logs, including a note when rendering fell back from the GPU to the CPU. |

## Editing in the 3D view

For buildings, the 3D model tab shows a live model as soon as you open a design. It is worked out in Python from the spec and drawn in the browser, so it needs no Blender build. "Built model" switches to the Blender build.

<img src="docs/img/screen-live-edit.png" alt="Live 3D model: an interior wall picked and moved, with the edit's description and a new guideline finding beside the model">

- Click or tap a wall, door, window or floor slab. The panel gives its numbers in metres, or in feet and inches with the exact metres beside them.
- Drag a picked wall square to itself, or a picked door or window along its wall. The distance shows as you drag. It snaps to 50 mm, or 1 inch in feet; hold Shift, or untick the snap box on a touch screen, for 1 mm steps.
- Or type it: move a wall by a distance, set an interior wall's thickness or a storey's height, add a door or window, resize or remove one.
- Every change is one of the edit operations in [docs/EDITS.md](docs/EDITS.md). The server either refuses it with a plain reason, and nothing changes, or applies it and says what else changed and which rule findings are new.
- The line that describes a change is in the units on the screen ("Moved wall GF_E 1' 0\" outward."), and an interior wall moves to the left or right, or towards the front or back, as seen from the front of the building.
- The edit log lists every change with undo and redo (also Ctrl+Z, Ctrl+Y and Ctrl+Shift+Z). "Cutaway" hides the storeys above one, with the roof, so you can reach the inside walls.
- After an edit the drawings, quantities, checks and spec are the new design. Bridges are not edited this way yet.

## See the house, inside and outside

The live 3D model has a bar of its own for seeing the house. None of it needs a Blender build.

<table>
<tr>
<td><img src="docs/img/screen-spin.png" alt="The live model turning round the house in its setting, part way through the turn"></td>
<td><img src="docs/img/screen-inside.png" alt="Standing in the living room of the live model: sofa, low table, TV unit and dining table, a tiled floor, a white ceiling, and marks on the doors to the pooja room, outside and up the stair"></td>
</tr>
<tr>
<td><img src="docs/img/screen-cutaway.png" alt="Cutaway of the ground floor seen from above: the storey above and the roof hidden, every room furnished"></td>
<td><img src="docs/img/screen-360.png" alt="Renders tab: a 360 picture of a room rendered by Blender, with marks on its doors and a list of rooms"></td>
</tr>
</table>

- **Spin round** first moves the camera to a view of the whole house from a little above eye level, on the side it was looking from, then turns it once round the house in its setting and stops at that whole-house view (not at the view you had before). Press it again, Escape or drag the model to stop.
- **Step inside a room** lists the rooms by storey. Pick one and the camera comes down into it and stands at eye height, looking straight ahead (5 degrees below level) along the longest clear line of the room, with as much of the room in view as it can; a parking room open to the road is seen from its open side. The view is 75 degrees across on a wide screen (at most 90 degrees up and down on a tall phone screen). Drag (mouse or one finger) to look all the way round; the wheel or two fingers zoom. The room's name and clear size are shown. Marks on the doors step to the next room, up or down the stair, or outside; you arrive just inside that door, looking into the room. "Back outside" or Escape returns to the view you had.
- **Cutaway** shows one storey from above with everything over it hidden, the whole floor in view. "Off" shows every storey again and goes back to the view you had before the cutaway.
- **Furniture, for the picture only** shows simple furniture and floor tiles by room use (`shared/furnish.py`, the same pieces the Blender build draws). They are not part of the design: never picked, counted, checked, drawn in the plans or exported. Picking, dragging and Undo work as before.
- A short clip of the three: [docs/img/inside-flow.mp4](docs/img/inside-flow.mp4) (52 s, silent, recorded with `tools/record_inside.py` on a computer with no graphics card, so the motion is not smooth).

In the Renders tab, the build options "360 rooms and cutaways", "Dusk picture" and "Walkthrough video (slow)" sit beside "Turntable video". With them, the Renders tab has a 360 viewer for the room pictures (drag to look round, pick a room, marks on the doors step to the next room's picture), a cutaway of each storey, the dusk picture and the walkthrough. Furniture and finishes in them are for the picture only, not part of the design.

## Objects you drag in

An "Add objects" panel in the 3D-model tab holds a catalogue of furniture and fittings (`shared/catalogue.py`): seating, tables, beds, storage, kitchen, bath, lighting, appliances, decor and plants, including a ceiling fan, a wall split-AC, a shoe rack and a water dispenser. All are simple procedural 3D shapes, so there is nothing to download and they draw the same in the live view and in the Blender render.

- Search by name, or pick a category, then drag an object into a room. It drops on the floor under the cursor.
- Click a placed object to move it (drag on the floor), turn it (a floor ring, snapping to 15 degrees, or hold Shift to turn freely) or delete it. Every change is an edit, so Undo and Redo cover it. The panel and the placing work on a phone too.
- Placed objects are **for the picture only, not part of the design**: they are never counted in quantities, checked, drawn in the plans, or written to the 3D model file or the DXF. A build with objects and the same build without them give the same model file to the byte and the same quantities.

## Colours and the elevation kit

The live model is drawn in the building's own colours, the same ones the Blender build uses. With nothing picked, the side panel has a "Look" section:

<img src="docs/img/screen-look.png" alt="Live 3D model in the Deep green and stone palette, with a blue feature wall on the front face, floor bands and a deeper door canopy, and the list of ready palettes beside it">

- Eight ready palettes, each one click and one undo step. The first is the colours every new design starts with.
- A colour for each part: walls, trim, plinth, slab edges, floor bands, parapet, coping, sills, sunshades, window frames, doors, door frames, the door canopy, entrance steps, and the roof of a gable house. Use the colour picker or type `#RRGGBB`. Most parts follow the wall or trim colour until you give them their own.
- A feature wall: pick an outside wall and give it a colour, for that wall or for the same face on every storey. "Clear" takes it back.
- The elevation kit, in metres or feet and inches: sunshades on or off and how far they project, the parapet height, projecting floor bands at each upper floor, the main door canopy's size and the entrance steps.

Each change is one edit operation, listed in the edit log and undone like any other (see [docs/EDITS.md](docs/EDITS.md#the-look)). Colours and the kit leave the walls, slabs and quantities as they were; floor bands get a quantity line of their own. The Design tab's two colour fields are the same wall and trim colours, and a rebuild from the Design tab keeps the rest of the look.

The Blender renders keep the picked colours: a wall in sunlight renders close to the colour you picked, and walls turned away from the sun read as shaded. Measured on six wall colours on 11 December 2026, the sunlit front wall came out within 10 degrees of hue and 0.04 of lightness of the picked colour (before: up to 155 degrees and 0.11).

## Elevations

The Drawings tab has the front, rear, left and right elevations of a building next to its plans. They are drawn from the same solids as the live model, so they always agree with it, and parts hidden behind others are left out exactly, not by guesswork.

<img src="docs/img/screen-elevation.png" alt="Drawings tab: the front elevation of a house in the colour style, with level marks on the right, the overall height and width, and the title block">

- Each sheet has the ground line, level marks (ground, plinth top, each floor, roof level, and the parapet or ridge top), the overall width and height, and the title block, in metres or feet and inches.
- Line style (paper and ink, like a CAD sheet) or colour style (each part in its colour from the look).
- The DXF has the elevation lines on layers of their own (walls, roof, trim, steps, openings, ground, levels), in metres, with closed outlines as closed polylines.
- Buildings only: a bridge keeps its side elevation. How the hidden parts are worked out is in [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md#elevations).

## Describe your house

<p align="center"><img src="docs/img/describe-flow.gif" alt="Typing a sentence about a house, the stages running with their times, three plans, and the chosen plan opening in the live 3D model with its starting look" width="720"></p>

New in 0.6.0. Type a sentence such as "30 by 40 feet plot facing east, ground plus one, 3 bedrooms, parking for one car, a pooja room" and press Design. SheetZero shows the brief back as fields you can correct, checks that the rooms can fit on the plot, writes a room list, places the rooms with a constraint solver and checks every plan against the rules listed. You get up to three plans. "Use this plan" opens one as a normal project with the live 3D model, plans, elevations, quantities and colours.

- Rooms come from the **standard room list**, written by code from the fields, with or without a key. The sentence needs an access key (test credits: write to hello@tenthdaylabs.com); without one you fill in the fields.
- An **AI room list** can be chosen instead. It is experimental: on small plots it often does not fit yet, and SheetZero then falls back to the standard list and says so. It needs the key.
- Each plan card shows every floor and a Plot tab with the setbacks and the road, drawn with the app's own plan drawing.
- Rule sets: Telangana, Bengaluru, Tamil Nadu and Maharashtra (UDCPR) setbacks, your own setbacks, or none. A sentence or brief that names no region gets no setbacks, so the house may fill the plot: pick a region or type your own setbacks before you press Design. Region values are not verified against the official text. A new region is one data file.
- Walls count: every minimum size is checked clear of the walls, and the outside wall faces stay inside the setbacks.
- If the rooms cannot fit, it says why with the numbers and offers ways out: add a floor, drop a room, use your own setbacks, or switch minimum sizes off.
- It needs the layout solver: `python -m pip install -r requirements-design.txt`. Everything else works without it.
- "Use this plan" gives the house a starting look you can change or undo step by step: a ready palette, the ground floor of the road side a shade deeper, floor bands, sunshades and a door canopy. The parking is an open car porch and an upstairs balcony is drawn with open sides.

<table>
<tr>
<td><img src="docs/img/describe-plans-desktop.png" alt="Plans to pick from, each with a floor plan, clear room sizes, plain facts and the checks"></td>
<td><img src="docs/img/describe-model-desktop.png" alt="The chosen plan in the live 3D model, seen from the road side, with its starting look and the palette quick picks"></td>
</tr>
<tr><td colspan="2">Below: plan 1 of the example sentence, made with "Use this plan" and rendered by Blender (14 Dec 2026): the view from the road at standard quality, the front view at draft quality.</td></tr>
<tr>
<td><img src="docs/img/describe-blender-hero.jpg" alt="The designed house rendered by Blender, with its starting look, the open car porch, the road and a tree"></td>
<td><img src="docs/img/describe-blender-front.jpg" alt="Front view of the Blender render: road-side windows on both floors, the ground floor a shade deeper, the door canopy and the open car porch"></td>
</tr>
</table>

### What it cannot do yet

- Rooms are rectangles on a rectangular plot. No L-shaped rooms, no corner plots.
- At most ground plus one.
- One stair type: a dog-leg stair.
- A balcony is drawn covered, with open sides. Terraces open to the sky are not drawn, and a sit-out is drawn as a closed room.
- The region setback values are not verified against the official text.
- Some briefs give one or two plans instead of three: on a narrow plot only one or two arrangements may fit.
- The AI room list is experimental and often does not fit on small plots yet. SheetZero then uses the standard room list and says so.
- Plans are simple: rectangular rooms, and the second and third plan can have a narrow living room.
- An upstairs toilet may not sit over a toilet below. The plan card says so when it happens.
- A big house is slow. A four-bedroom house with a study, a store, a pooja room and parking on a 50 x 80 ft plot was not decided within the minute in three runs out of three on a two-core computer; the same with fewer extra rooms on 40 x 60 ft gave two plans in 57 seconds.
- The same brief can give different plans on different runs or computers, because the search stops on a clock.
- The three plans can be close variants of one arrangement, for example all three with the living room on the left and the parking on the right.
- The first-floor plan shows the stair well without a stair symbol.
- Concept only, not for construction.

How it works, the checks, the measured numbers and the limits: [docs/DESIGN-BY-BRIEF.md](docs/DESIGN-BY-BRIEF.md).

## AI options

Type the look you want, for example "warm stone walls with a deep green band and a bigger canopy". An AI model (google/gemini-3.5-flash-lite by default) proposes up to three options, and SheetZero checks every change in them with its own rules before you see it.

<img src="docs/img/screen-ai-options.png" alt="Three AI options for a house, side by side over the live model, each with a small 3D picture, the list of changes in SheetZero's words and a Use this option button">

- The model may answer only with SheetZero's own edit operations. It never writes geometry or code. Every operation goes through the same checks as a mouse edit; refused ones are sent back once for a repair, and what is still refused is listed under "Left out" with the reason. A card with anything left out says so under the reason: the list of changes is what happens.
- A request that is only partly possible (a balcony, say, with new colours) gets options for the possible part, and each card says what was not done and why.
- Each option shows in 3D, with its changes and any new rule finding. "Use this option" makes it one entry in the edit log; one Undo takes it back.
- Look only by default. Changes to walls, openings and storey heights need a tick that is off by default.
- What is sent: the building's sizes and look, and the text you type. Not the design's name, and not your files.
- AI options need test credits from Tenth Day Labs: write to hello@tenthdaylabs.com.

Measured on 47 test cases on 11 December 2026 (run 3, after the changes for partly possible requests): 37 of 40 scored cases passed their checks, 6 of 7 impossible or hostile asks gave no change, and no option changed the geometry; about Rs 0.26 and 2.7 seconds a request. One sentence was added to the instruction after that run for the impossible ask that went wrong, and checked on 12 cases. Details and limits in [docs/AI-OPTIONS.md](docs/AI-OPTIONS.md).

## Command line

For people who do not want the browser. It finds Blender the same way the app does.

```
python sheetzero.py templates                      # list the starting points
python sheetzero.py new house_30x40 house.json     # write one as a spec file
python sheetzero.py validate house.json            # rule check; exit code 1 on errors
python sheetzero.py quantities house.json --csv    # concept quantities
python sheetzero.py draw house.json out/ --units ft    # SVG and DXF drawings, quantities.csv
python sheetzero.py build house.json out/ --outputs stills,glb   # build in Blender
python sheetzero.py blender                        # which Blender will be used
```

## What has been tested, with numbers

All on one Linux machine (2 CPUs, no GPU) with the Blender 5.2.5 Python module (`bpy`), on 8 December 2026. The full report is [reports/2026-12-08-evaluation.md](reports/2026-12-08-evaluation.md); run `python scripts/evaluate.py --renders` to make your own.

- **Starting points:** all 7 build through the engine and pass every acceptance check, about 1 second each without renders, with no rule warnings.
- **Random variants:** 48 random designs built and checked: 24 buildings (1 to 5 floors, 6 to 16 m wide, flat or gable roof, some on plots) and 8 each of girder, truss and cable-stayed bridges. All 48 passed every check. Of 31 random building draws, the rules stopped 7 before building, all for crossing a setback line.
- **Bad inputs:** 36 deliberately broken specs (missing fields, text where numbers belong, crossing footprints, overlapping openings, walls out of order, a building bigger than its plot, negative spans and more). The rules stopped all 36, and the engine refused all 36 when run directly.
- **Quantities against the model:** every build compares the mesh volume of walls and slabs (or the deck) with the quantities worked out in Python. They have to agree within 1 percent. Across the 94 volume checks in that run the largest gap was 0.005 cubic metres (0.0015 percent). The quantity formulas are also tested against hand arithmetic on simple shapes (`tests/test_quantities.py`).
- **Full builds with renders** (draft quality, 960 x 540, four stills and a GLB, on the CPU): all 7 starting points passed, 75 to 107 seconds each (median 99.8 s). Houses take about 100 s, bridges about 78 s.
- **Test suite:** 775 tests pass with `bpy`, the layout solver and `ezdxf` installed (Python 3.13), counted on 14 December 2026. On Python 3.10 with only the test requirements (no Blender, no solver), 721 pass and 33 are skipped. No test calls the network. (On 11 December it was 419 tests, and 130 on 8 December.)
- **Elevations:** every elevation of every building starting point and the L-shaped example, in both styles, looked at as pictures. A test checks hidden parts by brute force: at points along every drawn line, no face that covers the point is nearer than the line.
- **Render colours:** six wall colours rendered and the sunlit front wall measured against the picked colour, on 11 December 2026: within 10 degrees of hue (9.5 for a near-grey stone, at most 2.3 for the other five) and 0.04 of lightness.
- **DXF:** every drawing of every starting point, elevations included, is read back with ezdxf and audited with no errors. I have not opened them in AutoCAD or LibreCAD myself.
- **Browser:** every tab looked at in Chromium at 1920 x 1080 and 1440 x 900, with no console errors.
- **On GitHub:** since the repository went public on 8 December 2026 the workflow runs on every push. The tests that need no Blender pass on Linux and on Windows for Python 3.10, 3.11, 3.12 and 3.13, and the engine tests and a 20-variant evaluation pass on Linux with `bpy` 5.2.5.

## What has not been tested

- **The app has not been run by hand on Windows or macOS.** On Windows the rules, drawings, quantities, DXF and server tests pass on GitHub, but the launcher, finding Blender and the GPU set-up have never been run there, and nothing at all has been run on macOS. They are written carefully (paths with spaces, no shell assumptions). Reports welcome.
- **The Blender program itself** (as opposed to the `bpy` module) has not been run with this version.
- **GPU rendering** has not been tested; there was no GPU. The fallback to the CPU when no GPU is found has been tested. A GPU that fails part way through a render should also fall back, but I could not make that happen here.
- **Turntable videos** (they need ffmpeg) are not part of the automated runs. One was made through the app on Linux for the demo video, and it worked.
- **Browsers other than Chromium.**

## Limits

- Concept models. No structure is designed: girder, truss and pylon sizes are proportion rules, not calculations.
- Rule numbers come from the 2005 text of the National Building Code of India (Part 3), IRC:5-2015 and textbook rules of thumb. The 2016 code was withdrawn on 30 April 2026 and replaced by the National Building Construction Standards 2026, which I have not read. City bye-laws differ. [docs/RULES.md](docs/RULES.md) gives the source of every number and marks the rules of thumb. None of it is legal compliance.
- No setback, coverage or FSI numbers are built in, because they differ by city and plot size. You type them.
- Quantities are from the model geometry: no foundations, lintels, reinforcement or wastage. Not a bill of quantities for tendering.
- The Design tab makes one fixed room layout for buildings. Other layouts (an L-shaped house, your own rooms) mean writing the spec: see [docs/WRITING-A-SPEC.md](docs/WRITING-A-SPEC.md).
- Bridges are straight, level and of three types. No arch or suspension bridges, no curves, no gradients.
- One build runs at a time.

## How it works, in six lines

1. A design is one JSON spec in metres. The form makes it from a few sizes, or you write it ([docs/SPEC.md](docs/SPEC.md)).
2. Pure Python rules check it; errors stop a build.
3. Pure Python turns it into plans, elevations, DXF and quantities, so all of that works without Blender.
4. A local server runs Blender in the background, which builds the model from the same spec with plain meshes, no booleans.
5. The built model is measured against the spec: counts, sizes, ground contact and volumes.
6. Blender renders and exports, and everything lands in a dated build folder with a `report.json`.

More in [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md).

## Development

```
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt        # pytest and ezdxf, for the tests only
.venv/bin/python -m pytest
```

Engine tests need the `bpy` module (`pip install -r requirements-engine.txt`, Python 3.13) and are skipped without it. See [CONTRIBUTING.md](CONTRIBUTING.md) for the house rules and [CHANGELOG.md](CHANGELOG.md) for what changed.

The app's server uses only the Python standard library. It listens on 127.0.0.1 and makes no network calls, except when AI options are turned on with an access key: then it calls the model service named in `config.json`, and nothing else. three.js is included in `web/vendor` under its MIT licence.

## Licence

MIT. Copyright (c) 2026 Tenth Day Labs. See [LICENSE](LICENSE).

The one exception is the `engine/` folder, which is GPL v3 or later (see [engine/LICENSE](engine/LICENSE)). Its scripts run inside Blender and use Blender's Python API, and Blender asks that such scripts be shared under the GPL. Everything else stays MIT.

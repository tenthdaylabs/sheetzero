# How it works

## In six lines

1. A design is one JSON spec in metres (`projects/<id>/spec.json`). The form makes it from a few size fields, or you write it.
2. `shared/rules.py` checks it. Errors stop a build; guidelines warn.
3. `shared/drawings.py`, `shared/dxf.py` and `shared/quantities.py` turn the spec into plans, the four building elevations, a site plan or a bridge elevation (SVG and DXF) and concept quantities. Pure Python, so this is instant and needs no Blender.
4. The local server starts Blender in the background with `engine/build.py`, which builds the model from the same spec with plain meshes (no booleans).
5. `engine/checks.py` measures the built model and compares it with the spec: counts, sizes, ground contact, and the mesh volume of walls, slabs or deck against the Python quantities.
6. Blender renders stills, exports GLB, and writes everything into a dated build folder with `report.json`.

## Parts

```
server/server.py     local web server and build queue. Standard library only. Listens on 127.0.0.1.
web/                 the browser app. Plain JavaScript modules, no build step. three.js is in web/vendor.
shared/              pure Python, no Blender:
  rules.py             validation (structure first, then the rules in docs/RULES.md)
  generate.py          size fields -> full spec, and the starting points
  geom.py              polygon helpers (offsets, point in polygon, grid cells for slabs)
  drawings.py          SVG plans, building elevations, site plan, bridge elevation, title block
  elevation.py         the four building elevations from the solids, with hidden parts hidden
  dxf.py               the same drawings as ASCII DXF (R12)
  quantities.py        concept quantities, door and window schedule, rough cost, CSV
  solids.py            the building as plain boxes and prisms, the same geometry the engine builds
  edits.py             typed edit operations, the edit log, undo and redo (see docs/EDITS.md)
  look.py              the look: part colours, ready palettes, the elevation kit sizes and their defaults
  units.py             metres and feet-and-inches
  blender.py           finds Blender on Windows, macOS and Linux
  outputs.py           writes drawings and quantities into a folder
engine/              runs inside Blender 5.2:
  build.py             entry point: build, check, export, render, write report.json
  building.py          storeys, walls with openings, slabs, stairs, roof
  bridge.py            deck, girders, truss, pylons and cables, piers, abutments
  core.py              mesh helpers, materials, lights, camera, render, GPU set-up and fallback
  checks.py            acceptance checks on the built scene
sheetzero.py        command line
scripts/evaluate.py  builds many designs through the real engine and writes a dated report
tests/               pytest. Engine tests run only where bpy can be imported.
```

## Why the model and the quantities agree

The quantities are not measured from the model; they are worked out in Python from the spec, the same way the engine builds it. Then every build measures the model and compares:

- **Walls.** Each wall is a grid of cells cut at every jamb, sill and head line, with the cells inside openings left out (`core.grid_solid`). Exterior walls run from half a wall thickness before their start point to half a thickness before their end, so the loop closes with no overlap at the corners. Python works out the same volume: length x clear height x thickness, minus each opening. Interior walls run into the walls they meet; that overlap is counted in the wall-by-wall volume and taken out again for the net brickwork figure.
- **Slabs.** The footprint, offset to the outer face of the walls, is split into a grid of cells, with the stair holes left out (`geom.grid_cells`, `core.grid_slab`). Python adds up the same cells.
- **Deck.** Deck slab, wearing course on the carriageway and raised footpaths.

Blender's `bmesh.calc_volume` gives the volume of each closed mesh. The check passes when the two agree within 1 percent. In the evaluation run of 8 December 2026 the largest gap over 94 checks was 0.005 cubic metres.

Things the quantities leave out: plinth fill, foundations, lintels, sunshades, stair concrete, reinforcement, wastage. Plaster is both faces of every wall on the centre-line length, with openings out and no jambs.

## Elevations

A building has four elevations next to its plans: front, rear, left and right (`shared/elevation.py`). Left and right are as you stand at the front of the building, looking at it. They are drawn from the Python solids (`shared/solids.py`), so they always agree with the live model and the Blender build, and they are orthographic.

Hidden parts are hidden exactly. Every solid is a box or a prism, so every face is flat:

1. Only the faces that point at the viewer are kept.
2. Coplanar faces of one kind of part are joined and only their outline is kept, so a wall shows its outline and its openings, not the cells the engine cuts it into.
3. Each outline segment is clipped against every face in front of it. Along a segment both depths are linear, so the hidden stretch is worked out exactly, not sampled.
4. Lines that lie on top of each other are drawn once.

The colour style also paints the faces far to near, ordered pairwise by their depth at a point inside both outlines. A test checks the result by brute force: at points along every drawn line, no face that covers the point is nearer than the line.

Each sheet has the ground line, level marks on the right (ground, plinth top, each floor, roof level, and the parapet top or the ridge top), the overall width under the ground and the overall height on the left (the building's bounds from `solids.bounds`, so sills, sunshades, the canopy, steps and bands may stick out past them), and the title block. Two styles: **line** (paper and ink, the default) and **colour** (each part in its colour from the look, with ink lines). The DXF has the lines on layers `A-ELEV-WALL`, `A-ELEV-ROOF`, `A-ELEV-TRIM`, `A-ELEV-STEP`, `A-ELEV-OPEN`, `A-ELEV-GRND` and `A-ELEV-LEVEL`, in metres, with x measured from the building's left edge and y the height above ground; a closed outline is one closed polyline.

Bridges are out of scope here: a bridge keeps its one side elevation.

## Coordinates and conventions

- Metres, Z up. Building front at `y = 0`. Bridges along `+x`, centred on `y = 0`.
- Every Blender object carries a custom property `kind` (wall, slab, window, door, plinth, parapet, coping, stair, roof, deck, barrier, marking, girder, pier, pylon, cable, truss, abutment, context, ground). Checks, export and the 3D viewer rely on it. `context` is scenery (river, approach roads, paved apron) and is not counted in sizes or in where the viewer points the camera.
- The GLB export leaves out the ground plane. The viewer draws its own.

## Rendering and the GPU

Cycles renders on the GPU when one is found (OptiX, CUDA, HIP, oneAPI or Metal, in that order). If none is found, or GPU set-up throws, or a GPU render fails part way, the build switches to the CPU and says so in `report.json` (`render.note`), on the Renders tab and in the Activity log. Set `"gpu": false` in `config.json` to always use the CPU.

Draft quality is 960 x 540 at 24 samples; standard 1600 x 900 at 64; final 1920 x 1080 at 160. A turntable video needs ffmpeg on the PATH (or its path in `config.json`).

## The setting in the pictures

When a design has a plot, the stills and the live 3D view show it on that plot: paving inside a compound wall about 1.5 m high (a low wall with a railing on the road side) on each side where the house stands at least 0.6 m from the plot line (elsewhere the house is the boundary), a drive from the road to the widest opening of 2 m or more on the road side of the ground storey (a car porch or a parking door), a wicket gate and path to the main door when it is more than 1 m from the drive, a footpath, kerb and road along the road side, a few trees outside the wall, and ground that fades into a plain sky. This is a setting, for the picture only, not part of the design. `shared/setting.py` makes its geometry from the plot; `engine/setting.py` and `web/setting.js` draw it. The build adds it after the checks, the 3D model export and the .blend file, so it is never counted in quantities, checks, drawings, DXF or the model's size. A design without a plot gets plain ground, as before.

Inside the house, the live 3D view draws furniture, floor tiles and ceilings from `shared/furnish.py`, for the picture only, not part of the design. The server sends them with the live model but apart from its solids (`furniture`, beside `solids`), so the volumes, quantities, checks and exports are the same with or without them (`tests/test_inside.py`). `shared/inside.py` gives each room a standing point (the same point the Blender 360 picture is taken from), its clear size, and its ways on: each door with the room on its other side or outside, and the stair as a way up or down. `web/editor.js` uses them to step inside a room, look round and walk through doors; `web/pano.js` is the 360 viewer for the Blender room pictures, and reads `panos.json` from the build.

The hero still is taken from the road side, three quarters on, at about eye height (1.6 m plus an eighth of the house's height), with a level camera and lens shift (upright walls stay upright) and the horizon in frame. The sun stands 35 degrees to the right of the road side, 38 degrees up, so the road side is lit and the sunshades throw their shadows on the wall.

### Light, sky and colour

The sky is Blender's physical sky (the Sky Texture node, multiple scattering, a little haze) with its sun where the sun lamp is. The camera and anything that mirrors (glass, glossy tiles) see that sky with its sun disc; below the horizon they see the haze just above it, so there is no dark band. Everything else is lit by the same sky, its colour taken part way to grey and much weaker, and by the sun lamp, which gives the sharp shadows. The far ground fades into the sky's own colour in each direction, and a few groups of trees stand far off in the fields, veiled by the same haze.

The day stills use the Khronos PBR Neutral view transform: a colour lit by about 1.0 of light comes back as itself, as with Standard, and only the brightest parts roll off instead of burning out (AgX and Filmic were tried: both grey and desaturate the picked colours, see the changelog). Measured on the film house at draft (median of the sunlit faces that face the road; colour difference in Lab against the picked colour, before this pass and after): hero still, wall #EDF1F3 1.2 and 2.5, ground storey wall #B1BFB3 2.3 and 2.1, band #2D6688 4.3 and 0.5, plinth #2D6688 4.3 and 1.7; front view 4.8 and 3.6, 3.9 and 2.3, 2.9 and 2.9, 3.9 and 1.9. What moved is lightness: the light walls come out 2 to 4 per cent darker, the trim no longer comes out lighter than picked. Walls turned from the sun are lit by the sky only and read as shaded and a little cool.

### Finishes and setting, for the picture only

After the checks, the model file and the .blend, `engine/dress.py` gives the house's own materials procedural finishes, each keeping its picked colour as its mean: plaster with a fine sand grain and soft patches (walls, parapet, compound wall), paint with a soft sheen (slab edges, bands, sills, sunshades, canopy, coping), a coursed stone face on the plinth, wood grain on doors, cement on steps and stairs, glass that mirrors the sky over a dim room, and tiles on the apron. At standard and final quality, the Bevel shader node rounds the edges in the render; no mesh of a measured part changes. It also lays a thin tiled floor over every storey's whole floor (under the rooms' own floor finishes), so no enclosed floor shows the bare plinth or slab, and puts a steel handle on each outside door. All of it is kind "context".

The setting's materials: cement tiles on the plot, concrete bays on the drive, pavement slabs and kerb stones with joints, a road of fine stone in bitumen with worn patches, grass in patches of different greens and dry ground. Trees have a trunk, branches into each part of the crown, and the crown as single leaves round a dark core, each leaf its own shade. `shared/setting.py` `extras()` adds, for the Blender pictures only, shrubs in a bed behind the road wall, a potted plant either side of the main door's steps, and a sliding gate leaf parked behind the road wall where there is room; the live view does not draw these yet.

## Inside the house in the pictures

Furniture, floor tiles, ceilings, an inside wall colour, door and window trims, open door leaves and room lights are
for the picture only, not part of the design, in the same way as the setting. `shared/furnish.py` makes them from the
spec (pure Python, used by the Blender build and the live view); `engine/inside.py` draws them. The build adds them
after the checks, the 3D model export, the .blend file and the day stills, so nothing in them is counted in
quantities, checked, drawn in the plans or the DXF, or exported in the model file. At the end of the build the three
volume checks (walls, slabs, floor bands) are taken again; `report.json` holds both sets under
`volumes_after_pictures` and `equal` must be true. On the house's own objects only what changes no volume is touched:
the material of wall faces that face a room, the glass (clear, so the sun comes in), and the closed door leaves,
which give way to open ones.

What goes in each room is chosen by the room's type: the `type` the design bridge writes for new projects, else words
in the room's name (bedroom, living, hall, kitchen, toilet, parking, pooja, balcony, terrace, passage, study and a
few more), else its usage. A bedroom gets a bed sized to the room with side tables when they fit and a wardrobe on a
blank wall; a living room a sofa, a low table and a TV unit on the facing wall, and a dining set when it has 16 sq m or
more; a kitchen a 0.6 m counter along the wall with the window, the sink under the window and a hob, an L return and a
fridge when they fit; a toilet a shower corner, a WC and a basin; parking a small car (or nothing); a pooja room a
shelf; a balcony two chairs or one; a passage nothing. The rules, all tested in `tests/test_furnish.py` over the
standard plans and the fixture houses: every piece inside the room's clear rectangle; no two pieces overlap; 0.9 m
clear in front of every door on both sides (0.3 m in front of a car opening); nothing in front of a window higher than
its sill but a kitchen counter; a 0.6 m path from each door to a standing point near the room's middle; a room too
small for a piece does not get it; the same spec gives the same result.

Build outputs for the inside, each off unless asked for:

- `inside`: one 360 picture per room a person stands in (living, dining, kitchen, bedrooms, passage, balcony, study),
  equirectangular, 2 to 1, from eye height (1.55 m) at the standing point, in `panos/` as JPEG; `panos.json` with each
  room's storey, camera point, the direction the middle of the picture looks (`yaw_deg`, from +x anticlockwise) and its
  doors with where they lead and where they show in the picture (`u` left to right, `v` top to bottom). And one cutaway
  per storey (`cutaway_<storey>.png`): that storey seen from above at an angle with everything over its walls hidden.
- `dusk`: `render_dusk.png`, the hero view at dusk, a low warm sun, a deep sky, the room lights on.
- `walkthrough`: `walkthrough.mp4`, about 25 seconds at eye height from the road through the main door, the living
  room, the kitchen and back, up a dog-leg stair when there is one, to a bedroom window or the balcony.
- `turntable` (as before, now in the setting): one level camera on a circle round the house, a little above eye level,
  looking at the middle of the house, the same distance, height and lens for every frame, so the house turns smoothly
  and stays the same size; the whole house and 2 m of ground round it stay in frame. The sun stays put.

The day stills keep their colour rule (PBR Neutral view, picked colours stay close); the cutaways are day views and
keep it too. The room pictures and the walk use the AgX view (medium high contrast), a morning sun 20 degrees up that
reaches under the sunshades and lays patches of light where a window faces it, the sky three times as strong as light
through the windows, and the ceiling lights at a quarter. The dusk view is not held to the colour rule: the sun has
set behind the house, so the sky glows warm at the horizon in the picture and is deep blue above; the rooms, the
bedside lamps, the pendant over the dining table, a porch light and a small lamp on each gate pier are lit.

Each room gets, besides its furniture (`shared/furnish.py`, the same rules): curtains at the sides of its windows
with a rod above (living, dining, bedroom, study), a rug under the low table or at the bed, a framed picture over the
sofa or the bed, a pendant over the dining table, wall cabinets and a tiled splash-back in the kitchen, tiled walls to
2.1 m in a toilet, and a potted plant in a free corner. One wall of each living room, bedroom and dining room (behind
the sofa, the bed or the table) takes a soft shade of the house's trim colour; bedrooms have a wood-look plank floor.
Furniture has fabric with a weave, wood with grain, metal, glossy ceramic, a granite counter top and a mirror that
reflects the room. Decor is tested like the furniture: inside the room, nothing low in front of a door, nothing over
a window opening but the rod above it, nothing through a piece of furniture.

The turntable camera stands a little above eye level (1.8 m plus 15 per cent of the house's height); where a
compound wall more than 0.8 m from the house would hide the ground floor sills, it rises only as far as that wall
needs, the same height all the way round. Trees and shrubs in the near half of the way from the camera to the house
fade out for those frames (they still cast their shadow), so they stay in the turn and never fill the frame.

The walk's camera never tilts or rolls: looking up or down a stair is a lens shift of at most 12 degrees, so upright
lines stay upright. It looks 1.2 m ahead on the level and 2.2 m ahead on a stair, turning at most 72 degrees a second
(160 on a stair). The open leaves of the doors it passes within 0.6 m of are left out of its frames (the doorway reads
as open), and it keeps 0.5 m from the leaves it can see. The exposure eases from the outside to the rooms over about a
second at the main door. In a doorway or on a one-metre stair flight the camera is closer than 0.5 m to the jambs and
the stair walls (0.23 m at the closest on the film house).

Sizes at draft, standard and final: room pictures 1536 x 768 (6 samples), 4096 x 2048, 4096 x 2048; cutaways 1280 x 960,
1920 x 1440, 2400 x 1800; dusk 960 x 540, 1600 x 900, 1920 x 1080; walk 640 x 360 at 12 frames a second, 1280 x 720
at 24, 1920 x 1080 at 30; turntable 36, 72, 120 frames. Times measured on a 2 processor machine with no GPU are in
the changelog of the release that adds them.

## Finding Blender

In this order: the `SHEETZERO_BLENDER` environment variable, `"blender"` in `config.json`, the usual install folders (`Program Files\Blender Foundation\*` on Windows, `/Applications/Blender.app` on macOS, `/opt`, `/snap/bin`, `/usr/bin` and Flatpak on Linux), the PATH, and last the `bpy` module in the Python that runs the app. `python sheetzero.py blender` shows what was found.

## The build folder

```
projects/<id>/builds/<yyyymmdd-hhmmss>/
  spec.json          the spec as it was built
  report.json        checks, stats, quantities, render settings, timings, any error
  model.glb          the 3D model
  model.blend        Blender file (when asked for)
  render_*.png       stills
  turntable.mp4      when asked for
  render_dusk.png    when asked for (dusk)
  panos/*.jpg        360 room pictures, and panos.json beside them (inside)
  cutaway_*.png      one per storey (inside)
  walkthrough.mp4    when asked for (walkthrough)
  drawings/*.svg     plans, the four elevations (line style, and colour style as *-colour.svg), site plan or bridge elevation
  drawings/*.dxf     the same as DXF
  quantities.csv     concept quantities
  quantities.json
```

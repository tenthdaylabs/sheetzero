"""Write a stand-in build with test pictures, so the Renders tab's 360 viewer, cutaways and dusk picture can be checked
without a Blender run. Every picture says TEST PICTURE on it. Needs Pillow (not needed by the app or the tests).

  python3 tests/fixtures/make_inside_build.py PROJECT_FOLDER

The room pictures are labelled grids, 2048 x 1024, equirectangular, and panos.json is in the form engine/pictures.py
writes: the middle of the picture looks along yaw_deg (degrees counter-clockwise from +x in plan), right in the picture
turns clockwise seen from above, v runs from straight up (0) to straight down (1), and each door has its u and v. Each door is drawn on the grid as a ring where the viewer must put its
mark, so a screenshot shows at once whether the viewer's marks and the picture agree.
"""
import json
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from shared import furnish, inside  # noqa: E402

W, H = 2048, 1024
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
STAND = ("living", "dining", "kitchen", "bed", "passage", "balcony", "hall")


def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default()


def uv(camera, at, centre):
    dx, dy, dz = at[0] - camera[0], at[1] - camera[1], at[2] - camera[2]
    yaw = math.degrees(math.atan2(dy, dx))
    e = math.degrees(math.atan2(dz, math.hypot(dx, dy)))
    u = (0.5 + (centre - yaw) / 360.0) % 1.0
    v = 0.5 - e / 180.0
    return u * W, v * H


def grid(room, storey, centre, camera, doors):
    im = Image.new("RGB", (W, H), (236, 241, 244))
    d = ImageDraw.Draw(im)
    d.rectangle([0, H // 2, W, H], fill=(214, 222, 214))         # below the horizon: a floor colour
    for k in range(0, 360, 15):
        yaw = (centre - (k - 180)) % 360                           # the plan direction seen at this column
        x = k / 360.0 * W
        d.line([x, 0, x, H], fill=(86, 96, 120) if k % 90 == 0 else (175, 186, 198), width=3 if k % 90 == 0 else 1)
        d.text((x + 4, H // 2 + 6), "%d" % round(yaw), fill=(20, 33, 61), font=font(20))
    for e in range(-75, 90, 15):
        y = (0.5 - e / 180.0) * H
        d.line([0, y, W, y], fill=(20, 33, 61) if e == 0 else (175, 186, 198), width=3 if e == 0 else 1)
    d.text((W // 2 - 300, 120), "TEST PICTURE, not a render", fill=(20, 33, 61), font=font(44))
    d.text((W // 2 - 300, 180), "%s, %s" % (room, storey), fill=(11, 93, 75), font=font(60))
    d.text((W // 2 - 300, 260), "middle looks along %d degrees in plan" % round(centre), fill=(86, 96, 120), font=font(30))
    for dr in doors:
        x, y = uv(camera, dr["at"], centre)
        for dx in (-W, 0, W):
            d.ellipse([x + dx - 34, y - 34, x + dx + 34, y + 34], outline=(11, 93, 75), width=8)
            d.text((x + dx - 60, y + 44), "door: " + dr["to_room"], fill=(11, 93, 75), font=font(24))
    return im


def flat(text, colour):
    im = Image.new("RGB", (1280, 720), colour)
    ImageDraw.Draw(im).text((60, 320), text, fill=(255, 255, 255), font=font(54))
    return im


def main(project):
    with open(os.path.join(project, "spec.json"), encoding="utf-8") as f:
        spec = json.load(f)
    rooms = inside.rooms(spec, furnish.furnish(spec))
    pick = [r for r in rooms if any(w in r["name"].lower() for w in STAND)]
    ids = {r["index"]: "%s-%s" % (r["storey"], r["name"].lower().replace(" ", "-")) for r in pick}
    out = os.path.join(project, "builds", "20261214-test-inside")
    os.makedirs(os.path.join(out, "panos"), exist_ok=True)
    panos = []
    for k, r in enumerate(pick):
        centre = (90 + 37 * k) % 360
        doors = [{"at": w["at"], "to_room": w["to_name"]} for w in r["ways"]]
        name = "panos/%s.jpg" % ids[r["index"]]
        grid(r["name"], r["storey"], centre, r["eye"], doors).save(os.path.join(out, name), quality=88)
        rec = []
        for w in r["ways"]:
            x, y = uv(r["eye"], w["at"], centre)
            to = {"outside": "outside", "up": "Stair", "down": "Stair"}.get(w["kind"], w["to_name"])
            rec.append({"id": w["opening"], "to": to, "u": round(x / W, 4), "v": round(y / H, 4), "width": 0.9})
        panos.append({"room": r["name"], "storey": r["storey"], "type": "test", "file": name, "camera": r["eye"],
                      "yaw_deg": centre, "doors": rec})
    with open(os.path.join(out, "panos.json"), "w", encoding="utf-8") as f:
        json.dump({"projection": "equirectangular", "size": [W, H], "rooms": panos}, f, indent=1)
    cuts = []
    for st in spec["storeys"]:
        flat("TEST PICTURE: cutaway of %s" % st["name"], (79, 109, 122)).save(os.path.join(out, "cutaway_%s.png" % st["name"]))
        cuts.append({"storey": st["name"], "file": "cutaway_%s.png" % st["name"]})
    flat("TEST PICTURE: dusk", (20, 33, 61)).save(os.path.join(out, "render_dusk.png"))
    rep = {"ok": True, "quality": "draft", "seconds": 0, "files": {"stills": [], "panos": "panos.json", "cutaways": [c["file"] for c in cuts], "dusk": "render_dusk.png"},
           "render": {"note": "Test pictures, not rendered by Blender."}}
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1)
    print(out, len(panos), "room pictures")


if __name__ == "__main__":
    main(sys.argv[1])

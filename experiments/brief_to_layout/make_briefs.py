"""Writes briefs/briefs_test.json (36, frozen, never used for tuning) and briefs/briefs_dev.json (6, for tuning).
Run once; the files are committed and then left alone."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = [(20, 30), (30, 40), (30, 50), (40, 60)]
FACINGS = ["N", "E", "S", "W"]
PACKS = ["telangana", "karnataka_bengaluru", "tamil_nadu", "maharashtra_udcpr"]
VASTU = ["none", "prefer", "strict"]
ROADS = [6, 9, 12, 9, 18, 9, 7.5, 12]


def indian():
    out, k = [], 0
    for si, (w, d) in enumerate(SIZES):
        for fi, fac in enumerate(FACINGS):
            for beds in (2, 3):
                if si <= 1:
                    floors = 2 if beds == 3 else 1
                else:
                    floors = 2 if (beds == 2) == (fac in ("N", "S")) else 1
                pack = PACKS[(fi + (beds - 2) * 2 + si) % 4]
                rooms = []
                car = not (si == 0 and fac in ("E", "W")) and not (si == 1 and fac == "S" and beds == 2) and not (si == 2 and fac == "W" and beds == 3)
                if car:
                    rooms.append({"type": "parking", "cars": 1})
                pooja = (fi + beds) % 2 == 0
                if pooja:
                    rooms.append({"type": "pooja"})
                if k % 3 == 0:
                    rooms.append({"type": "sitout"})
                if w >= 40 and beds == 3:
                    rooms.append({"type": "dining"})
                stair = "none" if floors == 1 else ("outside" if k % 7 == 3 else "inside")
                b = {"id": "T%02d" % (k + 1), "plot": {"width": w, "depth": d, "unit": "ft"}, "facing": fac,
                     "road_width": "%gm" % ROADS[k % len(ROADS)], "rules": {"pack": pack}, "floors": floors,
                     "bedrooms": beds, "toilets": beds, "rooms": rooms, "stair": stair, "vastu": VASTU[(k * 5 + si) % 3],
                     "min_sizes": "national", "notes": ""}
                out.append(b)
                k += 1
    return out


def generic():
    return [
        {"id": "T33", "plot": {"width": 12, "depth": 18, "unit": "m"}, "facing": "S", "road_width": "10m",
         "rules": {"pack": "custom", "setbacks": {"front": "3m", "rear": "2m", "left": "1.5m", "right": "1.5m"}},
         "floors": 1, "bedrooms": 2, "toilets": 2,
         "rooms": [{"type": "office", "name": "Home office"}, {"type": "utility", "name": "Utility room"}, {"type": "dining"}, {"type": "parking", "cars": 1}],
         "stair": "none", "vastu": "none", "min_sizes": "national", "notes": "Open kitchen next to dining. Garage on the street side."},
        {"id": "T34", "plot": {"width": 7.5, "depth": 24, "unit": "m"}, "facing": "W", "road_width": "8m",
         "rules": {"pack": "none"}, "floors": 2, "bedrooms": 3, "toilets": 2,
         "rooms": [{"type": "utility", "name": "Laundry"}, {"type": "office", "name": "Home office"}],
         "stair": "inside", "vastu": "none", "min_sizes": "off", "notes": "Narrow terraced townhouse, party walls on both sides. Bedrooms upstairs."},
        {"id": "T35", "plot": {"width": 15, "depth": 15, "unit": "m"}, "facing": "N", "road_width": "12m",
         "rules": {"pack": "custom", "setbacks": {"front": "4m", "rear": "3m", "left": "2m", "right": "2m"}},
         "floors": 1, "bedrooms": 3, "toilets": 2,
         "rooms": [{"type": "parking", "cars": 2}, {"type": "utility", "name": "Mud room"}, {"type": "family", "name": "Family room"}],
         "stair": "none", "vastu": "none", "min_sizes": "national", "notes": "Single storey family home with a double carport."},
        {"id": "T36", "plot": {"width": 9, "depth": 20, "unit": "m"}, "facing": "E", "road_width": "6m",
         "rules": {"pack": "none"}, "floors": 2, "bedrooms": 2, "toilets": 2,
         "rooms": [{"type": "store", "name": "Storage"}, {"type": "utility", "name": "Utility room"}, {"type": "office", "name": "Studio"}],
         "stair": "inside", "vastu": "none", "min_sizes": "national", "notes": "Two storey house, living downstairs, bedrooms upstairs."},
    ]


def dev():
    return [
        {"id": "D01", "plot": {"width": 25, "depth": 40, "unit": "ft"}, "facing": "E", "road_width": "9m", "rules": {"pack": "telangana"},
         "floors": 2, "bedrooms": 2, "toilets": 2, "rooms": [{"type": "parking", "cars": 1}, {"type": "pooja"}], "stair": "inside",
         "vastu": "prefer", "min_sizes": "national", "notes": ""},
        {"id": "D02", "plot": {"width": 35, "depth": 50, "unit": "ft"}, "facing": "N", "road_width": "12m", "rules": {"pack": "karnataka_bengaluru"},
         "floors": 1, "bedrooms": 3, "toilets": 3, "rooms": [{"type": "parking", "cars": 1}, {"type": "pooja"}, {"type": "sitout"}], "stair": "none",
         "vastu": "strict", "min_sizes": "national", "notes": ""},
        {"id": "D03", "plot": {"width": 30, "depth": 45, "unit": "ft"}, "facing": "W", "road_width": "6m", "rules": {"pack": "tamil_nadu"},
         "floors": 2, "bedrooms": 2, "toilets": 2, "rooms": [{"type": "sitout"}], "stair": "outside",
         "vastu": "none", "min_sizes": "national", "notes": "Upper floor may be let out later."},
        {"id": "D04", "plot": {"width": 40, "depth": 50, "unit": "ft"}, "facing": "S", "road_width": "9m", "rules": {"pack": "maharashtra_udcpr"},
         "floors": 2, "bedrooms": 3, "toilets": 3, "rooms": [{"type": "parking", "cars": 1}, {"type": "pooja"}], "stair": "inside",
         "vastu": "prefer", "min_sizes": "national", "notes": ""},
        {"id": "D05", "plot": {"width": 11, "depth": 16, "unit": "m"}, "facing": "N", "road_width": "7m",
         "rules": {"pack": "custom", "setbacks": {"front": "2.5m", "rear": "1.5m", "left": "1m", "right": "1m"}},
         "floors": 1, "bedrooms": 2, "toilets": 1, "rooms": [{"type": "office", "name": "Home office"}, {"type": "utility", "name": "Utility room"}],
         "stair": "none", "vastu": "none", "min_sizes": "national", "notes": "Compact bungalow."},
        {"id": "D06", "plot": {"width": 8, "depth": 22, "unit": "m"}, "facing": "S", "road_width": "10m", "rules": {"pack": "none"},
         "floors": 2, "bedrooms": 3, "toilets": 2, "rooms": [{"type": "utility", "name": "Laundry"}, {"type": "parking", "cars": 1}], "stair": "inside",
         "vastu": "none", "min_sizes": "national", "notes": "Row house."},
    ]


if __name__ == "__main__":
    test = indian() + generic()
    os.makedirs(os.path.join(HERE, "briefs"), exist_ok=True)
    for name, data in (("briefs_test.json", test), ("briefs_dev.json", dev())):
        p = os.path.join(HERE, "briefs", name)
        if os.path.exists(p):
            print("exists, left alone:", p)
            continue
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        print("wrote", p, len(data))

"""Writes briefs/briefs_test2.json: 16 unseen briefs, frozen before any round 2 change is evaluated. Never used for tuning."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK = {"outer": "200mm", "inner": "100mm"}


def b(i, w, d, unit, fac, road, pack, floors, beds, rooms, vastu, stair=None, walls=None, toilets=None, setbacks=None, mins="national", notes=""):
    r = {"id": "S%02d" % i, "plot": {"width": w, "depth": d, "unit": unit}, "facing": fac, "road_width": road, "rules": {"pack": pack},
         "floors": floors, "bedrooms": beds, "toilets": toilets or beds, "rooms": rooms,
         "stair": stair or ("inside" if floors == 2 else "none"), "vastu": vastu, "min_sizes": mins, "notes": notes}
    if setbacks:
        r["rules"]["setbacks"] = setbacks
    if walls:
        r["walls"] = walls
    return r


CAR = {"type": "parking", "cars": 1}
POOJA = {"type": "pooja"}
SIT = {"type": "sitout"}
BRIEFS = [
    b(1, 25, 40, "ft", "E", "9m", "telangana", 1, 2, [CAR, POOJA], "prefer"),
    b(2, 25, 40, "ft", "N", "6m", "karnataka_bengaluru", 2, 3, [CAR], "none"),
    b(3, 30, 60, "ft", "S", "12m", "tamil_nadu", 2, 3, [CAR, POOJA, SIT], "strict"),
    b(4, 30, 60, "ft", "W", "9m", "maharashtra_udcpr", 1, 2, [CAR], "none"),
    b(5, 40, 40, "ft", "N", "9m", "telangana", 2, 3, [CAR, POOJA], "prefer", walls=BLOCK),
    b(6, 40, 40, "ft", "E", "12m", "karnataka_bengaluru", 1, 3, [CAR, {"type": "dining"}], "strict"),
    b(7, 50, 80, "ft", "S", "18m", "tamil_nadu", 1, 3, [{"type": "parking", "cars": 2}, POOJA, {"type": "study"}], "prefer"),
    b(8, 50, 80, "ft", "W", "12m", "maharashtra_udcpr", 2, 3, [CAR, POOJA, {"type": "dining"}], "none", walls=BLOCK),
    b(9, 50, 80, "ft", "N", "9m", "karnataka_bengaluru", 2, 4, [{"type": "parking", "cars": 2}, POOJA, SIT], "prefer"),
    b(10, 25, 40, "ft", "W", "7.5m", "tamil_nadu", 2, 2, [SIT], "none", stair="outside", notes="Upper floor to be let out."),
    b(11, 40, 40, "ft", "S", "9m", "maharashtra_udcpr", 2, 2, [CAR, POOJA], "strict"),
    b(12, 30, 60, "ft", "E", "9m", "karnataka_bengaluru", 1, 2, [CAR, SIT], "prefer"),
    b(13, 10, 15, "m", "N", "8m", "custom", 1, 2, [{"type": "utility", "name": "Laundry"}, {"type": "office", "name": "Home office"}], "none",
      walls=BLOCK, toilets=1, setbacks={"front": "3m", "rear": "1.5m", "left": "1m", "right": "1m"}, notes="Single storey, open kitchen and dining."),
    b(14, 8, 25, "m", "E", "6m", "none", 2, 3, [{"type": "utility", "name": "Utility room"}, {"type": "store", "name": "Storage"}], "none",
      toilets=2, mins="off", notes="Terraced house between party walls."),
    b(15, 14, 20, "m", "S", "10m", "custom", 2, 4, [{"type": "office", "name": "Home office"}, {"type": "parking", "cars": 1, "name": "Garage"},
                                                   {"type": "family", "name": "Family room"}], "none",
      toilets=3, setbacks={"front": "4m", "rear": "3m", "left": "1.5m", "right": "1.5m"}),
    b(16, 25, 40, "ft", "S", "9m", "telangana", 2, 2, [CAR, POOJA], "strict"),
]

if __name__ == "__main__":
    p = os.path.join(HERE, "briefs", "briefs_test2.json")
    if os.path.exists(p):
        print("exists, left alone:", p)
    else:
        json.dump(BRIEFS, open(p, "w", encoding="utf-8"), indent=1)
        print("wrote", p, len(BRIEFS))

import json
import os

import pytest

from b2l import brief as B, packs
from shared.layout_check.check import setback_options


def _b(pack, w=30, d=40, unit="ft", floors=1, road="9m", **kw):
    raw = {"plot": {"width": w, "depth": d, "unit": unit}, "facing": "E", "road_width": road, "rules": {"pack": pack}, "floors": floors, "bedrooms": 2}
    raw.update(kw)
    return raw


def test_every_shipped_pack_loads_and_is_flagged_not_verified():
    for pid in ("telangana", "karnataka_bengaluru", "tamil_nadu", "maharashtra_udcpr", "custom", "none"):
        p = packs.load(pid)
        assert p["verified"] is False
        assert all(row["verified"] is False and row["source"] for row in p["setbacks"])


def test_telangana_30x40():
    raw = _b("telangana")
    sb = packs.setbacks(B.load(raw))
    assert (sb["front"], sb["rear"], sb["side_options"]) == (1500, 1000, [(1000, 1000)])


def test_front_follows_road_width():
    a = packs.setbacks(B.load(_b("tamil_nadu", road="6m")))
    b = packs.setbacks(B.load(_b("tamil_nadu", road="12m")))
    assert a["front"] == 1500 and b["front"] == 3000


def test_custom_pack_reads_the_brief():
    raw = _b("custom", 12, 18, "m")
    raw["rules"]["setbacks"] = {"front": "3m", "rear": "2m", "left": "1.5m", "right": "1m"}
    b = B.load(raw)
    sb = packs.setbacks(b)
    bld = packs.buildable(b, sb)
    assert (bld["x"], bld["y"], bld["w"], bld["h"]) == (1500, 3000, 9500, 13000)


def test_none_pack_is_the_whole_plot():
    b = B.load(_b("none", 9, 20, "m"))
    bld = packs.buildable(b, packs.setbacks(b))
    assert (bld["w"], bld["h"]) == (9000, 20000)


def test_a_made_up_region_is_only_a_data_file(tmp_path):
    made_up = {"id": "atlantis", "name": "Made-up region", "verified": False, "sources": {"X": {"title": "invented for a test"}},
               "setbacks": [{"when": {"plot_area_m2": [None, 500]}, "front_m": {"pct_of": "plot_depth_m", "pct": 10},
                             "rear_m": 2, "sides_m": [[0.5, 0.25]], "source": "X", "verified": False}]}
    (tmp_path / "atlantis.json").write_text(json.dumps(made_up))
    raw = _b("atlantis", 10, 20, "m")
    b = B.load(raw)
    sb = packs.setbacks(b, pack_dir=str(tmp_path))
    assert (sb["front"], sb["rear"], sb["side_options"]) == (2000, 2000, [(500, 250)])


def test_pack_with_no_row_for_the_plot_says_so():
    with pytest.raises(packs.PackError):
        packs.setbacks(B.load(_b("maharashtra_udcpr", 3.2, 8, "m", road="20m")))


def test_checker_reads_the_same_packs_with_its_own_code():
    for pid in ("telangana", "karnataka_bengaluru", "tamil_nadu", "maharashtra_udcpr", "none"):
        for w, d in ((20, 30), (30, 40), (40, 60)):
            for fl in (1, 2):
                raw = _b(pid, w, d, floors=fl)
                b = B.load(raw)
                sb = packs.setbacks(b)
                opts, _ = setback_options(raw)
                assert [(round(f), round(r), round(l), round(rr)) for f, r, l, rr in opts] == [(sb["front"], sb["rear"], l, r) for l, r in sb["side_options"]]


def test_no_region_name_in_code():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    names = ("telangana", "karnataka", "bengaluru", "tamil", "maharashtra", "udcpr", "hyderabad", "chennai")
    for d in ("b2l", "checker"):
        for f in os.listdir(os.path.join(root, d)):
            if f.endswith(".py"):
                text = open(os.path.join(root, d, f), encoding="utf-8").read().lower()
                assert not any(n in text for n in names), f

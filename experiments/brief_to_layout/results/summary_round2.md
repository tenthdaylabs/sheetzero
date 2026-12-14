# Summary of runs: A-test-1-walls, B-test-1-walls

- **A-test-1-walls**: 36 briefs run; drawn with zero hard failures 13; named conflicts 15 (true: 15); other failures 8; USD 0.1927 in total (0.0054 per brief), 50 calls, 102427 tokens in, 64804 out; median 23 s, worst 160 s per brief (wall time, model and solver).
  - model calls per brief: 0 calls: 7 briefs, 1 calls: 19 briefs, 2 calls: 3 briefs, 3 calls: 3 briefs, 4 calls: 4 briefs
- **B-test-1-walls**: 13 briefs run; drawn with zero hard failures 0; named conflicts 7 (true: 7); other failures 6; USD 0.1608 in total (0.0124 per brief), 20 calls, 45111 tokens in, 33859 out; median 0 s, worst 0 s per brief (wall time, model and solver).
  - hard failures in the chosen plan of failed briefs, by check: inside_buildable 6, min_sizes 6, no_sliver 4, stair 3, no_gap 2, reachable 2, outside_wall 2, rooms_present 2, no_overlap 1, openings_fit 1
  - model calls per brief: 0 calls: 7 briefs, 2 calls: 2 briefs, 4 calls: 4 briefs

**By all**

| all | A-test-1-walls: drawn, 0 hard failures | A-test-1-walls: named conflicts | A-test-1-walls: USD per brief | A-test-1-walls: median s | A-test-1-walls: worst s | B-test-1-walls: drawn, 0 hard failures | B-test-1-walls: named conflicts | B-test-1-walls: USD per brief | B-test-1-walls: median s | B-test-1-walls: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| all | 13 / 36 | 15 | 0.0054 | 23 | 160 | 0 / 13 | 7 | 0.0124 | 0 | 0 |

**By rule pack**

| rule pack | A-test-1-walls: drawn, 0 hard failures | A-test-1-walls: named conflicts | A-test-1-walls: USD per brief | A-test-1-walls: median s | A-test-1-walls: worst s | B-test-1-walls: drawn, 0 hard failures | B-test-1-walls: named conflicts | B-test-1-walls: USD per brief | B-test-1-walls: median s | B-test-1-walls: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| telangana | 2 / 8 | 3 | 0.0070 | 19 | 160 | 0 / 2 | 1 | 0.0151 | 0 | 0 |
| tamil_nadu | 1 / 8 | 4 | 0.0038 | 10 | 120 | 0 / 3 | 2 | 0.0074 | 0 | 0 |
| karnataka_bengaluru | 5 / 8 | 2 | 0.0050 | 30 | 91 | 0 / 3 | 0 | 0.0234 | 0 | 0 |
| maharashtra_udcpr | 2 / 8 | 5 | 0.0048 | 13 | 119 | 0 / 4 | 3 | 0.0095 | 0 | 0 |
| custom | 1 / 2 | 1 | 0.0018 | 6 | 11 | 0 / 1 | 1 | 0.0000 | 0 | 0 |
| none | 2 / 2 | 0 | 0.0123 | 68 | 109 | 0 / 0 | 0 | 0.0000 | 0 | 0 |

**By plot**

| plot | A-test-1-walls: drawn, 0 hard failures | A-test-1-walls: named conflicts | A-test-1-walls: USD per brief | A-test-1-walls: median s | A-test-1-walls: worst s | B-test-1-walls: drawn, 0 hard failures | B-test-1-walls: named conflicts | B-test-1-walls: USD per brief | B-test-1-walls: median s | B-test-1-walls: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| 20x30 ft | 0 / 8 | 6 | 0.0028 | 0 | 59 | 0 / 8 | 5 | 0.0110 | 0 | 0 |
| 30x40 ft | 1 / 8 | 3 | 0.0054 | 0 | 91 | 0 / 4 | 1 | 0.0183 | 0 | 0 |
| 30x50 ft | 3 / 8 | 5 | 0.0041 | 78 | 119 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| 40x60 ft | 6 / 8 | 0 | 0.0082 | 29 | 160 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| 12x18 m | 1 / 1 | 0 | 0.0036 | 11 | 11 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| 7.5x24 m | 1 / 1 | 0 | 0.0166 | 109 | 109 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| 15x15 m | 0 / 1 | 1 | 0.0000 | 0 | 0 | 0 / 1 | 1 | 0.0000 | 0 | 0 |
| 9x20 m | 1 / 1 | 0 | 0.0081 | 27 | 27 | 0 / 0 | 0 | 0.0000 | 0 | 0 |

**By floors**

| floors | A-test-1-walls: drawn, 0 hard failures | A-test-1-walls: named conflicts | A-test-1-walls: USD per brief | A-test-1-walls: median s | A-test-1-walls: worst s | B-test-1-walls: drawn, 0 hard failures | B-test-1-walls: named conflicts | B-test-1-walls: USD per brief | B-test-1-walls: median s | B-test-1-walls: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| G | 7 / 18 | 8 | 0.0030 | 11 | 119 | 0 / 8 | 5 | 0.0061 | 0 | 0 |
| G+1 | 6 / 18 | 7 | 0.0077 | 36 | 160 | 0 / 5 | 2 | 0.0224 | 0 | 0 |

**By bedrooms**

| bedrooms | A-test-1-walls: drawn, 0 hard failures | A-test-1-walls: named conflicts | A-test-1-walls: USD per brief | A-test-1-walls: median s | A-test-1-walls: worst s | B-test-1-walls: drawn, 0 hard failures | B-test-1-walls: named conflicts | B-test-1-walls: USD per brief | B-test-1-walls: median s | B-test-1-walls: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 bed | 9 / 18 | 6 | 0.0032 | 13 | 119 | 0 / 7 | 4 | 0.0070 | 0 | 0 |
| 3 bed | 4 / 18 | 9 | 0.0075 | 52 | 160 | 0 / 6 | 3 | 0.0187 | 0 | 0 |

**Briefs impossible at the national minimum sizes by area alone (code arithmetic, no model):**

- T01: requested rooms need at least 47.6 m2 at the national minimums; 1 floor(s) give 45.6 m2
- T05: requested rooms need at least 47.6 m2 at the national minimums; 1 floor(s) give 30.5 m2
- T07: requested rooms need at least 35.1 m2 at the national minimums; 1 floor(s) give 31.8 m2
- T13: rule pack: pack maharashtra_udcpr has no row for this plot (area 111.5 m2, width 9.14 m, road 18.0 m, height 3.45 m)

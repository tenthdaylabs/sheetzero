# Summary of runs: A-test-1-r3, B-test-1-r3

- **A-test-1-r3**: passes within 10 s of solver time per floor (the pass mark): **11**; within 60 s of total solver time: **14**; of these found with soft limits relaxed: 3 (T32, T34, T26)
- **A-test-1-r3**: 36 briefs run; drawn with zero hard failures 14; named conflicts 10 (true: 10); other failures 12; USD 0.1791 in total (0.0050 per brief), 47 calls, 93749 tokens in, 60392 out; median 7 s, worst 180 s per brief (wall time, model and solver).
  - model calls per brief: 0 calls: 7 briefs, 1 calls: 19 briefs, 2 calls: 5 briefs, 3 calls: 2 briefs, 4 calls: 3 briefs
- **B-test-1-r3**: passes within 10 s of solver time per floor (the pass mark): **0**; within 60 s of total solver time: **0**; of these found with soft limits relaxed: 0 (none)
- **B-test-1-r3**: 11 briefs run; drawn with zero hard failures 0; named conflicts 5 (true: 5); other failures 6; USD 0.1608 in total (0.0146 per brief), 20 calls, 45111 tokens in, 33859 out; median 0 s, worst 0 s per brief (wall time, model and solver).
  - hard failures in the chosen plan of failed briefs, by check: inside_buildable 6, min_sizes 6, no_sliver 4, stair 3, no_gap 2, reachable 2, outside_wall 2, rooms_present 2, no_overlap 1, openings_fit 1
  - model calls per brief: 0 calls: 5 briefs, 2 calls: 2 briefs, 4 calls: 4 briefs

**By all**

| all | A-test-1-r3: drawn, 0 hard failures | A-test-1-r3: named conflicts | A-test-1-r3: USD per brief | A-test-1-r3: median s | A-test-1-r3: worst s | B-test-1-r3: drawn, 0 hard failures | B-test-1-r3: named conflicts | B-test-1-r3: USD per brief | B-test-1-r3: median s | B-test-1-r3: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| all | 14 / 36 | 10 | 0.0050 | 7 | 180 | 0 / 11 | 5 | 0.0146 | 0 | 0 |

**By rule pack**

| rule pack | A-test-1-r3: drawn, 0 hard failures | A-test-1-r3: named conflicts | A-test-1-r3: USD per brief | A-test-1-r3: median s | A-test-1-r3: worst s | B-test-1-r3: drawn, 0 hard failures | B-test-1-r3: named conflicts | B-test-1-r3: USD per brief | B-test-1-r3: median s | B-test-1-r3: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| telangana | 3 / 8 | 1 | 0.0058 | 0 | 115 | 0 / 2 | 1 | 0.0151 | 0 | 0 |
| tamil_nadu | 1 / 8 | 3 | 0.0038 | 0 | 180 | 0 / 3 | 2 | 0.0074 | 0 | 0 |
| karnataka_bengaluru | 5 / 8 | 1 | 0.0044 | 18 | 89 | 0 / 3 | 0 | 0.0234 | 0 | 0 |
| maharashtra_udcpr | 2 / 8 | 4 | 0.0048 | 0 | 97 | 0 / 3 | 2 | 0.0127 | 0 | 0 |
| custom | 1 / 2 | 1 | 0.0018 | 9 | 17 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| none | 2 / 2 | 0 | 0.0123 | 63 | 107 | 0 / 0 | 0 | 0.0000 | 0 | 0 |

**By plot**

| plot | A-test-1-r3: drawn, 0 hard failures | A-test-1-r3: named conflicts | A-test-1-r3: USD per brief | A-test-1-r3: median s | A-test-1-r3: worst s | B-test-1-r3: drawn, 0 hard failures | B-test-1-r3: named conflicts | B-test-1-r3: USD per brief | B-test-1-r3: median s | B-test-1-r3: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| 20x30 ft | 0 / 8 | 5 | 0.0028 | 0 | 0 | 0 / 8 | 5 | 0.0110 | 0 | 0 |
| 30x40 ft | 1 / 8 | 2 | 0.0054 | 0 | 89 | 0 / 3 | 0 | 0.0244 | 0 | 0 |
| 30x50 ft | 3 / 8 | 2 | 0.0041 | 19 | 97 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| 40x60 ft | 7 / 8 | 0 | 0.0065 | 24 | 180 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| 12x18 m | 1 / 1 | 0 | 0.0036 | 17 | 17 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| 7.5x24 m | 1 / 1 | 0 | 0.0166 | 107 | 107 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| 15x15 m | 0 / 1 | 1 | 0.0000 | 0 | 0 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| 9x20 m | 1 / 1 | 0 | 0.0081 | 19 | 19 | 0 / 0 | 0 | 0.0000 | 0 | 0 |

**By floors**

| floors | A-test-1-r3: drawn, 0 hard failures | A-test-1-r3: named conflicts | A-test-1-r3: USD per brief | A-test-1-r3: median s | A-test-1-r3: worst s | B-test-1-r3: drawn, 0 hard failures | B-test-1-r3: named conflicts | B-test-1-r3: USD per brief | B-test-1-r3: median s | B-test-1-r3: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| G | 7 / 18 | 5 | 0.0027 | 0 | 32 | 0 / 6 | 3 | 0.0081 | 0 | 0 |
| G+1 | 7 / 18 | 5 | 0.0072 | 22 | 180 | 0 / 5 | 2 | 0.0224 | 0 | 0 |

**By bedrooms**

| bedrooms | A-test-1-r3: drawn, 0 hard failures | A-test-1-r3: named conflicts | A-test-1-r3: USD per brief | A-test-1-r3: median s | A-test-1-r3: worst s | B-test-1-r3: drawn, 0 hard failures | B-test-1-r3: named conflicts | B-test-1-r3: USD per brief | B-test-1-r3: median s | B-test-1-r3: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 bed | 9 / 18 | 5 | 0.0032 | 15 | 73 | 0 / 6 | 3 | 0.0081 | 0 | 0 |
| 3 bed | 5 / 18 | 5 | 0.0068 | 0 | 180 | 0 / 5 | 2 | 0.0224 | 0 | 0 |

**Briefs impossible at the national minimum sizes by area alone (code arithmetic, no model):**

- T01: requested rooms need at least 47.6 m2 at the national minimums; 1 floor(s) give 45.6 m2
- T05: requested rooms need at least 47.6 m2 at the national minimums; 1 floor(s) give 30.5 m2
- T07: requested rooms need at least 35.1 m2 at the national minimums; 1 floor(s) give 31.8 m2
- T13: rule pack: pack maharashtra_udcpr has no row for this plot (area 111.5 m2, width 9.14 m, road 18.0 m, height 3.45 m)

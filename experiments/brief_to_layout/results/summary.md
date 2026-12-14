# Summary of runs: A-test-1, B-test-1

- **A-test-1**: 36 briefs run; drawn with zero hard failures 26; named conflicts 9 (true: 9); other failures 1; USD 0.2937 in total (0.0082 per brief), 75 calls, 164236 tokens in, 97786 out; median 16 s, worst 116 s per brief (wall time, model and solver).
  - model calls per brief: 0 calls: 1 briefs, 1 calls: 18 briefs, 2 calls: 4 briefs, 3 calls: 3 briefs, 4 calls: 10 briefs
- **B-test-1**: 11 briefs run; drawn with zero hard failures 2; named conflicts 0 (true: 0); other failures 9; USD 0.4494 in total (0.0409 per brief), 40 calls, 114037 tokens in, 97038 out; median 52 s, worst 92 s per brief (wall time, model and solver).
  - hard failures in the chosen plan of failed briefs, by check: min_sizes 8, reachable 6, no_sliver 5, no_gap 3, outside_wall 3, rooms_present 3, no_overlap 2, inside_buildable 1
  - model calls per brief: 2 calls: 2 briefs, 4 calls: 9 briefs

**By all**

| all | A-test-1: drawn, 0 hard failures | A-test-1: named conflicts | A-test-1: USD per brief | A-test-1: median s | A-test-1: worst s | B-test-1: drawn, 0 hard failures | B-test-1: named conflicts | B-test-1: USD per brief | B-test-1: median s | B-test-1: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| all | 26 / 36 | 9 | 0.0082 | 16 | 116 | 2 / 11 | 0 | 0.0409 | 52 | 92 |

**By rule pack**

| rule pack | A-test-1: drawn, 0 hard failures | A-test-1: named conflicts | A-test-1: USD per brief | A-test-1: median s | A-test-1: worst s | B-test-1: drawn, 0 hard failures | B-test-1: named conflicts | B-test-1: USD per brief | B-test-1: median s | B-test-1: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| telangana | 5 / 8 | 2 | 0.0087 | 14 | 94 | 0 / 2 | 0 | 0.0433 | 57 | 77 |
| tamil_nadu | 6 / 8 | 2 | 0.0079 | 14 | 98 | 0 / 3 | 0 | 0.0460 | 73 | 92 |
| karnataka_bengaluru | 8 / 8 | 0 | 0.0055 | 28 | 54 | 2 / 3 | 0 | 0.0234 | 18 | 52 |
| maharashtra_udcpr | 4 / 8 | 4 | 0.0088 | 17 | 69 | 0 / 3 | 0 | 0.0515 | 67 | 82 |
| custom | 1 / 2 | 1 | 0.0106 | 63 | 108 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| none | 2 / 2 | 0 | 0.0123 | 73 | 116 | 0 / 0 | 0 | 0.0000 | 0 | 0 |

**By plot**

| plot | A-test-1: drawn, 0 hard failures | A-test-1: named conflicts | A-test-1: USD per brief | A-test-1: median s | A-test-1: worst s | B-test-1: drawn, 0 hard failures | B-test-1: named conflicts | B-test-1: USD per brief | B-test-1: median s | B-test-1: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| 20x30 ft | 2 / 8 | 6 | 0.0127 | 11 | 16 | 1 / 8 | 0 | 0.0470 | 70 | 92 |
| 30x40 ft | 6 / 8 | 2 | 0.0054 | 11 | 43 | 1 / 3 | 0 | 0.0244 | 27 | 49 |
| 30x50 ft | 8 / 8 | 0 | 0.0047 | 16 | 69 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| 40x60 ft | 7 / 8 | 0 | 0.0082 | 32 | 98 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| 12x18 m | 1 / 1 | 0 | 0.0036 | 19 | 19 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| 7.5x24 m | 1 / 1 | 0 | 0.0166 | 116 | 116 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| 15x15 m | 0 / 1 | 1 | 0.0176 | 108 | 108 | 0 / 0 | 0 | 0.0000 | 0 | 0 |
| 9x20 m | 1 / 1 | 0 | 0.0081 | 30 | 30 | 0 / 0 | 0 | 0.0000 | 0 | 0 |

**By floors**

| floors | A-test-1: drawn, 0 hard failures | A-test-1: named conflicts | A-test-1: USD per brief | A-test-1: median s | A-test-1: worst s | B-test-1: drawn, 0 hard failures | B-test-1: named conflicts | B-test-1: USD per brief | B-test-1: median s | B-test-1: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| G | 13 / 18 | 5 | 0.0061 | 14 | 108 | 2 / 6 | 0 | 0.0367 | 50 | 82 |
| G+1 | 13 / 18 | 4 | 0.0102 | 24 | 116 | 0 / 5 | 0 | 0.0458 | 52 | 92 |

**By bedrooms**

| bedrooms | A-test-1: drawn, 0 hard failures | A-test-1: named conflicts | A-test-1: USD per brief | A-test-1: median s | A-test-1: worst s | B-test-1: drawn, 0 hard failures | B-test-1: named conflicts | B-test-1: USD per brief | B-test-1: median s | B-test-1: worst s |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 bed | 14 / 18 | 4 | 0.0054 | 14 | 69 | 2 / 6 | 0 | 0.0367 | 50 | 82 |
| 3 bed | 12 / 18 | 5 | 0.0109 | 25 | 116 | 0 / 5 | 0 | 0.0458 | 52 | 92 |

**Briefs impossible at the national minimum sizes by area alone (code arithmetic, no model):**

- T01: requested rooms need at least 47.6 m2 at the national minimums; 1 floor(s) give 45.6 m2
- T05: requested rooms need at least 47.6 m2 at the national minimums; 1 floor(s) give 30.5 m2
- T07: requested rooms need at least 35.1 m2 at the national minimums; 1 floor(s) give 31.8 m2
- T13: rule pack: pack maharashtra_udcpr has no row for this plot (area 111.5 m2, width 9.14 m, road 18.0 m, height 3.45 m)

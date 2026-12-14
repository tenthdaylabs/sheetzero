# Summary of runs: A2-test2-1

- **A2-test2-1**: passes within 10 s of solver time per floor (the pass mark): **9**; within 60 s of total solver time: **12**; of these found with soft limits relaxed: 3 (S07, S09, S15)
- **A2-test2-1**: 16 briefs run; drawn with zero hard failures 12; named conflicts 4 (true: 4); other failures 0; USD 0.1354 in total (0.0085 per brief), 33 calls, 74354 tokens in, 45256 out; median 30 s, worst 239 s per brief (wall time, model and solver).
  - model calls per brief: 1 calls: 8 briefs, 2 calls: 3 briefs, 3 calls: 1 briefs, 4 calls: 4 briefs

**By all**

| all | A2-test2-1: drawn, 0 hard failures | A2-test2-1: named conflicts | A2-test2-1: USD per brief | A2-test2-1: median s | A2-test2-1: worst s |
|---|---|---|---|---|---|
| all | 12 / 16 | 4 | 0.0085 | 30 | 239 |

**By rule pack**

| rule pack | A2-test2-1: drawn, 0 hard failures | A2-test2-1: named conflicts | A2-test2-1: USD per brief | A2-test2-1: median s | A2-test2-1: worst s |
|---|---|---|---|---|---|
| telangana | 2 / 3 | 1 | 0.0088 | 27 | 239 |
| karnataka_bengaluru | 3 / 4 | 1 | 0.0085 | 45 | 206 |
| tamil_nadu | 2 / 3 | 1 | 0.0098 | 116 | 170 |
| maharashtra_udcpr | 2 / 3 | 1 | 0.0084 | 21 | 195 |
| custom | 2 / 2 | 0 | 0.0084 | 26 | 34 |
| none | 1 / 1 | 0 | 0.0038 | 32 | 32 |

**By plot**

| plot | A2-test2-1: drawn, 0 hard failures | A2-test2-1: named conflicts | A2-test2-1: USD per brief | A2-test2-1: median s | A2-test2-1: worst s |
|---|---|---|---|---|---|
| 25x40 ft | 2 / 4 | 2 | 0.0106 | 114 | 239 |
| 30x60 ft | 2 / 3 | 1 | 0.0076 | 21 | 170 |
| 40x40 ft | 3 / 3 | 0 | 0.0039 | 27 | 28 |
| 50x80 ft | 2 / 3 | 1 | 0.0126 | 116 | 195 |
| 10x15 m | 1 / 1 | 0 | 0.0028 | 19 | 19 |
| 8x25 m | 1 / 1 | 0 | 0.0038 | 32 | 32 |
| 14x20 m | 1 / 1 | 0 | 0.0140 | 34 | 34 |

**By floors**

| floors | A2-test2-1: drawn, 0 hard failures | A2-test2-1: named conflicts | A2-test2-1: USD per brief | A2-test2-1: median s | A2-test2-1: worst s |
|---|---|---|---|---|---|
| G | 6 / 6 | 0 | 0.0049 | 20 | 116 |
| G+1 | 6 / 10 | 4 | 0.0106 | 48 | 239 |

**By bedrooms**

| bedrooms | A2-test2-1: drawn, 0 hard failures | A2-test2-1: named conflicts | A2-test2-1: USD per brief | A2-test2-1: median s | A2-test2-1: worst s |
|---|---|---|---|---|---|
| 2 bed | 6 / 7 | 1 | 0.0055 | 21 | 239 |
| 3 bed | 4 / 7 | 3 | 0.0105 | 116 | 206 |
| 4 bed | 2 / 2 | 0 | 0.0119 | 48 | 62 |

**Briefs impossible at the national minimum sizes by area alone (code arithmetic, no model):**


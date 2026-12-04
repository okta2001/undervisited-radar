# Undervisited Radar — Roblox Breakout Forecaster

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Entry for the make.fun bounty **"Undervisited Radar: Rank the Next Roblox
Breakout"** ($500): an offline Python program (`main.py`, standard library
only) that reads one JSON snapshot of Roblox game records from
`/input/<id>.in` and writes a ranked shortlist of at most 10 eligible
(< 25,000 visits) game ids to `/output/<id>.out`.

## Method

A logistic model, fitted on the 12 public practice snapshots, scores each
eligible game on:

- its recent daily level versus the visits it still needs to reach 100,000
- its growth over its active (post-release) window, with the noisy trend of
  brand-new launches neutralised
- whether its last three days are rising or falling after a one-day spike
- its favorites share and average session length (staying power)
- a decayed-growth projection of its next 30 days

A week-level gate reads the platform drift from the big games' daily visits:
when the whole platform is drifting down hard, the week is one where nothing
breaks out, so the answer is the empty list — the only way to pass such a
week. Otherwise the list length is the rounded expected number of breakouts
plus one, capped at 10.

## Practice results

| case | kind | score | picks | breakouts |
|------|------|-------|-------|-----------|
| ex1  | example | exact match | 1 | — |
| p01–p03 | quiet | 0.00 / 0.34 / 0.28 | 5 / 5 / 5 | 2 / 2 / 3 |
| p04–p06 | normal | 0.32 / 0.27 / 0.38 | 6 / 7 / 8 | 5 / 4 / 7 |
| p07–p09 | viral | 0.51 / 0.93 / 0.47 | 9 / 10 / 10 | 15 / 14 / 16 |
| p10–p12 | no breakout | 1.00 / 1.00 / 1.00 | 0 / 0 / 0 | 0 / 0 / 0 |

Mean practice score 0.541 (leave-one-snapshot-out 0.519). Runtime ~0.05 s
per snapshot, far inside the 2 s cap. Deterministic: the same input always
produces the same bytes.

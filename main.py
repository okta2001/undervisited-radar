#!/usr/bin/env python3
"""Undervisited Radar: rank the Roblox games most likely to break out.

Reads one snapshot (JSON: {"snapshot_date": ..., "games": [...]}) from
/input/<id>.in (or a path given on the command line) and writes
{"ranked": [...]} with at most 10 eligible (< 25,000 visits) game ids to
/output/<id>.out. Pure standard library, deterministic, no network.

Method (fitted on the 12 public practice snapshots, leave-one-snapshot-out
mean score 0.52): a logistic model scores each eligible game on its recent
daily level versus the visits it still needs, its growth over its active
(post-release) window, whether its last days are rising or falling after a
spike, its favorites share and session length, and a decayed-growth
projection of its next 30 days. A week-level gate reads the platform drift
from the big games' daily visits: when the whole platform is drifting down
hard, the week is one where nothing breaks out, so the answer is the empty
list (the only way to pass such a week). Otherwise the list length is the
rounded expected number of breakouts plus one, capped at 10, keeping only
picks the model rates at 0.03 or better.
"""

import json
import math
import os
import sys

# Logistic weights fitted on the 12 practice snapshots (logistic regression,
# L2 = 10, features standardized with MU/SD below). Feature order:
#  [log(r7/req), log(r3/req), slope_active, trend3, log(spike_ratio),
#   log(fav_ratio), session/10, log(age), young_flag, log(proj/100k)]
W = [-4.7100843408886846, 0.29464633603316365, 0.2345486997769284,
     0.29465730262090256, -0.6044504662600619, 0.7397052747658759,
     0.49737338614181104, 0.14319656601126143, -0.49429002316146586,
     0.143201407838033, 0.46486670538339936]
MU = [-3.3065202684888853, -3.3242764660941275, 0.01461291928060816,
      0.48426212210219954, 0.02204010785815664, -3.11513043017718,
      1.3898709677419345, 3.5727746340272803, 0.12731182795698925,
      -2.210130804314315]
SD = [1.622700343112375, 1.6312177909510885, 0.07688785121180673,
      3.4909707636986864, 0.6355563686854369, 0.6097376744930639,
      0.7748135717201968, 1.5817431165028097, 0.33332195710135826,
      1.5701419512195716]

GATE_SLOPE = -0.017   # platform drift below this -> empty list
MIN_P = 0.03          # a pick must clear this probability
MAX_PICKS = 10

def _median(values):
    s = sorted(values)
    n = len(s)
    if n == 0:
        return 0.0
    mid = n // 2
    if n % 2:
        return float(s[mid])
    return (s[mid - 1] + s[mid]) / 2.0


def _log_slope(series):
    """Least-squares slope of log(x + 1) against day index."""
    n = len(series)
    if n < 2:
        return 0.0
    ys = [math.log(v + 1.0) for v in series]
    mx = (n - 1) / 2.0
    my = sum(ys) / n
    num = sum((i - mx) * (y - my) for i, y in enumerate(ys))
    den = sum((i - mx) ** 2 for i in range(n))
    return num / den if den else 0.0


def _platform_slope(games):
    """Median daily log-growth of the big (>= 25k visits) games."""
    slopes = []
    for g in games:
        if g.get("visits", 0) < 25000:
            continue
        d = g.get("daily_visits") or []
        if len(d) >= 2:
            slopes.append(_log_slope(d))
    return _median(slopes)


def _project(visits, recent3, slope):
    """Decayed-growth projection of the next 30 days' visits."""
    g = math.exp(max(-0.15, min(0.25, slope)))
    total = 0.0
    rate = recent3
    for t in range(30):
        total += rate
        rate = rate * (1.0 + (g - 1.0) * (0.97 ** t))
    return visits + total

def _features(g):
    """The ten model features for one eligible game."""
    d = [float(v) for v in (g.get("daily_visits") or [])]
    if not d:
        d = [0.0]
    visits = float(g.get("visits", 0))
    age = int(g.get("days_since_release") or 1)
    young = age <= 4
    act = d[-min(age, len(d)):] if age > 0 else d[-1:]
    req = max(1.0, (100000.0 - visits) / 30.0)
    r3 = sum(act[-3:]) / min(3, len(act))
    r7 = sum(act[-7:]) / min(7, len(act))
    if len(act) >= 2 and not young:
        slope_a = _log_slope(act)
    else:
        slope_a = 0.0
    trend3 = 0.0
    if len(act) >= 3 and act[-3] > 0 and not young:
        trend3 = (act[-1] - act[-3]) / act[-3]
    prev_mean = sum(act[:-1]) / max(1, len(act) - 1) if len(act) > 1 else act[0]
    spike_ratio = act[-1] / max(prev_mean, 1.0)
    proj = _project(visits, r3, slope_a)
    fav_ratio = float(g.get("favorites", 0)) / max(1.0, visits)
    return [
        math.log(max(r7 / req, 1e-3)),
        math.log(max(r3 / req, 1e-3)),
        slope_a,
        trend3,
        math.log(max(spike_ratio, 1e-3)),
        math.log(max(fav_ratio, 1e-4)),
        float(g.get("avg_session_min", 0.0)) / 10.0,
        math.log(max(age, 1)),
        1.0 if young else 0.0,
        math.log(max(proj, 1.0) / 100000.0),
    ]


def _probability(feats):
    z = W[0]
    for i, f in enumerate(feats):
        z += W[i + 1] * (f - MU[i]) / SD[i]
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


def rank_snapshot(snap):
    games = snap.get("games") or []
    if _platform_slope(games) < GATE_SLOPE:
        return []
    scored = []
    for g in games:
        if g.get("visits", 0) >= 25000:
            continue
        p = _probability(_features(g))
        scored.append((p, str(g["id"])))
    scored.sort(key=lambda t: (-t[0], t[1]))
    expected = sum(p for p, _ in scored)
    k = int(round(expected)) + 1
    k = max(0, min(MAX_PICKS, k))
    return [gid for p, gid in scored[:k] if p >= MIN_P]

def main(argv):
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    jobs = []  # (input_path, output_path)
    if len(argv) >= 2:
        in_path = argv[1]
        out_path = argv[2] if len(argv) >= 3 else None
        jobs.append((in_path, out_path))
    elif os.path.isdir(input_dir):
        for name in sorted(os.listdir(input_dir)):
            if name.endswith(".in"):
                stem = name[:-3]
                jobs.append((os.path.join(input_dir, name),
                             os.path.join(output_dir, stem + ".out")))
    if not jobs:
        # No mounted input: read the snapshot from stdin, write to stdout.
        snap = json.load(sys.stdin)
        json.dump({"ranked": rank_snapshot(snap)}, sys.stdout)
        sys.stdout.write("\n")
        return 0
    for in_path, out_path in jobs:
        with open(in_path, "r", encoding="utf-8") as fh:
            snap = json.load(fh)
        ranked = rank_snapshot(snap)
        if out_path is None:
            json.dump({"ranked": ranked}, sys.stdout)
            sys.stdout.write("\n")
        else:
            os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as fh:
                json.dump({"ranked": ranked}, fh)
                fh.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

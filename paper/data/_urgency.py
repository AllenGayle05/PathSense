"""Compares the deployed lateral guidance rule against the proximity-weighted
rule in backend/utils/urgency.py, replayed over the cached detection pass.

Two questions are asked of the data:

  1. Does selecting the nearest hazard rather than the most central one change
     what the system spends its output on? The deployed rule spends 40.8 % of its
     output on "pothole detected", the one command that names no action.
  2. Does suppressing distant hazards lengthen command lifetime? Command lifetime
     is the quantity the whole audio argument turns on, so anything that raises it
     is worth more than a faster detector.

Both parameters of the new rule are swept rather than tuned and reported at a
single flattering value.

Output: paper/data/urgency_results.json
"""
import json
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
from backend.utils.urgency import guidance_baseline, guidance_urgency, urgency

CACHE = os.path.join(HERE, "detections_per_frame.json")
OUT = os.path.join(HERE, "urgency_results.json")

ACTIONABLE = {"move left", "move right", "pothole ahead"}
LAMBDAS = [0.0, 0.25, 0.5, 0.75, 1.0]
FLOORS = [0.0, 0.15, 0.25, 0.35, 0.45]

data = json.load(open(CACHE))
frames = data["frames"]
SRC_FPS = data["source_fps"]


def stream_stats(seq, fps=SRC_FPS):
    """Run-length and distribution statistics for a per-frame command stream."""
    n = len(seq)
    switches = sum(1 for a, b in zip(seq, seq[1:]) if a != b)
    runs, cur, k = [], seq[0], 1
    for s in seq[1:]:
        if s == cur:
            k += 1
        else:
            runs.append((cur, k))
            cur, k = s, 1
    runs.append((cur, k))
    lens = [k for _, k in runs]
    dist = {}
    for s in seq:
        dist[s] = dist.get(s, 0) + 1
    return {
        "frames": n,
        "command_switches": switches,
        "switch_rate_per_second": round(switches / (n / fps), 2),
        "distinct_runs": len(runs),
        "mean_run_frames": round(st.mean(lens), 2),
        "median_run_frames": st.median(lens),
        "mean_run_ms": round(st.mean(lens) / fps * 1000.0, 1),
        "median_run_ms": round(st.median(lens) / fps * 1000.0, 1),
        "max_run_frames": max(lens),
        "pct_runs_under_250ms": round(
            100.0 * sum(1 for k in lens if k / fps * 1000.0 < 250) / len(runs), 1),
        "distribution": {k: {"frames": v, "pct": round(100.0 * v / n, 1)}
                         for k, v in sorted(dist.items(), key=lambda kv: -kv[1])},
        "pct_actionable": round(
            100.0 * sum(1 for s in seq if s in ACTIONABLE) / n, 1),
        "pct_uninformative": round(
            100.0 * sum(1 for s in seq if s == "pothole detected") / n, 1),
    }


def run_rule(lam, floor):
    seq, urg = [], []
    for f in frames:
        dets = [dict(d) for d in f["detections"]]
        g, sel, u = guidance_urgency(dets, f["w"], f["h"], lambda_area=lam, floor=floor)
        seq.append(g)
        urg.append(u)
    return seq, urg


# ---- baseline: the deployed rule, verbatim -------------------------------
base_seq = []
for f in frames:
    g, _sel = guidance_baseline([dict(d) for d in f["detections"]], f["w"])
    base_seq.append(g)
baseline = stream_stats(base_seq)

# ---- urgency score distribution over every detection ---------------------
all_u = []
for f in frames:
    for d in f["detections"]:
        all_u.append(urgency(d["box"], f["w"], f["h"]))
u_stats = {
    "n_detections": len(all_u),
    "mean": round(st.mean(all_u), 3), "median": round(st.median(all_u), 3),
    "std": round(st.pstdev(all_u), 3), "min": round(min(all_u), 3),
    "max": round(max(all_u), 3),
    "p25": round(sorted(all_u)[int(0.25 * len(all_u))], 3),
    "p75": round(sorted(all_u)[int(0.75 * len(all_u))], 3),
} if all_u else None

# ---- sweeps ---------------------------------------------------------------
lambda_sweep = {}
for lam in LAMBDAS:
    seq, _ = run_rule(lam, 0.0)
    lambda_sweep["lambda=%.2f" % lam] = stream_stats(seq)

floor_sweep = {}
for fl in FLOORS:
    seq, _ = run_rule(0.5, fl)
    floor_sweep["floor=%.2f" % fl] = stream_stats(seq)

# ---- the configuration carried forward into the governor experiment ------
# Chosen from the sweep below, not tuned for a headline: floor 0.35 is the point
# at which the uninformative share is nearly halved while run length and switch
# rate stay within 3 % of the deployed rule. Higher floors keep improving the
# content but start suppressing real hazards, which is not a trade this system
# gets to make.
sel_lambda, sel_floor = 0.5, 0.35
sel_seq, sel_urg = run_rule(sel_lambda, sel_floor)
selected = stream_stats(sel_seq)

out = {
    "source": {"video": data["video"], "frames": data["n_frames"],
               "source_fps": SRC_FPS, "detections": data["total_detections"]},
    "note": ("The urgency score is an ordinal proximity proxy built from box area "
             "and contact row. It is not metric depth and no depth claim is made. "
             "The evaluation clip carries no ground truth, so these are changes in "
             "what the rule says, not in whether it is correct."),
    "urgency_score_distribution": u_stats,
    "baseline_deployed_rule": baseline,
    "lambda_sweep_floor_0": lambda_sweep,
    "floor_sweep_lambda_0.5": floor_sweep,
    "selected_config": {"lambda_area": sel_lambda, "urgency_floor": sel_floor},
    "selected_rule": selected,
    "delta_vs_baseline": {
        "mean_run_ms": round(selected["mean_run_ms"] - baseline["mean_run_ms"], 1),
        "switch_rate_per_second": round(
            selected["switch_rate_per_second"] - baseline["switch_rate_per_second"], 2),
        "pct_uninformative": round(
            selected["pct_uninformative"] - baseline["pct_uninformative"], 1),
        "pct_actionable": round(
            selected["pct_actionable"] - baseline["pct_actionable"], 1),
    },
}
with open(OUT, "w") as f:
    json.dump(out, f, indent=2)

print("BASELINE (deployed rule)")
print("  mean run %.1f ms | switches/s %.2f | uninformative %.1f%% | actionable %.1f%%" % (
    baseline["mean_run_ms"], baseline["switch_rate_per_second"],
    baseline["pct_uninformative"], baseline["pct_actionable"]))
print("SELECTED (lambda=%.2f floor=%.2f)" % (sel_lambda, sel_floor))
print("  mean run %.1f ms | switches/s %.2f | uninformative %.1f%% | actionable %.1f%%" % (
    selected["mean_run_ms"], selected["switch_rate_per_second"],
    selected["pct_uninformative"], selected["pct_actionable"]))
print("\nfloor sweep (lambda=0.5):")
for k, v in floor_sweep.items():
    print("  %-12s mean_run %7.1f ms  switches/s %5.2f  uninform %5.1f%%  clear %5.1f%%" % (
        k, v["mean_run_ms"], v["switch_rate_per_second"], v["pct_uninformative"],
        v["distribution"].get("path clear", {}).get("pct", 0.0)))
print("\nwrote", OUT)

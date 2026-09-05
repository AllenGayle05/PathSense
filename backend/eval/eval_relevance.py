"""Experiment: does corridor geometry warn better than a radius?

The system has to decide, from a position and a heading, which remembered
hazards are worth an utterance. The simple rule is a radius: warn about
everything within R metres. The rule implemented in `relevance.py` instead
projects each hazard into the walking frame and keeps those inside a corridor
whose width is set by the positional uncertainty, within a bounded time to
encounter.

The distinction only exists if the two rules disagree, so the scenario is built
so that they must. Hazards sit on the road being walked and on a parallel road
25 m away. Both sets are inside any radius large enough to give useful warning
lead time. Only one set is on the path.

Ground truth is defined by the walk itself, not by a label: a hazard is
*relevant* at a moment if the user is going to pass within
`PASS_DISTANCE_M` of it later in this traversal. That definition is the thing a
warning is actually for, and it is checkable by replaying the rest of the walk.

Two costs are scored, because they are not interchangeable for a blind user:

    false warning   an utterance spent on a hazard that will not be
                    encountered. On a channel measured at 2.6 % valid
                    utterances, this is not a cosmetic error -- it displaces a
                    real warning.

    missed warning  a hazard walked into with no warning given.
"""
import argparse
import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pathmemory import relevance
from pathmemory.geo import haversine_m
from simulate import Scenario, WalkSimulator, GpsErrorModel

# A hazard counts as encountered if the walk passes within this distance.
PASS_DISTANCE_M = 2.0


def ground_truth_relevant(sc, along_now, hazard):
    """Will the user pass close to this hazard later in the traversal?"""
    if not hazard["present"]:
        return False
    if hazard["along"] < along_now - 1.0:
        return False                      # already behind
    return abs(hazard["cross"]) <= PASS_DISTANCE_M


def radius_rule(hazard_row, user_lat, user_lon, radius_m):
    d = haversine_m(user_lat, user_lon, hazard_row["lat"], hazard_row["lon"])
    return d <= radius_m


def run_trial(seed, method, radius_m=40.0, horizon_m=80.0):
    """Replay a walk, scoring the warning decision at every step."""
    sc = Scenario(seed=seed)
    rng = random.Random(seed * 31 + 7)
    gps = GpsErrorModel(rng)
    sim = WalkSimulator(sc, rng=rng, gps=gps)

    # Memory is taken as the ground-truth hazard set, localised with the
    # uncertainty a settled record would have. The question here is the warning
    # rule, so association error is deliberately held out of it; that is scored
    # by eval_association.py.
    memory = []
    for h in sc.hazards:
        memory.append({
            "id": h["gt_id"],
            "hazard_type": h["hazard_type"],
            "lat": h["lat"], "lon": h["lon"],
            "pos_var_m2": 9.0,
            "log_odds": 2.2,
            "severity": 0.8,
            "status": "active",
            "visits": 3,
            "observations": 5,
        })

    tp = fp = fn = tn = 0
    lead_times = []

    warned = set()
    for step in sim.walk():
        along = step["along"]
        truth = {h["gt_id"] for h in sc.hazards
                 if ground_truth_relevant(sc, along, h)}

        if method == "corridor":
            ranked, _ = relevance.rank(
                memory, step["lat"], step["lon"], step["heading"],
                step["speed"], step["accuracy"], horizon_m=horizon_m)
            fired = {h["id"] for h, a in ranked}
        else:
            fired = {h["id"] for h in memory
                     if radius_rule(h, step["lat"], step["lon"], radius_m)}

        # Only score the first firing for each hazard: a warning repeated every
        # second is one decision, not two hundred, and the announcement ledger
        # in session.py collapses it on the live path anyway.
        new = fired - warned
        for hid in new:
            gt = next(h for h in sc.hazards if h["gt_id"] == hid)
            if hid in truth:
                tp += 1
                # Lead time: how long before the encounter the warning came.
                dist = max(0.0, gt["along"] - along)
                lead_times.append(dist / max(0.3, step["speed"]))
            else:
                fp += 1
        warned |= new

        for hid in truth - warned:
            pass          # still time to warn; not yet a miss

    # A hazard that was encountered but never warned about is a miss.
    encountered = {h["gt_id"] for h in sc.hazards
                   if h["present"] and abs(h["cross"]) <= PASS_DISTANCE_M}
    fn = len(encountered - warned)
    tn = len([h for h in sc.hazards if h["gt_id"] not in encountered
              and h["gt_id"] not in warned])

    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / max(1, len(encountered))
    f1 = (2 * precision * recall / (precision + recall)
          if precision and recall and (precision + recall) > 0 else 0.0)

    return {
        "true_warnings": tp,
        "false_warnings": fp,
        "missed_hazards": fn,
        "correctly_silent": tn,
        "encountered_hazards": len(encountered),
        "precision": round(precision, 4) if precision is not None else None,
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "mean_lead_time_s": (round(sum(lead_times) / len(lead_times), 2)
                             if lead_times else None),
        "min_lead_time_s": round(min(lead_times), 2) if lead_times else None,
        "utterances_spent": tp + fp,
        "wasted_utterance_fraction": (round(fp / (tp + fp), 4)
                                      if (tp + fp) else None),
    }


def aggregate(rs):
    out = {}
    for k in rs[0]:
        vals = [r[k] for r in rs if r.get(k) is not None]
        if vals and isinstance(vals[0], (int, float)):
            out[k] = round(sum(vals) / len(vals), 4)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--trials", type=int, default=15)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    seeds = list(range(1, args.trials + 1))

    report = {
        "experiment": "context-aware warning relevance: corridor vs radius",
        "data": "SIMULATED walks (backend/eval/simulate.py). The scenario "
                "places hazards on the walked road and on a parallel road 25 m "
                "away, so that a radius rule and a corridor rule must "
                "disagree.",
        "ground_truth": "A hazard is relevant if the traversal passes within "
                        "%.1f m of it." % PASS_DISTANCE_M,
        "trials": args.trials,
        "config": {
            "body_half_width_m": relevance.BODY_HALF_WIDTH_M,
            "sigma_k": relevance.SIGMA_K,
            "max_corridor_m": relevance.MAX_CORRIDOR_M,
            "max_tte_s": relevance.MAX_TTE_S,
            "horizon_m": relevance.DEFAULT_HORIZON_M,
        },
        "methods": {},
    }

    print("corridor rule (Path Memory) ...")
    corridor = aggregate([run_trial(s, "corridor") for s in seeds])
    report["methods"]["corridor"] = corridor
    print("  P=%.3f R=%.3f F1=%.3f  false=%.1f  wasted=%.1f%%  lead=%.1fs"
          % (corridor["precision"], corridor["recall"], corridor["f1"],
             corridor["false_warnings"],
             100 * corridor["wasted_utterance_fraction"],
             corridor["mean_lead_time_s"]))

    print("radius rule, swept ...")
    sweep = {}
    for r in (15.0, 25.0, 40.0, 60.0, 80.0):
        res = aggregate([run_trial(s, "radius", radius_m=r) for s in seeds])
        sweep["radius_%gm" % r] = res
        print("  radius %5.1f m: P=%.3f R=%.3f F1=%.3f  false=%.1f  "
              "wasted=%.1f%%" % (r, res["precision"], res["recall"], res["f1"],
                                 res["false_warnings"],
                                 100 * res["wasted_utterance_fraction"]))
    report["methods"]["radius_sweep"] = sweep

    best_k = max(sweep, key=lambda k: sweep[k]["f1"])
    best = sweep[best_k]
    report["methods"]["radius_best"] = {"radius": best_k, **best}

    report["summary"] = {
        "corridor_precision": corridor["precision"],
        "corridor_recall": corridor["recall"],
        "corridor_f1": corridor["f1"],
        "corridor_false_warnings_per_walk": corridor["false_warnings"],
        "corridor_wasted_utterance_fraction": corridor["wasted_utterance_fraction"],
        "corridor_mean_lead_time_s": corridor["mean_lead_time_s"],
        "best_radius": best_k,
        "best_radius_precision": best["precision"],
        "best_radius_recall": best["recall"],
        "best_radius_f1": best["f1"],
        "best_radius_false_warnings_per_walk": best["false_warnings"],
        "best_radius_wasted_utterance_fraction": best["wasted_utterance_fraction"],
        "false_warnings_avoided_per_walk": round(
            best["false_warnings"] - corridor["false_warnings"], 2),
        "f1_gain": round(corridor["f1"] - best["f1"], 4),
    }

    # The comparison that matters is not F1 at one operating point. It is the
    # trade-off between warning lead time and wasted audio budget, because
    # those are the two quantities a speech-limited walking aid is actually
    # spending. A radius can only buy lead time by growing, and growing it
    # admits every hazard on every neighbouring street.
    tradeoff = [{
        "rule": "corridor (Path Memory)",
        "mean_lead_time_s": corridor["mean_lead_time_s"],
        "wasted_utterance_fraction": corridor["wasted_utterance_fraction"],
        "false_warnings_per_walk": corridor["false_warnings"],
        "precision": corridor["precision"],
    }]
    for k, v in sweep.items():
        tradeoff.append({
            "rule": k,
            "mean_lead_time_s": v["mean_lead_time_s"],
            "wasted_utterance_fraction": v["wasted_utterance_fraction"],
            "false_warnings_per_walk": v["false_warnings"],
            "precision": v["precision"],
        })
    report["lead_time_vs_wasted_budget"] = tradeoff

    # Which radii reach the lead time the corridor achieves, and what they cost.
    matching = [t for t in tradeoff[1:]
                if (t["mean_lead_time_s"] or 0) >= corridor["mean_lead_time_s"]]
    if matching:
        cheapest = min(matching, key=lambda t: t["wasted_utterance_fraction"])
        report["summary"]["radius_matching_corridor_lead_time"] = cheapest["rule"]
        report["summary"]["its_wasted_utterance_fraction"] = \
            cheapest["wasted_utterance_fraction"]
        report["summary"]["waste_multiple_vs_corridor"] = round(
            cheapest["wasted_utterance_fraction"]
            / max(1e-9, corridor["wasted_utterance_fraction"]), 2)
    print(json.dumps(report["summary"], indent=2))

    out = args.out or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "results", "relevance.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print("written: %s" % out)


if __name__ == "__main__":
    main()

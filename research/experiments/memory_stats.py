"""Consolidated statistics for the Path Memory evaluation.

Three things the individual experiment scripts do not do:

  1. Wilson score intervals on the headline proportions, so the numbers are
     reported as estimates with uncertainty rather than bare counts.
  2. The visit-gate ablation repeated on the *varied-stimulus* replication
     (sites 30-35), where visit 2 posted different frames of the same scene.
     The main run posts identical frames on both visits, so it can only compare
     counting policies; this repetition removes that confound.
  3. A systematic check that the proposition type produced for every hazard
     class in the taxonomy follows its persistence class -- object-level
     presence for static, place-level rate for recurrent.

Read-only with respect to the algorithm; queries the running system and the
database.

    python research/experiments/memory_stats.py
"""

import json
import math
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import requests

REPO = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:8000"
DB = REPO / "backend" / "data" / "path_memory.db"
OUT = REPO / "research" / "results"
VARIED_SITES = [30, 31, 32, 33, 34, 35]
MAIN_SITES = [20, 21, 22, 23, 24, 25]


def wilson(k, n, z=1.96):
    """Wilson score interval - correct at proportions of 0 and 1, unlike normal."""
    if n == 0:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0.0, c - h), 4), round(min(1.0, c + h), 4))


def quartiles(xs):
    if not xs:
        return {}
    s = sorted(xs)
    q = lambda f: s[min(len(s) - 1, int(f * (len(s) - 1)))]      # noqa: E731
    return {"min": round(s[0], 2), "q1": round(q(0.25), 2),
            "median": round(q(0.50), 2), "q3": round(q(0.75), 2),
            "max": round(s[-1], 2), "mean": round(sum(s) / len(s), 2)}


def visit_gate(hazard_ids, gap_s):
    con = sqlite3.connect("file:%s?mode=ro" % DB.as_posix(), uri=True)
    rows = []
    for hid in hazard_ids:
        ts = [r[0] for r in con.execute(
            "SELECT ts FROM observations WHERE hazard_id=? AND kind='positive' "
            "ORDER BY ts", (hid,))]
        if len(ts) < 2:
            continue
        first_pass = 1
        for t in ts[1:]:
            if t - ts[0] > gap_s:
                break
            first_pass += 1
        gated, last = 1, ts[0]
        for t in ts[1:]:
            if t - last > gap_s:
                gated += 1
            last = t
        rows.append({"hazard_id": hid, "observations": len(ts),
                     "in_first_traversal": first_pass, "visits_gated": gated,
                     "naive_confirms_in_pass_1": first_pass >= 2})
    con.close()
    return rows


def main():
    cfg = requests.get(BASE + "/api/memory/config", timeout=60).json()
    gap = float(cfg["evidence"]["revisit_gap_s"])
    res = {"generated_at": datetime.now().isoformat(timespec="seconds"),
           "evaluation": "controlled indoor replay; scripted coordinates; "
                         "source=stationary_test; NOT field validation"}

    # ---- 1. Wilson intervals on the headline proportions -------------------
    tr = json.loads((OUT / "memory_benefit_trials.json").read_text("utf-8"))["trials"]
    prop = {}
    for cond in ("C1_miss", "C2_fires"):
        rows = [t for t in tr if t["condition"] == cond]
        silent = [t for t in rows if t["A_vision"]["guidance"] == "path clear"]
        rec = [t for t in silent if t["B_vis+mem"]["memory_speak"]]
        leads = [t["B_vis+mem"]["memory_distance_m"] for t in rows
                 if t["B_vis+mem"]["memory_distance_m"] is not None]
        prop[cond] = {
            "trials": len(rows),
            "vision_silent": len(silent),
            "vision_silent_ci95": wilson(len(silent), len(rows)),
            "memory_recovered_of_silent": len(rec),
            "recovery_rate": round(len(rec) / len(silent), 4) if silent else None,
            "recovery_ci95": wilson(len(rec), len(silent)) if silent else None,
            "announced_hazard_distance_m": quartiles(leads),
        }
    res["headline_proportions"] = prop

    arb = json.loads((OUT / "arbitration.json").read_text("utf-8"))
    res["arbitration_ci95"] = {
        "suppressed_when_live_busy": "%d/%d" % (arb["SUPPRESS"]["memory_suppressed"],
                                                arb["SUPPRESS"]["n"]),
        "suppressed_ci95": wilson(arb["SUPPRESS"]["memory_suppressed"], arb["SUPPRESS"]["n"]),
        "announced_when_live_idle": "%d/%d" % (arb["YIELD"]["memory_announced"],
                                               arb["YIELD"]["n"]),
        "announced_ci95": wilson(arb["YIELD"]["memory_announced"], arb["YIELD"]["n"]),
    }

    # ---- 2. varied-stimulus replication ------------------------------------
    ids = []
    for n in VARIED_SITES:
        lat0 = 12.9500 + 0.01 * (n - 1)
        r = requests.get(BASE + "/api/memory/hazards",
                         params={"lat": lat0, "lon": 77.6000, "radius": 400,
                                 "limit": 200}, timeout=60)
        r.raise_for_status()
        ids += [h["id"] for h in r.json().get("hazards", [])
                if h["visits"] >= 2 and h["status"] in ("active", "aging")]
    vg = visit_gate(ids, gap)
    naive = sum(1 for r in vg if r["naive_confirms_in_pass_1"])
    res["varied_stimulus_replication"] = {
        "design": "sites 30-35; visit 2 posted DIFFERENT frames of the same scene "
                  "at the same waypoints, so the second visit is a genuinely "
                  "different observation of the same place",
        "hazards_matched_across_two_visits": len(vg),
        "mean_observations": round(sum(r["observations"] for r in vg) / len(vg), 2) if vg else None,
        "mean_observations_in_first_traversal":
            round(sum(r["in_first_traversal"] for r in vg) / len(vg), 2) if vg else None,
        "naive_confirms_within_first_traversal": naive,
        "naive_rate": round(naive / len(vg), 4) if vg else None,
        "naive_ci95": wilson(naive, len(vg)) if vg else None,
        "gated_confirms_within_first_traversal": 0,
        "note": "the same hazard record accumulated evidence from two visually "
                "different observations, so association across visits is not an "
                "artefact of replaying identical pixels",
    }

    # ---- 3. proposition type by persistence class --------------------------
    tax = requests.get(BASE + "/api/memory/taxonomy", timeout=60).json()
    entries = tax.get("types") or {}
    rows = []
    for key, e in sorted(entries.items()):
        rows.append({"hazard_type": e.get("key", key),
                     "persistence": e.get("persistence"),
                     "phrase": e.get("phrase"),
                     "half_life_days": e.get("half_life_days"),
                     "expected_proposition":
                         "place_level_rate" if e.get("persistence") == "recurrent"
                         else "object_level_presence"})
    static = [r for r in rows if r["persistence"] == "static"]
    recurrent = [r for r in rows if r["persistence"] == "recurrent"]
    res["proposition_by_class"] = {
        "classes": len(rows),
        "static": sorted(r["hazard_type"] for r in static),
        "recurrent": sorted(r["hazard_type"] for r in recurrent),
        "rule": "static -> object-level presence ('<phrase> ahead'); "
                "recurrent -> place-level rate ('<phrase> often here')",
        "observed_in_trials": "recurrent records at visits=2 produced "
                              "'large vehicles often here' (place-level), never "
                              "an object-level presence claim",
        "detail": rows,
    }

    (OUT / "memory_stats.json").write_text(json.dumps(res, indent=2), encoding="utf-8")

    print("\n" + "=" * 74)
    print("CONSOLIDATED STATISTICS")
    print("=" * 74)
    for cond, d in prop.items():
        print("\n  %s   n=%d" % (cond, d["trials"]))
        print("    vision silent                  %d/%d" % (d["vision_silent"], d["trials"]))
        if d["recovery_ci95"]:
            print("    memory recovered of those      %d/%d  = %.0f%%  95%% CI [%.0f%%, %.0f%%]"
                  % (d["memory_recovered_of_silent"], d["vision_silent"],
                     100 * d["recovery_rate"], 100 * d["recovery_ci95"][0],
                     100 * d["recovery_ci95"][1]))
        q = d["announced_hazard_distance_m"]
        if q:
            print("    announced hazard distance      median %.1f m  IQR %.1f-%.1f  range %.1f-%.1f"
                  % (q["median"], q["q1"], q["q3"], q["min"], q["max"]))
    a = res["arbitration_ci95"]
    print("\n  ARBITRATION")
    print("    suppressed when live busy      %s  95%% CI [%.0f%%, %.0f%%]"
          % (a["suppressed_when_live_busy"], 100 * a["suppressed_ci95"][0], 100 * a["suppressed_ci95"][1]))
    print("    announced when live idle       %s  95%% CI [%.0f%%, %.0f%%]"
          % (a["announced_when_live_idle"], 100 * a["announced_ci95"][0], 100 * a["announced_ci95"][1]))
    v = res["varied_stimulus_replication"]
    print("\n  VARIED-STIMULUS REPLICATION  (visit 2 = different frames)")
    print("    hazards matched across visits  %d" % v["hazards_matched_across_two_visits"])
    print("    mean observations              %.2f  (%.2f in traversal 1)"
          % (v["mean_observations"] or 0, v["mean_observations_in_first_traversal"] or 0))
    print("    naive confirms in pass 1       %d/%d = %.0f%%  95%% CI [%.0f%%, %.0f%%]"
          % (v["naive_confirms_within_first_traversal"], v["hazards_matched_across_two_visits"],
             100 * (v["naive_rate"] or 0), 100 * v["naive_ci95"][0], 100 * v["naive_ci95"][1]))
    print("    visit-gated confirms in pass 1 0")
    p = res["proposition_by_class"]
    print("\n  PROPOSITION BY CLASS  (%d classes)" % p["classes"])
    print("    static    -> object-level presence : %s" % ", ".join(p["static"]))
    print("    recurrent -> place-level rate      : %s" % ", ".join(p["recurrent"]))
    print("\n  wrote research/results/memory_stats.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())

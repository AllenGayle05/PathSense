"""Run the full Path Memory evaluation suite and collect the results.

    python backend/eval/run_all.py                 # offline experiments only
    python backend/eval/run_all.py --base URL      # also the end-to-end test

Each experiment writes its own JSON under backend/eval/results/. This script
runs them in order and prints one consolidated table, so a single command
reproduces every number quoted for Path Memory.

Experiments and what each is measured on:

    tracker        REAL video, REAL inference   duplicate suppression, cost
    association    SIMULATED                    re-identification, robustness
    relevance      SIMULATED                    corridor vs radius, lead/waste
    anticipation   SIMULATED + real tau         warning lead time, deliverability
    end_to_end     REAL server over HTTP        acceptance and regression

The simulated experiments are labelled as such in their own reports. They test
the layers above the detector, where scoring requires ground-truth hazard
positions and repeated traversals that no field data for this project provides.
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")


def run(script, args=()):
    cmd = [sys.executable, os.path.join(HERE, script)] + list(args)
    print("\n" + "=" * 72)
    print("RUN  %s %s" % (script, " ".join(args)))
    print("=" * 72)
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=HERE)
    dt = time.time() - t0
    print("---- %s finished in %.1f s (exit %d)" % (script, dt, proc.returncode))
    return proc.returncode


def load(name):
    path = os.path.join(RESULTS, name)
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", default=None,
                    help="base URL of a running server; enables the "
                         "end-to-end acceptance test")
    ap.add_argument("--trials", type=int, default=10)
    ap.add_argument("--visits", type=int, default=6)
    ap.add_argument("--quick", action="store_true",
                    help="fewer trials, for a fast sanity run")
    args = ap.parse_args()

    trials = 4 if args.quick else args.trials
    visits = 3 if args.quick else args.visits

    os.makedirs(RESULTS, exist_ok=True)
    failures = []

    if run("eval_tracker.py") != 0:
        failures.append("tracker")
    if run("eval_association.py", ["--trials", str(trials),
                                   "--visits", str(visits)]) != 0:
        failures.append("association")
    if run("eval_relevance.py", ["--trials", str(trials + 5)]) != 0:
        failures.append("relevance")
    if run("eval_anticipation.py", ["--trials", str(trials + 10)]) != 0:
        failures.append("anticipation")
    if args.base:
        if run("test_end_to_end.py", ["--base", args.base]) != 0:
            failures.append("end_to_end")

    # ---------------- consolidated report ----------------
    print("\n\n" + "=" * 72)
    print("PATH MEMORY -- CONSOLIDATED RESULTS")
    print("=" * 72)

    trk = load("tracker.json")
    if trk:
        s = trk["summary"]
        print("\nTRACKING  (real video, real inference)")
        print("  frames processed                    %d" % s["frames"])
        print("  raw detections                      %d" % s["raw_detections"])
        print("  observations written to memory      %d" % s["remembered_observations"])
        print("  duplicate suppression               %.2fx" % s["duplicate_suppression_factor"])
        print("  single-frame detections rejected    %d" % s["single_frame_detections_rejected"])
        print("  detection / tracking cost           %.1f ms / %.2f ms per frame"
              % (s["detection_ms_mean"], s["tracking_ms_mean"]))
        print("  end-to-end throughput               %.1f FPS" % s["end_to_end_fps"])

    asc = load("association.json")
    if asc:
        s = asc["summary"]
        print("\nASSOCIATION / RE-IDENTIFICATION  (simulated)")
        print("  B-cubed F1                          %.3f (P %.3f / R %.3f)"
              % (s["pathmemory_bcubed_f1"], s["pathmemory_precision"],
                 s["pathmemory_recall"]))
        print("  duplicate factor                    %.2f records per real hazard"
              % s["pathmemory_duplicate_factor"])
        print("  duplicate reduction vs none         %.1f%%"
              % (100 * s["duplicate_reduction_vs_no_association"]))
        print("  coverage of real hazards            %.0f%%" % (100 * s["coverage"]))
        print("  gain from alignment+consolidation   %+.3f F1"
              % s["bcubed_f1_gain_from_alignment_and_consolidation"])
        print("  vs oracle-tuned fixed radius        %+.3f F1"
              % s["bcubed_f1_gain_over_oracle_radius"])
        print("  vs deployable fixed radius          %+.3f F1 (mean over GNSS conditions)"
              % s["mean_gain_over_deployable_fixed_radius"])
        print("  radius the baseline must be tuned to %s m (varies with GNSS)"
              % s["oracle_radius_required_per_condition_m"])

    rel = load("relevance.json")
    if rel:
        s = rel["summary"]
        print("\nWARNING RELEVANCE  (simulated)")
        print("  corridor precision / recall         %.3f / %.3f"
              % (s["corridor_precision"], s["corridor_recall"]))
        print("  mean warning lead time              %.1f s" % s["corridor_mean_lead_time_s"])
        print("  wasted utterances                   %.1f%%"
              % (100 * s["corridor_wasted_utterance_fraction"]))
        print("  false warnings per walk             %.2f"
              % s["corridor_false_warnings_per_walk"])
        if "waste_multiple_vs_corridor" in s:
            print("  a radius matching that lead time    %s, wasting %.1f%% (%.1fx more)"
                  % (s["radius_matching_corridor_lead_time"],
                     100 * s["its_wasted_utterance_fraction"],
                     s["waste_multiple_vs_corridor"]))

    ant = load("anticipation.json")
    if ant:
        s = ant["summary"]
        print("\nANTICIPATION  (simulated walks, real utterance durations)")
        print("  detection-triggered lead time       %.2f s" % s["detection_mean_lead_s"])
        print("  memory-triggered lead time          %.2f s" % s["memory_mean_lead_s"])
        print("  lead time gain                      %.2f s (%.2fx)"
              % (s["lead_time_gain_s"], s["lead_time_multiple"]))
        print("  hazard coverage                     detection %.1f%% / memory %.1f%%"
              % (s["detection_coverage_pct"], s["memory_coverage_pct"]))
        rows = (ant.get("detection_range_sweep") or {}).get("rows") or []
        if rows:
            print("  deliverability as the camera sees less:")
            print("      range   det.lead   sentence   earcon  |  memory")
            for r in rows:
                print("      %4.1f m  %6.2f s     %5.1f%%   %5.1f%%  |  %5.1f%%"
                      % (r["detection_range_m"], r["detection_mean_lead_s"] or 0,
                         r["detection_deliverable_sentence_pct"] or 0,
                         r["detection_deliverable_earcon_pct"] or 0,
                         r["memory_deliverable_sentence_pct"] or 0))

    e2e = load("end_to_end.json")
    if e2e:
        print("\nEND-TO-END ACCEPTANCE  (real server over HTTP)")
        print("  %d checks, %d passed, %d failed"
              % (e2e["total"], e2e["passed"], e2e["failed"]))
        for c in e2e["checks"]:
            if c["result"] != "PASS":
                print("    FAILED: %s -- %s" % (c["name"], c["detail"]))

    print("\n" + "=" * 72)
    if failures:
        print("EXPERIMENTS THAT FAILED TO RUN: %s" % ", ".join(failures))
        return 1
    print("All experiments completed. Results in %s" % RESULTS)
    return 0


if __name__ == "__main__":
    sys.exit(main())

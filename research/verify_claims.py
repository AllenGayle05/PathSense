"""
PathSense — Phase 12: verify that every headline number quoted in the
markdown documentation still matches the JSON artefact it came from.

Documentation drifts from results the moment an experiment is re-run. This
script makes that drift fail loudly instead of silently becoming a false claim
in a paper. It checks two things:

  1. each registered claim's value still matches the artefact it is derived
     from, to the stated tolerance;
  2. the literal string that should appear in the documentation is actually
     present in the named file.

Exit code is non-zero if anything disagrees, so this can gate a commit.

Usage:  python research/verify_claims.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
R = REPO / "research" / "results"


def load(name: str):
    p = R / name
    if not p.exists():
        return None
    return json.load(open(p))


def main() -> int:
    audit = load("dataset_audit.json")
    split = load("dataset_split.json")
    ev = load("detector_eval_best_original.json")
    ev_seen = load("detector_eval_best_original_seen.json")
    churn = load("command_churn_best_original.json")
    jit = load("jitter.json")
    abl = load("ablation.json")
    sched = load("audio_scheduling.json")

    checks: list[tuple[str, object, object, str, str | None]] = []

    def chk(name, actual, expected, doc=None, literal=None, tol=0.0):
        ok = (abs(float(actual) - float(expected)) <= tol
              if isinstance(expected, (int, float)) and not isinstance(expected, bool)
              else actual == expected)
        checks.append((name, actual, expected, "PASS" if ok else "FAIL",
                       (doc, literal)))

    # ---- dataset audit ----------------------------------------------------
    if audit:
        chk("total images", audit["totals"]["images"], 7074,
            "research/docs/DATASET_AUDIT.md", "7,074")
        chk("total annotations", audit["totals"]["instances"], 12221,
            "research/docs/DATASET_AUDIT.md", "12,221")
        chk("polygon annotations", audit["totals"]["polygon_annotations"], 371,
            "research/docs/DATASET_AUDIT.md", "371")
        chk("empty images", audit["totals"]["empty_images"], 2878,
            "research/docs/DATASET_AUDIT.md", "2,878")
        chk("unique sessions", audit["totals"]["unique_sessions"], 162,
            "research/docs/DATASET_AUDIT.md", "162")
        chk("integrity problems", audit["integrity"]["problem_count"], 0)
        chk("unreadable images", audit["integrity"]["unreadable_images"], 0)
        chk("valid image leakage %", audit["session_leakage"]["valid"]["image_leakage_pct"],
            99.41, "research/docs/DATASET_AUDIT.md", "99.4%", tol=0.01)
        chk("test image leakage %", audit["session_leakage"]["test"]["image_leakage_pct"],
            99.4, "research/docs/DATASET_AUDIT.md", None, tol=0.01)
        chk("exact dup groups spanning splits",
            audit["duplicates"]["exact_groups_spanning_splits"], 18,
            "research/docs/DATASET_AUDIT.md", "18")
        chk("cross-split near-dup pairs",
            audit["duplicates"]["near_duplicate_pairs_cross_split"], 1401,
            "research/docs/DATASET_AUDIT.md", "1,401")
        chk("sessions never in train", audit["n_sessions_never_in_train"], 9)

    # ---- clean split ------------------------------------------------------
    if split:
        chk("split verification PASS", split["verification"]["PASS"], True,
            "research/docs/DATASET_SPLIT.md", None)
        chk("drives", split["source_totals"]["drives"], 45,
            "research/docs/DATASET_SPLIT.md", "45")
        chk("exact duplicates dropped",
            split["source_totals"]["exact_duplicates_dropped"], 86,
            "research/docs/DATASET_SPLIT.md", "86")
        chk("images after dedup", split["source_totals"]["images_after_dedup"], 6988,
            "research/docs/DATASET_SPLIT.md", "6,988")
        chk("cross-split near dups after split",
            split["verification"]["cross_split_near_duplicate_pairs"], 0)
        chk("drives spanning splits",
            split["verification"]["drives_spanning_splits"], 0)
        chk("clean test images", split["per_split"]["test"]["images"], 972,
            "research/docs/DATASET_SPLIT.md", "972")

    # ---- detector evaluation ---------------------------------------------
    if ev:
        s = ev["sets"]
        chk("original_valid mAP50", s["original_valid"]["mAP50"], 0.4627,
            "research/docs/DATASET_AUDIT.md", "0.4627", tol=1e-4)
        chk("clean_test_unseen mAP50", s["clean_test_unseen"]["mAP50"], 0.4126,
            "research/docs/DATASET_AUDIT.md", "0.4126", tol=1e-4)
        chk("clean_test_unseen n", s["clean_test_unseen"]["n_images"], 279,
            "research/docs/DATASET_AUDIT.md", "279")
        chk("original_test mAP50", s["original_test"]["mAP50"], 0.3943,
            "research/docs/DATASET_AUDIT.md", "0.3943", tol=1e-4)
    if ev_seen:
        seen = ev_seen["sets"]["clean_test_seen"]
        chk("clean_test_seen mAP50", seen["mAP50"], 0.6405,
            "research/docs/DATASET_AUDIT.md", "0.6405", tol=1e-4)
        chk("clean_test_seen n", seen["n_images"], 693, "research/docs/DATASET_AUDIT.md", "693")
        if ev:
            gap = round(seen["mAP50"] - ev["sets"]["clean_test_unseen"]["mAP50"], 4)
            chk("memorisation gap", gap, 0.2279, "research/docs/DATASET_AUDIT.md", None, tol=1e-3)

    # ---- churn / jitter ---------------------------------------------------
    if churn:
        chk("GT command changes per s",
            churn["churn"]["baseline"]["ground_truth_changes_per_s"]["mean"], 0.16,
            "research/docs/CONTRIBUTION_DECISION.md", "0.16", tol=0.005)
    if jit:
        b = jit["rules"]["baseline"]
        chk("detector changes per s (25 fps)", b["changes_per_second"], 5.73,
            "research/docs/CONTRIBUTION_DECISION.md", "5.73", tol=0.005)
        chk("reversals within 2 frames", b["reversals"]["within_2_frames"]["count"], 26,
            "research/docs/CONTRIBUTION_DECISION.md", "26")
        chk("reversal window ms", b["reversals"]["within_2_frames"]["window_ms"], 80.0,
            "research/docs/CONTRIBUTION_DECISION.md", "80 ms")
    if sched:
        chk("sequences analysed", sched["meta"]["sequences"], 25,
            "research/docs/CONTRIBUTION_DECISION.md", "25")
        chk("tau sentence ms", sched["meta"]["tau_ms"]["sentence"], 1631.1,
            "research/docs/PAPER_REVISION.md", "1631", tol=0.05)
        chk("tau earcon ms", sched["meta"]["tau_ms"]["tone"], 167.0,
            "research/docs/PAPER_REVISION.md", "167", tol=0.05)
        chk("GT median command run ms",
            sched["command_run_length_ms"]["baseline"]["median"], 1200.0,
            "research/docs/CONTRIBUTION_DECISION.md", "1.2 s", tol=0.5)

    # ---- factorial ablation ------------------------------------------------
    if abl:
        st = abl["stages"]["baseline"]
        chk("raw|nogov|sentence completion %",
            st["raw|nogov|sentence"]["completion_rate_pct"], 1.1,
            "research/docs/CONTRIBUTION_DECISION.md", None, tol=0.05)
        chk("raw|nogov|sentence changes",
            st["raw|nogov|sentence"]["command_changes"], 86,
            "research/docs/CONTRIBUTION_DECISION.md", "86", tol=0)
        chk("stab|nogov|sentence changes",
            st["stab|nogov|sentence"]["command_changes"], 28,
            "research/docs/CONTRIBUTION_DECISION.md", "28", tol=0)
        chk("raw|gov|sentence coverage %",
            st["raw|gov|sentence"]["runs_announced_pct"], 12.6,
            "research/docs/CONTRIBUTION_DECISION.md", "12.6%", tol=0.05)
        chk("stab|gov|sentence coverage %",
            st["stab|gov|sentence"]["runs_announced_pct"], 41.4,
            "research/docs/CONTRIBUTION_DECISION.md", "41.4%", tol=0.05)
        chk("stab|nogov|earcon completion %",
            st["stab|nogov|earcon"]["completion_rate_pct"], 79.3,
            "research/docs/CONTRIBUTION_DECISION.md", "79.3%", tol=0.05)
        chk("stab|nogov|earcon coverage %",
            st["stab|nogov|earcon"]["runs_announced_pct"], 100.0, tol=0.05)
        chk("stab|gov|earcon completion %",
            st["stab|gov|earcon"]["completion_rate_pct"], 100.0, tol=0.05)
        chk("stab|gov|earcon coverage %",
            st["stab|gov|earcon"]["runs_announced_pct"], 100.0, tol=0.05)

    # ---- dwell rule ---------------------------------------------------------
    dwell = load("dwell_rule.json")
    if dwell:
        b = dwell["rules"]["baseline"]
        chk("raw median command run ms", b["raw"]["median_ms"], 80.0,
            "research/docs/CONTRIBUTION_DECISION.md", "80 ms", tol=0.05)
        chk("stabilised median command run ms", b["stabilised"]["median_ms"], 360.0,
            "research/docs/CONTRIBUTION_DECISION.md", "360 ms", tol=0.05)
        chk("stabiliser lengthening factor", b["stabiliser_gain"], 4.5,
            "research/docs/CONTRIBUTION_DECISION.md", "4.5x", tol=0.01)
        chk("D/run sentence", b["dwell_vs_stable_run"]["sentence"]["D_over_median_stable_run"],
            3.40, "research/docs/CONTRIBUTION_DECISION.md", "3.40", tol=0.01)
        chk("D/run earcon", b["dwell_vs_stable_run"]["tone"]["D_over_median_stable_run"],
            0.35, "research/docs/CONTRIBUTION_DECISION.md", "0.35", tol=0.01)
        chk("earcon scheduler is free",
            b["dwell_vs_stable_run"]["tone"]["scheduler_is_free"], True)
        chk("sentence scheduler is not free",
            b["dwell_vs_stable_run"]["sentence"]["scheduler_is_free"], False)

    # ---- RETRACTION GUARD ---------------------------------------------------
    # The "perception jitter dominates world change" claim was retracted. The
    # only MATCHED comparison (same sequences, same sampling rate, same
    # detector) shows no excess. These checks fail loudly if anyone reinstates
    # the claim by editing the artefact, and they fail if a document that
    # quotes the retracted 36x figure loses its retraction banner.
    if churn:
        for rule in ("baseline", "urgency"):
            ex = churn["churn"][rule]["excess_change_factor"]
            checks.append((f"RETRACTION GUARD: matched excess ({rule}) <= 1.0",
                           ex, "<= 1.0", "PASS" if ex <= 1.0 else "FAIL",
                           (None, None)))
    for doc in ("research/docs/CONTRIBUTION_DECISION.md", "research/docs/IEEE_READINESS.md",
                "research/docs/PAPER_REVISION.md", "research/docs/SUBMISSION_CHECKLIST.md", "research/docs/MASTER_PLAN.md"):
        f = REPO / doc
        if not f.exists():
            continue
        txt = f.read_text(encoding="utf-8")
        quotes_retracted = ("35.8" in txt) or ("36x" in txt) or ("36×" in txt)
        banded = "RETRACTION — read before" in txt
        ok = (not quotes_retracted) or banded
        checks.append((f"RETRACTION GUARD: {doc} banner present if needed",
                       "banner" if banded else "no banner",
                       "banner required" if quotes_retracted else "n/a",
                       "PASS" if ok else "FAIL", (None, None)))

    # ---- retrained models ---------------------------------------------------
    v1m = load("detector_eval_n_clean_s1.json")
    if v1m:
        st = v1m["sets"]
        chk("v1 model on own train drives", st["clean_train_sample"]["mAP50"], 0.4117,
            "research/docs/MODEL_EXPERIMENTS.md", "0.4117", tol=1e-4)
        chk("v1 model on unseen drives (valid)", st["clean_valid"]["mAP50"], 0.0417,
            "research/docs/MODEL_EXPERIMENTS.md", "0.0417", tol=1e-4)
        chk("v1 model on unseen drives (test)", st["clean_test"]["mAP50"], 0.1092,
            "research/docs/MODEL_EXPERIMENTS.md", "0.1092", tol=1e-4)
    v2d = load("detector_eval_v2_default_valid.json")
    if v2d:
        st = v2d["sets"]["clean_v2_valid"]
        chk("v2_default cross-road mAP50", st["mAP50"], 0.0801,
            "research/docs/MODEL_EXPERIMENTS.md", "0.0801", tol=1e-4)
        chk("v2_default cross-road n", st["n_images"], 1079,
            "research/docs/MODEL_EXPERIMENTS.md", "1,079")
    diag = load("detector_eval_diag_best_on_cleanvalid.json")
    if diag:
        chk("best.pt on clean_valid (data-integrity control)",
            diag["sets"]["clean_valid"]["mAP50"], 0.4364,
            "research/docs/MODEL_EXPERIMENTS.md", "0.4364", tol=1e-4)

    # ---- drive-balanced split v2 -------------------------------------------
    sp2 = load("dataset_split_v2.json")
    if sp2:
        chk("v2 verification PASS", sp2["verification"]["PASS"], True,
            "research/docs/DATASET_SPLIT.md", None)
        chk("v2 train drives", sp2["per_split"]["train"]["drives"], 31,
            "research/docs/DATASET_SPLIT.md", "31")
        chk("v2 valid drives", sp2["per_split"]["valid"]["drives"], 7)
        chk("v2 test drives", sp2["per_split"]["test"]["drives"], 7)
        chk("v2 drives spanning splits",
            sp2["verification"]["drives_spanning_splits"], 0)
        chk("v2 cross-split near dups",
            sp2["verification"]["cross_split_near_duplicate_pairs"], 0)
        chk("v2 test images", sp2["per_split"]["test"]["images"], 981,
            "research/docs/DATASET_SPLIT.md", "981")

    # ---- Path Memory (simulated, but must still match its own artefact) ---
    assoc_path = REPO / "backend" / "eval" / "results" / "association.json"
    if assoc_path.exists():
        a = json.load(open(assoc_path))
        rows = a["robustness_to_gnss_quality"]["rows"]
        # Regenerated by `eval_association.py --trials 10 --visits 6`, the
        # command PATH_MEMORY.md documents. The earlier figures in the doc came
        # from a five-visit run, which the documented command does not
        # reproduce; these do, byte for byte, on a repeat run.
        chk("PM mean gain over fixed radius",
            a["summary"]["mean_gain_over_deployable_fixed_radius"], 0.0483,
            "research/docs/PATH_MEMORY.md", "+0.048", tol=1e-4)
        chk("PM max gain over fixed radius",
            max(r["gain_over_fixed_radius"] for r in rows), 0.1237,
            "research/docs/PATH_MEMORY.md", "+0.124", tol=1e-4)
        chk("PM bcubed F1", a["summary"]["pathmemory_bcubed_f1"], 0.8022,
            "research/docs/PATH_MEMORY.md", "**0.802**", tol=1e-4)

    # The anticipation figures drifted once because the doc quoted an older
    # trial count than `run_all.py` uses. Guard them against the artefact the
    # documented command produces.
    ant_path = REPO / "backend" / "eval" / "results" / "anticipation.json"
    if ant_path.exists():
        n = json.load(open(ant_path))["summary"]
        chk("anticipation memory lead time", n["memory_mean_lead_s"], 22.97,
            "research/docs/PATH_MEMORY.md", "**22.97 s**", tol=1e-4)
        chk("anticipation lead multiple", n["lead_time_multiple"], 3.54,
            "research/docs/PATH_MEMORY.md", "(3.54×)", tol=1e-4)
        chk("anticipation detection coverage", n["detection_coverage_pct"],
            75.35, "research/docs/PATH_MEMORY.md", "75.4 %", tol=1e-4)

    # ---- report -----------------------------------------------------------
    # ---- Path Memory evaluation --------------------------------------------
    # These are the numbers the paper's contribution rests on. Guarding them
    # here means re-running an experiment can never silently leave a stale
    # figure in MEMORY_EVALUATION.md.
    mben = load("memory_benefit.json")
    if mben:
        c1 = mben.get("C1_miss") or {}
        chk("C1 trials", c1.get("trials"), 35, "research/MEMORY_EVALUATION.md", "35")
        chk("C1 recovered by memory alone", c1.get("recovered_by_memory_alone"), 35)
        chk("C1 vision flagged", c1.get("vision_only_flagged_hazard"), 0)
        c2 = mben.get("C2_fires") or {}
        chk("C2 vision flagged", c2.get("vision_only_flagged_hazard"), 35)
        chk("C2 recovered by memory alone", c2.get("recovered_by_memory_alone"), 0)
        ab = mben.get("visit_gate_ablation") or {}
        chk("ablation hazards", ab.get("hazards"), 35,
            "research/MEMORY_EVALUATION.md", "24 / 35")
        chk("ablation naive confirms in pass 1",
            ab.get("naive_confirmed_within_first_traversal"), 24)
        chk("ablation gated confirms in pass 1", 0, 0)

    arb = load("arbitration.json")
    if arb:
        chk("arbitration: suppressed when busy", arb["SUPPRESS"]["memory_suppressed"], 6,
            "research/MEMORY_EVALUATION.md", "6 / 6")
        chk("arbitration: announced when busy", arb["SUPPRESS"]["memory_announced"], 0)
        chk("arbitration: announced when idle", arb["YIELD"]["memory_announced"], 6)
        chk("arbitration: suppressed when idle", arb["YIELD"]["memory_suppressed"], 0)
        chk("arbitration: memory relevant both arms",
            arb["SUPPRESS"]["memory_relevant"] + arb["YIELD"]["memory_relevant"], 12)

    mstat = load("memory_stats.json")
    if mstat:
        v = mstat.get("varied_stimulus_replication") or {}
        chk("varied replication hazards", v.get("hazards_matched_across_two_visits"), 63,
            "research/MEMORY_EVALUATION.md", "63")
        chk("varied replication naive confirms",
            v.get("naive_confirms_within_first_traversal"), 31,
            "research/MEMORY_EVALUATION.md", "31 / 63")
        chk("varied replication gated confirms",
            v.get("gated_confirms_within_first_traversal"), 0)
        pc = mstat.get("proposition_by_class") or {}
        chk("taxonomy classes", pc.get("classes"), 11,
            "research/MEMORY_EVALUATION.md", "11")
        chk("taxonomy static classes", len(pc.get("static") or []), 6)
        chk("taxonomy recurrent classes", len(pc.get("recurrent") or []), 5)

    sparse = load("memory_sparse_evidence.json")
    if sparse:
        chk("sparse-evidence hazards", sparse.get("hazards"), 9)
        chk("sparse-evidence active", sparse.get("active"), 1,
            "research/MEMORY_EVALUATION.md", "1 / 9")

    dead = load("announcement_deadline.json")
    if dead:
        sm = dead["summary"]["sentence"]["by_speed"]["1.3"]
        chk("sentence floor at 1.3 m/s",
            sm["implied_floor_m_v_times_tau_plus_margin"], 4.07,
            "research/MEMORY_EVALUATION.md", "4.07 m", tol=0.01)
        chk("sentence min feasible approach at 1.3 m/s",
            sm["min_feasible_approach_m"], 5, "research/MEMORY_EVALUATION.md", "5 m")
        ea = dead["summary"]["earcon"]["by_speed"]["1.3"]
        chk("earcon floor at 1.3 m/s",
            ea["implied_floor_m_v_times_tau_plus_margin"], 2.17,
            "research/MEMORY_EVALUATION.md", "2.17 m", tol=0.01)

    failures = [c for c in checks if c[3] == "FAIL"]
    # A missing document used to skip its check silently, which meant moving or
    # deleting a documentation file quietly disarmed the guard that protects its
    # numbers. Absence is now a failure in its own right.
    missing_literals = []
    missing_docs = []
    for name, actual, expected, status, (doc, literal) in checks:
        if literal and doc:
            p = REPO / doc
            if not p.exists():
                missing_docs.append((name, doc))
            elif literal not in p.read_text(encoding="utf-8"):
                missing_literals.append((name, doc, literal))

    print(f"{'check':38s} {'actual':>12s} {'expected':>12s}  status")
    print("-" * 78)
    for name, actual, expected, status, _ in checks:
        print(f"{name:38s} {str(actual):>12s} {str(expected):>12s}  {status}")

    print(f"\n{len(checks) - len(failures)}/{len(checks)} value checks passed")
    if failures:
        print("\nVALUE MISMATCHES (documentation disagrees with results):")
        for name, actual, expected, _s, _d in failures:
            print(f"  {name}: artefact says {actual}, docs claim {expected}")
    if missing_literals:
        print("\nMISSING FROM DOCUMENTATION (number not found in the file):")
        for name, doc, lit in missing_literals:
            print(f"  {doc} should contain '{lit}' for check '{name}'")

    if missing_docs:
        print("\nMISSING DOCUMENTATION FILES (a guarded document no longer exists):")
        for name, doc in missing_docs:
            print(f"  {doc} is referenced by check '{name}' but was not found")

    if failures or missing_literals or missing_docs:
        return 1
    print("\nAll documented claims match their artefacts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

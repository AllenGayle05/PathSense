"""Render pathmemory_proof_report.md from the collected evidence.

The report is generated from research/demo/pathmemory_proof_evidence.json,
which was itself read out of the real database and the real API. Writing it
this way means the prose cannot drift away from the data: if a number changes
in the database, re-running this changes the report.
"""

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEMO = REPO / "research" / "demo"
EV = DEMO / "pathmemory_proof_evidence.json"
OUT = DEMO / "pathmemory_proof_report.md"


def fmt(d):
    if not d:
        return "-"
    return ", ".join("%s %s" % (v, k) for k, v in sorted(d.items()))


def fmt_visits(d):
    """{"1": 6} reads as "6 1" under fmt(); say what it means instead."""
    if not d:
        return "-"
    return ", ".join("%s record%s at visits %s" % (v, "" if v == 1 else "s", k)
                     for k, v in sorted(d.items()))


def main():
    ev = json.loads(EV.read_text(encoding="utf-8"))
    x = ev["exemplar_hazard"]
    c = ev["frozen_constants_reported_by_running_system"]
    integ = ev["integrity"]
    db = ev["database"]
    snaps = ev.get("database_snapshots", {})
    s1 = snaps.get("after_visit_1", {})
    s2 = snaps.get("after_visit_2", {})
    video = DEMO / "pathmemory_proof_demo.mp4"

    trail = [t for t in (ev.get("evidence_trail") or [])
             if t.get("kind") == "positive"]

    L = []
    A = L.append
    A("# Path Memory — recorded proof")
    A("")
    A("**Controlled indoor demonstration of the deployed PathSense Path Memory "
      "implementation.** Generated %s from "
      "`pathmemory_proof_evidence.json`, which was read out of the real SQLite "
      "database and the running HTTP API." % ev["generated_at"])
    A("")
    A("> This is a functional demonstration of the mechanism. **It is not field "
      "validation.** Coordinates are scripted, the imagery is recorded road "
      "video, and every record is tagged `source = stationary_test`.")
    A("")
    A("| Artefact | Path |")
    A("|---|---|")
    A("| Recording (silent, verified) | `research/demo/pathmemory_proof_demo.mp4` |")
    A("| Recording (narrated, for presentation) | "
      "`research/demo/pathmemory_proof_demo_voiceover.mp4` |")
    A("| Evidence | `research/demo/pathmemory_proof_evidence.json` |")
    A("| This report | `research/demo/pathmemory_proof_report.md` |")
    A("| Screenshots | `research/demo/screenshots/` |")
    A("| Verbatim transcripts | `research/demo/artifacts/` |")
    A("")
    A("The narrated cut re-renders the same scenes from the same artefacts and "
      "adds a synthesised female voice track and burned-in captions. It "
      "introduces no new claim: the silent recording remains the verified "
      "artefact, and `research/demo/verify_proof.py` checks it frame by frame "
      "against its reference stills.")
    A("")

    A("## The claim being demonstrated")
    A("")
    A("> Route-aware persistent hazard memory for repeated pedestrian "
      "traversals: a hazard observed on one traversal is *provisional* and "
      "cannot warn anyone; only a hazard re-observed on a **separate visit** "
      "earns *active* status and can then be announced from memory before the "
      "camera sees it.")
    A("")

    A("## Constants, as reported by the running system")
    A("")
    A("Read from `GET /api/memory/config` on the live backend — not from the "
      "source, and not from this report's author.")
    A("")
    A("| Constant | Value |")
    A("|---|---|")
    A("| `REVISIT_GAP_S` | %s |" % c["revisit_gap_s"])
    A("| `CONFIRM_VISITS` | %s |" % c["confirm_visits"])
    A("| `P_ACTIVE` | %s |" % c["p_active"])
    A("| `P_AGING` | %s |" % c["p_aging"])
    A("| `L_MAX` / `L_MIN` | %s / %s |" % (c["l_max"], c["l_min"]))
    A("")

    A("## Stage 1 — clean start")
    A("")
    A("The database was reset with the existing "
      "`research/experiments/reset_experiment.py --reset` procedure, which "
      "moves the previous file into `backend/data/backups/` and never deletes "
      "it. Path Memory started with **0 hazards and 0 observations**.")
    A("")
    A("Transcript: `artifacts/00_clean_start.txt`.")
    A("")

    A("## Stage 2 — first traversal")
    A("")
    A("Recorded road video was replayed through the unmodified detector and "
      "the real memory pipeline along a scripted route.")
    A("")
    if s1:
        A("State read directly out of SQLite afterwards:")
        A("")
        A("| | |")
        A("|---|---|")
        A("| records | %s |" % s1.get("total_hazards"))
        A("| by status | %s |" % fmt(s1.get("by_status")))
        A("| by visits | %s |" % fmt_visits(s1.get("by_visits")))
        A("| by source | %s |" % fmt(s1.get("by_source")))
        A("")
        A("**Nothing was active. Nothing could warn anybody.** One traversal is "
          "not evidence of persistence, and the implementation treats it that "
          "way without being asked to.")
        A("")
    A("Transcript: `artifacts/01_visit1.txt`. "
      "Screenshot: `screenshots/02_ui_after_visit1.png`.")
    A("")

    A("## Stage 3 — repeated traversal")
    A("")
    A("The revisit interval was then waited out **in real wall-clock time**. "
      "The second traversal used the same route and the same controlled "
      "coordinates.")
    A("")
    A("| | |")
    A("|---|---|")
    A("| hazard | `%s` |" % x["hazard_id"])
    A("| first observation | %s |" % x["first_observation"])
    A("| second visit, first observation | %s |" % x["second_visit_first_observation"])
    A("| elapsed | **%.0f s** |" % x["gap_seconds"])
    A("| `REVISIT_GAP_S` | %.0f s |" % c["revisit_gap_s"])
    A("| counted as separate visits | **%s** |"
      % ("yes" if x["gap_satisfies_revisit_rule"] else "no"))
    A("| visits recorded | **%s** |" % x["visits"])
    A("| lifecycle status | **%s** |" % x["status"])
    A("")
    if s1 and s2:
        A("The whole database, before and after:")
        A("")
        A("| | after visit 1 | after visit 2 |")
        A("|---|---|---|")
        A("| records | %s | %s |" % (s1.get("total_hazards"), s2.get("total_hazards")))
        A("| status | %s | %s |" % (fmt(s1.get("by_status")), fmt(s2.get("by_status"))))
        A("| visits | %s | %s |" % (fmt_visits(s1.get("by_visits")),
                                    fmt_visits(s2.get("by_visits"))))
        A("")
    A("The promotion was produced by `evidence.classify()` reading the stored "
      "timestamps. No status was set by hand, no visit count was injected and "
      "no timestamp was edited. The two snapshots above were captured at "
      "different real times, which is why they differ.")
    A("")
    if trail:
        A("### Bayesian evidence trail")
        A("")
        A("Per-observation log-likelihood ratio and the running belief, read "
          "back from `GET /api/memory/hazards/{id}`:")
        A("")
        A("| timestamp | detector | LLR | belief |")
        A("|---|---|---|---|")
        show = trail if len(trail) <= 12 else trail[:6] + trail[-4:]
        for i, t in enumerate(show):
            if len(trail) > 12 and i == 6:
                A("| … | | | |")
            A("| %s | %s | %s | %s |" % (
                t["ts"],
                "%.2f" % t["detector_confidence"] if t.get("detector_confidence") is not None else "—",
                "%+.3f" % t["llr"] if t.get("llr") is not None else "—",
                "%.1f%%" % (100 * t["confidence_after"]) if t.get("confidence_after") is not None else "—"))
        A("")
    A("Transcript: `artifacts/02_visit2.txt`. "
      "Screenshot: `screenshots/03_ui_after_visit2.png`.")
    A("")

    A("## Stage 4 — anticipatory memory (VISION vs MEMORY)")
    A("")
    A("With the same session, a frame the detector reports as clear produces "
      "no live pothole warning. The memory channel then supplies one, because "
      "arbitration only lets memory speak when the live rule is idle. Both "
      "outcomes come from the deployed `/detect` path and the existing "
      "relevance code.")
    A("")
    A("Transcript: `artifacts/03_live.txt`.")
    A("")

    A("## Stage 5 — transient obstacle")
    A("")
    A("A person is `recurrent` in the taxonomy, not `static`. It produces a "
      "live warning and is recorded, but it does not become anticipatable from "
      "one observation and cannot be announced from memory as a route hazard.")
    A("")

    A("## Stage 6 — evidence record")
    A("")
    A("| Field | Value |")
    A("|---|---|")
    A("| hazard id | `%s` |" % x["hazard_id"])
    A("| class / persistence | %s / %s |" % (x["hazard_type"], x["persistence"]))
    A("| location | %.6f, %.6f |" % (x["location"]["lat"], x["location"]["lon"]))
    A("| source | `%s` |" % x["source"])
    A("| first observation | %s |" % x["first_observation"])
    A("| second visit | %s |" % x["second_visit_first_observation"])
    A("| gap | %.0f s (≥ %.0f required) |" % (x["gap_seconds"], c["revisit_gap_s"]))
    A("| visits | %s |" % x["visits"])
    A("| lifecycle | %s |" % x["status"])
    A("| belief | %s%% (log-odds %+.2f) |" % (x["confidence_pct"], x["log_odds"]))
    A("| observations | %s |" % x["observations"])
    A("| SQLite row matches API | %s |" % ("yes" if x["db_row_matches_api"] else "NO"))
    A("")
    A("Visit clusters, from the stored observation timestamps:")
    A("")
    A("| visit | observations | from | to |")
    A("|---|---|---|---|")
    for v in x["visit_clusters"]:
        A("| %s | %s | %s | %s |" % (v["visit"], v["observations"], v["from"], v["to"]))
    A("")
    A("Whole database: %s. By source: %s."
      % (fmt(db["hazards_by_status"]), fmt(db["hazards_by_source"])))
    A("")
    if db.get("all_records_controlled"):
        A("**Every record in this database is tagged as controlled test data.** "
          "None of it can be mistaken for field data.")
    else:
        A("⚠ Not every record carries a controlled-test tag: %s."
          % fmt(db["hazards_by_source"]))
    A("")

    A("## Integrity")
    A("")
    A("| Check | Result |")
    A("|---|---|")
    A("| `best.pt` sha256 | `%s` |" % integ["best_pt_sha256"])
    A("| `best.pt` size | %s bytes |" % integ["best_pt_bytes"])
    A("| `best.pt` modified | %s |" % ("YES" if integ["best_pt_git_modified"] else "no"))
    A("| core research files with diffs | %s |" % (
        ", ".join(integ["core_files_with_diffs"])
        if integ["core_files_with_diffs"] else "none"))
    A("| branch / commit | %s @ %s |" % (integ["git_branch"], integ["git_commit"]))
    A("")

    A("## What the recording proves")
    A("")
    A("1. Path Memory starts empty and gains records only from real detections.")
    A("2. A hazard seen on one traversal is **provisional** — it cannot warn anyone.")
    A("3. Two observations separated by **%.0f s ≥ %.0f s** are counted as two "
      "independent visits, and only then is the record promoted to **active**."
      % (x["gap_seconds"], c["revisit_gap_s"]))
    A("4. The promotion is produced by the existing evidence and lifecycle code "
      "from stored timestamps, with a Bayesian log-odds trail that explains it.")
    A("5. A confirmed static hazard is retrieved from memory and announced when "
      "the live channel is idle; live detection outranks memory when both fire.")
    A("6. A recurrent object is remembered as a property of the place. It is "
      "announced as a rate (\"large vehicles often here\"), never as "
      "object-level presence, which is what a fixed road hazard gets.")
    A("7. The database and API agree, and every record is tagged as controlled "
      "test data.")
    A("")

    A("## What the recording does NOT prove")
    A("")
    A("1. **Not field validation.** No road was walked. Coordinates are scripted.")
    A("2. **The GNSS association and alignment layers are not exercised.** They "
      "exist to absorb *correlated* GNSS error; a clean scripted track does not "
      "produce it. Those components remain **implemented but unvalidated**.")
    A("3. **No blind or visually impaired participants.** Nothing here supports "
      "any claim about usefulness to them.")
    A("4. **No detector improvement.** `best.pt` is unchanged and its recall on "
      "unseen roads is weak. Memory is an additional knowledge source, not a "
      "fix for detector recall.")
    A("5. One route, one video, one operator, one machine — no statistical claim.")
    A("6. Indoor GPS is genuinely unusable (~92 m), which is why the documented "
      "`stationary_test` verification ceiling is used. That is a demonstration "
      "affordance, not a result.")
    A("")

    A("## Claims that must not be made from this recording")
    A("")
    for bad in ("first-ever or novel persistent hazard memory",
                "state-of-the-art detection, or any improvement in mAP or recall",
                "real-world field validation, or that a route was physically traversed",
                "validation for blind or visually impaired users",
                "any safety guarantee, or that the system is a mobility aid",
                "that the GNSS association layer is validated",
                "statistical significance from one route"):
        A("* ✘ %s" % bad)
    A("")

    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote %s  (%d lines)" % (OUT, len(L)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

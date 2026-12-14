"""
PathSense — offline analysis of repeated-traversal recordings.

Consumes the per-frame JSONL files written by backend/utils/traversal_log.py
and produces the system-level evidence for the route-aware persistent hazard
memory experiment.

    python research/experiments/traversal_analysis.py \
        --logs  C:\\DOW\\PathSense_research\\traversals \
        --order pass1,pass2,pass3,pass4,pass5 \
        --ground-truth survey.json \
        --out    research/results/traversal

IMPORTANT PROPERTIES

**Nothing is invented.** Metrics that need surveyed ground truth are computed
only when a --ground-truth file is supplied; otherwise they are reported as
null with a stated reason, never as zero and never estimated.

**Detector metrics are not produced here.** This file reports SYSTEM-level
behaviour only: what the system warned about, when, and from which channel.
Detector precision/recall/mAP live in a separate table and must not be mixed
with these numbers.

**Warning source is read, not inferred.** Each frame records whether the
utterance came from the camera or from memory at the moment the decision was
made, so the split is not reconstructed after the fact.

Ground-truth file format (produced by the survey walk):

    {"hazards": [{"lat": 11.0168, "lon": 76.9558, "type": "pothole",
                  "note": "optional"}, ...]}
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MATCH_RADIUS_M = 15.0   # a warning counts as covering a surveyed hazard within this


def haversine_m(lat1, lon1, lat2, lon2):
    if None in (lat1, lon1, lat2, lon2):
        return float("inf")
    R = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def load_pass(path: Path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return rows


def summarise_pass(rows, gt_hazards):
    """System-level summary of one traversal."""
    n = len(rows)
    vision = sum(1 for r in rows if r.get("warning_source") == "vision")
    memory = sum(1 for r in rows if r.get("warning_source") == "memory")
    suppressed = sum(1 for r in rows if r.get("memory_warning_suppressed"))

    events = [e for r in rows for e in (r.get("events") or [])]
    new_ev = [e for e in events if e.get("outcome") == "NEW"]
    matched_ev = [e for e in events if e.get("outcome") == "MATCHED"]
    promotions = [e for e in events if e.get("promoted")]

    static_new = [e for e in new_ev if e.get("persistence") == "static"]
    recurrent_new = [e for e in new_ev if e.get("persistence") == "recurrent"]
    recurrent_promoted = [e for e in promotions if e.get("persistence") == "recurrent"]
    anticipatable = {e.get("hazard_id") for e in events if e.get("anticipatable")}

    fixes = [r for r in rows if r.get("lat") is not None]
    acc = [r["gps_accuracy_m"] for r in rows if r.get("gps_accuracy_m") is not None]

    out = {
        "frames": n,
        "frames_with_gps": len(fixes),
        "gps_accuracy_m_mean": round(sum(acc) / len(acc), 2) if acc else None,
        "memory_active_frames": sum(1 for r in rows if r.get("memory_active")),

        "warnings_total": vision + memory,
        "warnings_vision": vision,
        "warnings_memory": memory,
        "memory_warnings_suppressed_by_live": suppressed,

        "hazards_created": sum(r.get("hazards_created", 0) for r in rows),
        "hazards_matched": sum(r.get("hazards_matched", 0) for r in rows),
        "negatives_applied": sum(r.get("negatives_applied", 0) for r in rows),

        "lifecycle_events": len(events),
        "events_new": len(new_ev),
        "events_matched": len(matched_ev),
        "promotions_to_active": len(promotions),
        "static_hazards_created": len(static_new),
        "transient_hazards_created": len(recurrent_new),
        "transient_promoted_to_active": len(recurrent_promoted),
        "distinct_anticipatable_hazards": len(anticipatable),
    }

    # --- ground-truth dependent -------------------------------------------
    if gt_hazards:
        warned_positions = [
            (r["lat"], r["lon"]) for r in rows
            if r.get("warning_source") and r.get("lat") is not None
        ]
        covered, lead_d = 0, []
        for h in gt_hazards:
            hits = [(la, lo) for (la, lo) in warned_positions
                    if haversine_m(la, lo, h["lat"], h["lon"]) <= MATCH_RADIUS_M]
            if hits:
                covered += 1
                lead_d.append(max(haversine_m(la, lo, h["lat"], h["lon"])
                                  for la, lo in hits))
        out["gt_hazards"] = len(gt_hazards)
        out["gt_hazards_warned"] = covered
        out["gt_coverage"] = round(covered / len(gt_hazards), 4) if gt_hazards else None
        out["mean_warning_lead_distance_m"] = (
            round(sum(lead_d) / len(lead_d), 2) if lead_d else None)
        far = [(r["lat"], r["lon"]) for r in rows
               if r.get("warning_source") and r.get("lat") is not None
               and all(haversine_m(r["lat"], r["lon"], h["lat"], h["lon"]) > MATCH_RADIUS_M
                       for h in gt_hazards)]
        out["warnings_with_no_surveyed_hazard"] = len(far)
    else:
        out["gt_hazards"] = None
        out["gt_coverage"] = None
        out["mean_warning_lead_distance_m"] = None
        out["warnings_with_no_surveyed_hazard"] = None
        out["ground_truth_note"] = ("no --ground-truth supplied; coverage, lead "
                                    "distance and false-warning rate are not "
                                    "computed rather than estimated")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--logs", required=True, help="directory of *.jsonl traversal logs")
    ap.add_argument("--order", default="", help="comma-separated session ids, in pass order")
    ap.add_argument("--ground-truth", default="", help="surveyed hazards JSON")
    ap.add_argument("--out", default=str(REPO / "research" / "results" / "traversal"))
    args = ap.parse_args()

    log_dir = Path(args.logs)
    if args.order:
        names = [s.strip() for s in args.order.split(",") if s.strip()]
        files = [log_dir / f"{n}.jsonl" for n in names]
    else:
        files = sorted(log_dir.glob("*.jsonl"))
        names = [f.stem for f in files]

    missing = [str(f) for f in files if not f.exists()]
    if missing:
        raise SystemExit("missing log files:\n  " + "\n  ".join(missing))

    gt = []
    if args.ground_truth:
        gt = json.load(open(args.ground_truth, encoding="utf-8")).get("hazards", [])

    per_pass, cumulative_anticipatable = [], set()
    for i, (name, f) in enumerate(zip(names, files), start=1):
        rows = load_pass(f)
        s = summarise_pass(rows, gt)
        s["visit"] = i
        s["session_id"] = name
        for r in rows:
            for e in (r.get("events") or []):
                if e.get("anticipatable"):
                    cumulative_anticipatable.add(e.get("hazard_id"))
        s["cumulative_anticipatable_hazards"] = len(cumulative_anticipatable)
        per_pass.append(s)

    result = {
        "meta": {
            "log_dir": str(log_dir),
            "passes": len(per_pass),
            "ground_truth_hazards": len(gt) if gt else None,
            "match_radius_m": MATCH_RADIUS_M,
            "scope": "SYSTEM-level metrics only. Detector precision/recall/mAP "
                     "are reported separately and must not be merged with these.",
        },
        "per_pass": per_pass,
    }

    out_base = Path(args.out)
    out_base.parent.mkdir(parents=True, exist_ok=True)
    Path(str(out_base) + ".json").write_text(json.dumps(result, indent=2))

    cols = ["visit", "session_id", "frames", "warnings_total", "warnings_vision",
            "warnings_memory", "memory_warnings_suppressed_by_live",
            "events_new", "events_matched", "promotions_to_active",
            "static_hazards_created", "transient_hazards_created",
            "transient_promoted_to_active", "distinct_anticipatable_hazards",
            "cumulative_anticipatable_hazards", "gt_hazards", "gt_coverage",
            "mean_warning_lead_distance_m", "warnings_with_no_surveyed_hazard"]
    with open(str(out_base) + ".csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for row in per_pass:
            w.writerow(row)

    print(f"passes analysed: {len(per_pass)}"
          f"   ground truth: {len(gt) if gt else 'NOT SUPPLIED'}\n")
    hdr = (f"{'visit':>5s} {'frames':>7s} {'warn':>5s} {'vis':>4s} {'mem':>4s} "
           f"{'NEW':>4s} {'MATCH':>6s} {'promo':>6s} {'antic':>6s} {'cum':>4s} {'cover':>7s}")
    print(hdr); print("-" * len(hdr))
    for s in per_pass:
        cov = "n/a" if s.get("gt_coverage") is None else f"{s['gt_coverage']:.3f}"
        print(f"{s['visit']:5d} {s['frames']:7d} {s['warnings_total']:5d} "
              f"{s['warnings_vision']:4d} {s['warnings_memory']:4d} "
              f"{s['events_new']:4d} {s['events_matched']:6d} "
              f"{s['promotions_to_active']:6d} "
              f"{s['distinct_anticipatable_hazards']:6d} "
              f"{s['cumulative_anticipatable_hazards']:4d} {cov:>7s}")
    tp = sum(s["transient_promoted_to_active"] for s in per_pass)
    tc = sum(s["transient_hazards_created"] for s in per_pass)
    print(f"\ntransient hazards created: {tc}   of which promoted to active: {tp}"
          f"   (rejection rate: {1 - tp / tc:.3f})" if tc else
          f"\ntransient hazards created: 0")
    print(f"\nSaved {out_base}.json and {out_base}.csv")


if __name__ == "__main__":
    main()

"""Collect the proof evidence for the recorded Path Memory demonstration.

Read-only. This script queries the real SQLite database and the real HTTP API
of the running backend and writes what it finds. It never writes to the
database, never sets a status, never sets a visit count and never invents a
timestamp. Every number in the output came back from the deployed system.

Usage:
    python research/demo/collect_evidence.py --site 1
"""

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

REPO = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:8000"
DB = REPO / "backend" / "data" / "path_memory.db"
OUT = REPO / "research" / "demo" / "pathmemory_proof_evidence.json"

SITE_LAT, SITE_LON = 12.9500, 77.6000

# The files the conference contribution actually lives in. If any of these
# carries a diff, the demonstration is not evidence about the frozen system.
CORE_FILES = [
    "backend/pathmemory/evidence.py",
    "backend/pathmemory/association.py",
    "backend/pathmemory/alignment.py",
    "backend/pathmemory/taxonomy.py",
    "backend/pathmemory/tracker.py",
    "backend/pathmemory/localise.py",
    "backend/pathmemory/relevance.py",
    "backend/pathmemory/session.py",
]


def iso(ts):
    if ts is None:
        return None
    return datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d %H:%M:%S")


def get(path, **kw):
    r = requests.get(BASE + path, timeout=60, **kw)
    r.raise_for_status()
    return r.json()


def post(path, payload):
    r = requests.post(BASE + path, json=payload, timeout=60)
    r.raise_for_status()
    return r.json()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git(*args):
    try:
        return subprocess.run(["git"] + list(args), cwd=str(REPO),
                              capture_output=True, text=True,
                              timeout=60).stdout.strip()
    except Exception as exc:                      # pragma: no cover
        return "git unavailable: %s" % exc


def split_visits(history, gap_s):
    """Group observations into visits exactly the way the rule reads them.

    This is a *presentation* of the stored timestamps, not a re-derivation of
    the lifecycle. The status in the database was decided by evidence.classify;
    this only shows the audience which observations fell either side of the gap.
    """
    pos = sorted([h for h in history if h.get("kind") == "positive"],
                 key=lambda h: h["ts"])
    visits, cur = [], []
    for h in pos:
        if cur and (h["ts"] - cur[-1]["ts"]) > gap_s:
            visits.append(cur)
            cur = []
        cur.append(h)
    if cur:
        visits.append(cur)
    return visits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", type=int, default=1)
    args = ap.parse_args()
    lat = SITE_LAT + 0.01 * (args.site - 1)
    lon = SITE_LON

    ev = {
        "generated_at": iso(time.time()),
        "demonstration_type": "controlled indoor replay (stationary_test)",
        "is_field_validation": False,
        "disclaimer": (
            "Controlled indoor demonstration of the deployed Path Memory "
            "implementation. Coordinates are scripted; recorded road video "
            "supplies the imagery. This is functional validation of the "
            "mechanism, NOT field validation."),
    }

    # -- the live system's own constants ----------------------------------
    cfg = get("/api/memory/config")
    ev["frozen_constants_reported_by_running_system"] = {
        "revisit_gap_s": cfg["evidence"]["revisit_gap_s"],
        "confirm_visits": cfg["evidence"]["confirm_visits"],
        "p_active": cfg["evidence"]["p_active"],
        "p_aging": cfg["evidence"]["p_aging"],
        "l_max": cfg["evidence"]["l_max"],
        "l_min": cfg["evidence"]["l_min"],
    }
    ev["config_full"] = cfg

    ev["stats"] = get("/api/memory/stats")

    # -- the exemplar hazard ----------------------------------------------
    near = get("/api/memory/hazards",
               params={"lat": lat, "lon": lon, "radius": 300, "limit": 200})
    rows = near.get("hazards") if isinstance(near, dict) else near
    rows = rows or []
    actives = [h for h in rows
               if h.get("status") == "active" and int(h.get("visits") or 0) >= 2]
    actives.sort(key=lambda h: (-(h.get("visits") or 0),
                                -(h.get("confidence") or 0)))
    if not actives:
        print("NO ACTIVE MULTI-VISIT HAZARD AT THIS SITE - nothing to prove yet.")
        print("Run two --seed visits more than %.0f s apart first."
              % cfg["evidence"]["revisit_gap_s"])
        return 2

    hz = actives[0]
    hid = hz["id"]
    detail = get("/api/memory/hazards/%s" % hid, params={"history": 200})
    hazard = detail.get("hazard", detail)
    history = detail.get("history") or []

    gap_s = float(cfg["evidence"]["revisit_gap_s"])
    visits = split_visits(history, gap_s)

    # -- the same row straight out of SQLite, bypassing the API -----------
    con = sqlite3.connect("file:%s?mode=ro" % DB.as_posix(), uri=True)
    con.row_factory = sqlite3.Row
    raw = dict(con.execute(
        "SELECT id, hazard_type, lat, lon, status, visits, observations, "
        "confirmations, log_odds, severity, source, first_seen, last_seen "
        "FROM hazards WHERE id=?", (hid,)).fetchone())
    obs_sources = {r[0]: r[1] for r in con.execute(
        "SELECT source, COUNT(*) FROM observations WHERE hazard_id=? "
        "GROUP BY source", (hid,))}
    db_totals = {r[0]: r[1] for r in con.execute(
        "SELECT status, COUNT(*) FROM hazards GROUP BY status")}
    db_sources = {r[0]: r[1] for r in con.execute(
        "SELECT source, COUNT(*) FROM hazards GROUP BY source")}
    con.close()

    # The rule reads *consecutive* observations: a gap larger than REVISIT_GAP_S
    # is what starts a new visit. So the number that matters is the last
    # observation of visit 1 to the first observation of visit 2 - not the span
    # from the very first observation, which would overstate the gap.
    first_ts = visits[0][0]["ts"] if visits else raw["first_seen"]
    last_of_visit1 = visits[0][-1]["ts"] if visits else raw["first_seen"]
    second_ts = visits[1][0]["ts"] if len(visits) > 1 else raw["last_seen"]

    ev["exemplar_hazard"] = {
        "hazard_id": hid,
        "hazard_type": raw["hazard_type"],
        "location": {"lat": raw["lat"], "lon": raw["lon"]},
        "source": raw["source"],
        "status": raw["status"],
        "visits": raw["visits"],
        "observations": raw["observations"],
        "log_odds": round(float(raw["log_odds"]), 4),
        "confidence": hazard.get("confidence"),
        "confidence_pct": hazard.get("confidence_pct"),
        "persistence": hazard.get("persistence"),
        "severity": round(float(raw["severity"] or 0), 4),
        "first_observation": iso(first_ts),
        "last_observation_of_visit_1": iso(last_of_visit1),
        "second_visit_first_observation": iso(second_ts),
        "gap_seconds": round(float(second_ts) - float(last_of_visit1), 1),
        "gap_definition": ("last observation of visit 1 to first observation of "
                           "visit 2; this is the consecutive-observation gap the "
                           "revisit rule evaluates"),
        "total_span_seconds": round(float(second_ts) - float(first_ts), 1),
        "gap_satisfies_revisit_rule": (float(second_ts) - float(last_of_visit1)) >= gap_s,
        "visit_clusters": [
            {"visit": i + 1,
             "observations": len(v),
             "from": iso(v[0]["ts"]),
             "to": iso(v[-1]["ts"])}
            for i, v in enumerate(visits)
        ],
        "observation_sources": obs_sources,
        "db_row_matches_api": (raw["status"] == hazard.get("status")
                               and raw["visits"] == hazard.get("visits")),
    }

    ev["evidence_trail"] = [
        {"ts": iso(h["ts"]), "kind": h.get("kind"),
         "detector_confidence": h.get("detector_confidence"),
         "llr": h.get("llr"),
         "confidence_after": h.get("confidence_after")}
        for h in sorted(history, key=lambda h: h["ts"])
    ]

    # -- lifecycle events --------------------------------------------------
    events = get("/api/memory/events", params={"limit": 200})
    rows_ev = events.get("events") if isinstance(events, dict) else events
    rows_ev = rows_ev or []
    ev["lifecycle_events_for_exemplar"] = [
        e for e in rows_ev if e.get("hazard_id") == hid]
    ev["lifecycle_event_summary"] = {
        "total_events": len(rows_ev),
        "new": sum(1 for e in rows_ev if e.get("outcome") == "NEW"),
        "matched": sum(1 for e in rows_ev if e.get("outcome") == "MATCHED"),
        "anticipatable": sum(1 for e in rows_ev if e.get("anticipatable")),
        "NOTE": ("/api/memory/events joins each observation to its hazard's "
                 "CURRENT status and visit count (store.recent_events). It is "
                 "a state feed, not a transition log. The provisional->active "
                 "transition is evidenced by the before/after database "
                 "snapshots below, which were captured at different times."),
    }

    # -- the transition, as two snapshots of the real database -------------
    art = REPO / "research" / "demo" / "artifacts"
    for tag, fn in (("after_visit_1", "snapshot_after_visit1.json"),
                    ("after_visit_2", "snapshot_after_visit2.json")):
        p = art / fn
        if p.exists():
            s = json.loads(p.read_text(encoding="utf-8"))
            ev.setdefault("database_snapshots", {})[tag] = {
                k: s[k] for k in ("captured_at", "total_hazards", "by_status",
                                  "by_source", "by_visits") if k in s}

    # -- anticipatory retrieval, camera off --------------------------------
    q = post("/api/memory/query",
             {"lat": raw["lat"], "lon": raw["lon"] - 0.00035,
              "heading": 90.0, "speed": 1.3, "accuracy": 8.0, "radius": 120})
    ev["anticipatory_query_camera_off"] = q

    # -- database-wide provenance -----------------------------------------
    ev["database"] = {
        "path": str(DB),
        "hazards_by_status": db_totals,
        "hazards_by_source": db_sources,
        "all_records_controlled": set(db_sources) <= {"stationary_test",
                                                      "verification"},
    }

    # -- integrity ---------------------------------------------------------
    model = REPO / "backend" / "models" / "best.pt"
    ev["integrity"] = {
        "best_pt_sha256": sha256(model),
        "best_pt_bytes": os.path.getsize(model),
        "best_pt_git_modified": bool(git("status", "--short", str(model))),
        "core_files_with_diffs": [
            f for f in CORE_FILES if git("diff", "--stat", f)],
        "git_commit": git("rev-parse", "--short", "HEAD"),
        "git_branch": git("rev-parse", "--abbrev-ref", "HEAD"),
    }
    ev["integrity"]["core_files_all_unchanged"] = (
        not ev["integrity"]["core_files_with_diffs"])

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(ev, indent=2, default=str), encoding="utf-8")

    x = ev["exemplar_hazard"]
    print("wrote %s" % OUT)
    print("  hazard      %s  %s" % (x["hazard_id"], x["hazard_type"]))
    print("  location    %.6f, %.6f" % (x["location"]["lat"], x["location"]["lon"]))
    print("  source      %s" % x["source"])
    print("  status      %s   visits=%s" % (x["status"], x["visits"]))
    print("  first obs   %s" % x["first_observation"])
    print("  second obs  %s" % x["second_visit_first_observation"])
    print("  gap         %.1f s  (rule satisfied: %s)"
          % (x["gap_seconds"], x["gap_satisfies_revisit_rule"]))
    print("  belief      %s" % x["confidence_pct"])
    print("  db == api   %s" % x["db_row_matches_api"])
    print("  core files unchanged: %s" % ev["integrity"]["core_files_all_unchanged"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

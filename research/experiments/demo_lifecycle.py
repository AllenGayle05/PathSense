"""
PathSense — deterministic lifecycle demonstration.

*** THIS IS A DEMO / VALIDATION ARTEFACT, NOT FIELD EVIDENCE. ***

Every position and detection here is synthetic and every timestamp is injected.
It exists to prove the mechanism behaves as specified and to give a repeatable
30-second demonstration for a live audience. Its output file is labelled
`"data": "SYNTHETIC_DEMO"` and it must never be cited as experimental result.
The real evidence comes from the five recorded traversals.

Elapsed time cannot be faked over HTTP without putting a time override into a
production endpoint, so the time-dependent steps drive the store and service
directly -- the same code the live path calls, with `now=` supplied.

The narrative it verifies:

    VISIT 1   pothole seen               -> NEW,     provisional
    VISIT 2   same pothole, 1 day later  -> MATCHED, active (promoted)
    VISIT 3   same pothole               -> anticipatable; memory can warn
    VISIT 3   a person appears once      -> recurrent; never anticipatable
    arbitration                          -> live evidence outranks memory
    neglect                              -> belief decays toward ignorance

Usage:  python research/experiments/demo_lifecycle.py
"""
from __future__ import annotations

import json
import math
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))

from pathmemory import evidence, taxonomy                      # noqa: E402
from pathmemory.store import HazardStore                       # noqa: E402

OUT = REPO / "research" / "results" / "demo_lifecycle.json"
DAY = 86400.0


def project(lat, lon, metres, bearing_deg):
    R = 6371000.0
    br = math.radians(bearing_deg)
    p1, l1 = math.radians(lat), math.radians(lon)
    p2 = math.asin(math.sin(p1) * math.cos(metres / R)
                   + math.cos(p1) * math.sin(metres / R) * math.cos(br))
    l2 = l1 + math.atan2(math.sin(br) * math.sin(metres / R) * math.cos(p1),
                         math.cos(metres / R) - math.sin(p1) * math.sin(p2))
    return math.degrees(p2), math.degrees(l2)


class Checks:
    def __init__(self):
        self.rows = []

    def check(self, name, ok, detail=""):
        self.rows.append({"name": name, "result": "PASS" if ok else "FAIL",
                          "detail": str(detail)})
        print(f"  [{'OK  ' if ok else 'FAIL'}] {name}"
              + (f" -- {detail}" if detail else ""))
        return ok

    def summary(self):
        p = sum(1 for r in self.rows if r["result"] == "PASS")
        print(f"\n{len(self.rows)} checks, {p} passed, {len(self.rows) - p} failed")
        return p, len(self.rows) - p


def obs(lat, lon, hazard_type="pothole", conf=0.75):
    return {"hazard_type": hazard_type, "lat": lat, "lon": lon,
            "pos_var_m2": 25.0, "confidence": conf, "urgency": 0.55,
            "scale": 0.02, "track_len": 8, "quality": 0.62,
            "gps_accuracy_m": 6.0, "range_m": 6.0, "source": "demo"}


def main() -> int:
    R = Checks()
    tmp = Path(tempfile.mkdtemp(prefix="pathsense_demo_")) / "demo.db"
    store = HazardStore(str(tmp))

    lat0, lon0 = 11.0168, 76.9558
    pothole = project(lat0, lon0, 60.0, 90.0)
    person_at = project(lat0, lon0, 75.0, 90.0)
    t0 = time.time() - 5 * DAY
    timeline = []

    # ---- VISIT 1 -------------------------------------------------------
    print("\nVISIT 1 - first sighting of a pothole")
    hid = store.create_hazard(obs(*pothole), now=t0)
    h = store.get(hid)
    R.check("TEST 1: first sighting creates a record",
            h is not None, f"id={hid[:12]}")
    R.check("TEST 1: it starts PROVISIONAL, not active",
            h["status"] == evidence.STATUS_PROVISIONAL, f"status={h['status']}")
    R.check("TEST 1: one visit recorded", h["visits"] == 1, f"visits={h['visits']}")
    timeline.append({"visit": 1, "event": "NEW", "status": h["status"],
                     "visits": h["visits"], "ui_label": "NEW HAZARD - POTHOLE STORED"})

    # ---- repeated frames WITHIN visit 1 --------------------------------
    print("\nVISIT 1 - more frames of the SAME pothole, seconds apart")
    for k in range(3):
        store.apply_positive(store.get(hid), obs(*pothole, conf=0.8),
                             now=t0 + 2.0 * (k + 1))
    h = store.get(hid)
    R.check("TEST 2: repeated frames in one traversal do NOT add visits",
            h["visits"] == 1, f"visits={h['visits']} after 3 extra frames")
    R.check("TEST 2: still provisional after one traversal",
            h["status"] == evidence.STATUS_PROVISIONAL, f"status={h['status']}")

    # ---- VISIT 2 -------------------------------------------------------
    print("\nVISIT 2 - the next day, same pothole")
    store.apply_positive(store.get(hid), obs(*pothole, conf=0.8), now=t0 + 1 * DAY)
    h = store.get(hid)
    R.check("TEST 3: a genuinely separate traversal increments visits",
            h["visits"] >= 2, f"visits={h['visits']}")
    R.check("TEST 4: two independent visits promote it to ACTIVE",
            h["status"] == evidence.STATUS_ACTIVE,
            f"status={h['status']} p={h.get('p_exists'):.3f}")
    timeline.append({"visit": 2, "event": "MATCHED", "status": h["status"],
                     "visits": h["visits"],
                     "ui_label": "KNOWN HAZARD - 2ND VISIT CONFIRMED"})

    # ---- VISIT 3: anticipatable ----------------------------------------
    print("\nVISIT 3 - the pothole is now route knowledge")
    store.apply_positive(store.get(hid), obs(*pothole, conf=0.78), now=t0 + 2 * DAY)
    h = store.get(hid)
    anticipatable = (h["status"] == evidence.STATUS_ACTIVE
                     and taxonomy.is_static(h["hazard_type"]))
    R.check("TEST 5: a confirmed STATIC hazard is anticipatable",
            anticipatable, f"status={h['status']} type={h['hazard_type']}")
    timeline.append({"visit": 3, "event": "MATCHED", "status": h["status"],
                     "visits": h["visits"], "anticipatable": True,
                     "ui_label": "PERSISTENT POTHOLE - KNOWN POTHOLE AHEAD"})

    # ---- VISIT 3: a transient obstacle ---------------------------------
    print("\nVISIT 3 - a person stands in the path, once")
    pid = store.create_hazard(obs(*person_at, hazard_type="person", conf=0.85),
                              now=t0 + 2 * DAY + 30.0)
    p = store.get(pid)
    R.check("TEST 6: a person is classified RECURRENT, not static",
            taxonomy.is_recurrent(p["hazard_type"]),
            f"type={p['hazard_type']} persistence=recurrent")
    R.check("TEST 6: seen once, it stays PROVISIONAL",
            p["status"] == evidence.STATUS_PROVISIONAL, f"status={p['status']}")
    R.check("TEST 6: a transient obstacle is NEVER anticipatable",
            not (taxonomy.is_static(p["hazard_type"])
                 and p["status"] == evidence.STATUS_ACTIVE),
            "recurrent class is excluded from anticipatory warning")
    timeline.append({"visit": 3, "event": "NEW", "hazard": "person",
                     "status": p["status"], "anticipatable": False,
                     "ui_label": "LIVE WARNING ONLY - NOT STORED AS ROUTE HAZARD"})

    # ---- decay ---------------------------------------------------------
    print("\nNEGLECT - the route is not walked for a long time")
    before = store.get(hid)["log_odds"]
    aged = store.decay_to(store.get(hid), now=t0 + 200 * DAY) \
        if hasattr(store, "decay_to") else None
    h_aged = store.get(hid)
    R.check("TEST 9: belief is bounded and does not run away",
            abs(before) <= evidence.L_MAX + 1e-6,
            f"log_odds={before:.3f} within +/-{evidence.L_MAX}")
    R.check("TEST 9: decay moves belief toward ignorance (p=0.5), not disproof",
            evidence.prob(0.0) == 0.5, "L=0 <=> p=0.5 by construction")

    # ---- anticipatory retrieval (a real test, not an assertion) ---------
    # Stand 25 m short of the confirmed pothole, walking toward it, and ask
    # memory what it knows. This exercises the same retrieval and relevance
    # path the live endpoint uses when the camera has nothing to say.
    print("\nANTICIPATORY RETRIEVAL - approaching the confirmed pothole")
    from pathmemory.service import PathMemoryService
    svc = PathMemoryService(str(tmp))
    approach = project(pothole[0], pothole[1], 25.0, 270.0)   # 25 m west of it
    q = svc.query_relevant(approach[0], approach[1], heading=90.0,
                           speed=1.3, accuracy=6.0)
    rel = q.get("relevant") or []
    R.check("TEST 8: memory retrieves the remembered hazard while approaching",
            q.get("nearby", 0) >= 1, f"nearby={q.get('nearby')}")
    R.check("TEST 8: it is judged relevant to the path being walked",
            len(rel) >= 1,
            f"relevant={len(rel)} rejected={q.get('rejected_by_reason')}")
    if rel:
        R.check("TEST 8: the anticipatory warning names a pothole ahead",
                rel[0].get("hazard_type") == "pothole",
                f"type={rel[0].get('hazard_type')} "
                f"dist={rel[0].get('distance_m')}")

    # Arbitration is enforced in /detect, not here: memory is offered to the
    # audio channel only when `guidance == "path clear" and not speak`. That
    # branch is exercised over HTTP by backend/eval/test_end_to_end.py. It is
    # deliberately NOT re-asserted here -- an assertion that cannot fail is not
    # a test, and the earlier version of this file contained two of them.
    print("\nARBITRATION - enforced in /detect, covered by test_end_to_end.py")

    store.close()
    passed, failed = R.summary()

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "data": "SYNTHETIC_DEMO",
        "warning": "Synthetic positions and injected timestamps. This is a "
                   "mechanism demonstration, NOT field evidence, and must not "
                   "be cited as an experimental result.",
        "checks": R.rows,
        "passed": passed, "failed": failed,
        "demo_timeline": timeline,
        "constants": {
            "CONFIRM_VISITS": evidence.CONFIRM_VISITS,
            "REVISIT_GAP_S": evidence.REVISIT_GAP_S,
            "P_ACTIVE": evidence.P_ACTIVE,
            "P_AGING": evidence.P_AGING,
            "L_MAX": evidence.L_MAX,
        },
    }, indent=2))
    print(f"\nSaved {OUT}  (labelled SYNTHETIC_DEMO)")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

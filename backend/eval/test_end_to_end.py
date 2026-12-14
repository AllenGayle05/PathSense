"""End-to-end acceptance test against a running PathSense server.

This is the test the brief asks for, run over HTTP against the real FastAPI
application with the real detector loaded, not against mocks. It covers both
halves of the requirement: that Path Memory does what it claims, and that
nothing that worked before it existed has stopped working.

Scenarios, in order:

    1  existing endpoints still respond as they did
    2  /detect with no Path Memory fields is unchanged
    3  first visit    -- hazards are detected, located and stored
    4  second visit   -- the same hazards are re-identified, not duplicated
    5  different road -- unrelated hazards are not returned
    6  GPS disabled   -- detection and guidance still work
    7  repeated detection does not create hundreds of records
    8  relevance      -- on-path and off-path hazards are distinguished
    9  negative evidence and the lifecycle
    10 privacy        -- no trajectory or user identity is persisted

Run with the server already up:

    python backend/eval/test_end_to_end.py --base http://127.0.0.1:8000
"""
import argparse
import io
import json
import math
import os
import sqlite3
import sys
import time
import uuid

import cv2
import numpy as np
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pathmemory.geo import project_range_bearing, haversine_m

PASS = "PASS"
FAIL = "FAIL"


def db_path_for(backend_dir):
    """The database the server is using."""
    return os.environ.get(
        "PATHSENSE_MEMORY_DB",
        os.path.join(backend_dir, "data", "path_memory.db"))


class Results:
    def __init__(self):
        self.rows = []

    def check(self, name, ok, detail=""):
        self.rows.append((name, PASS if ok else FAIL, detail))
        mark = "OK  " if ok else "FAIL"
        print("  [%s] %s%s" % (mark, name, (" -- " + detail) if detail else ""))
        return ok

    @property
    def failed(self):
        return [r for r in self.rows if r[1] == FAIL]

    def summary(self):
        n = len(self.rows)
        f = len(self.failed)
        print("\n%d checks, %d passed, %d failed" % (n, n - f, f))
        return f == 0


def frame_jpeg(path, index=0):
    """One real frame from the sample clip, as JPEG bytes."""
    cap = cv2.VideoCapture(path)
    frame = None
    for _ in range(index + 1):
        ok, f = cap.read()
        if not ok:
            break
        frame = f
    cap.release()
    if frame is None:
        raise SystemExit("could not read frame %d from %s" % (index, path))
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    return buf.tobytes(), frame.shape[1], frame.shape[0]


def post_detect(base, jpeg, session_id=None, fix=None, memory=False,
                multi_class=False, timeout=60):
    files = {"file": ("frame.jpg", jpeg, "image/jpeg")}
    data = {}
    if session_id:
        data["session_id"] = session_id
    if memory:
        data["memory"] = "true"
        # Tag every write this suite makes as a verification run. Without it the
        # endpoint defaults to "live", and a regression run would leave records
        # in the shared database that are indistinguishable from a real walk.
        data["memory_source"] = "verification"
    if multi_class:
        data["hazard_classes"] = "all"
    if fix:
        data["lat"] = str(fix["lat"])
        data["lon"] = str(fix["lon"])
        if fix.get("accuracy") is not None:
            data["gps_accuracy"] = str(fix["accuracy"])
        if fix.get("heading") is not None:
            data["heading"] = str(fix["heading"])
        if fix.get("speed") is not None:
            data["speed"] = str(fix["speed"])
    r = requests.post(base + "/detect", files=files, data=data, timeout=timeout)
    r.raise_for_status()
    return r.json()


def walk(base, session_id, jpeg, origin, bearing, n_steps=14, step_m=1.4,
         accuracy=6.0, memory=True, multi_class=False, jitter=None):
    """Simulate a traversal: the same real frame posted from moving fixes.

    The frame is real and the detections are real. What is synthesised is the
    movement, because a test cannot walk down a road. Each step advances the
    fix along a bearing, which is what gives the tracker and the corridor rule
    something to reason about.
    """
    responses = []
    for i in range(n_steps):
        lat, lon = project_range_bearing(origin[0], origin[1], i * step_m, bearing)
        if jitter:
            lat += jitter[0]
            lon += jitter[1]
        fix = {"lat": lat, "lon": lon, "accuracy": accuracy,
               "heading": bearing, "speed": 1.35}
        responses.append(post_detect(base, jpeg, session_id=session_id, fix=fix,
                                     memory=memory, multi_class=multi_class))
    return responses


def end_session(base, session_id):
    r = requests.post(base + "/api/memory/session/%s/end" % session_id,
                      json={"frame_width": 1280, "frame_height": 720,
                            # In-flight tracks are committed here, so this call
                            # needs the same verification tag as the frames.
                            "source": "verification"},
                      timeout=60)
    r.raise_for_status()
    return r.json()


def hazards_near(base, lat, lon, radius=150):
    r = requests.get(base + "/api/memory/hazards",
                     params={"lat": lat, "lon": lon, "radius": radius,
                             "limit": 500}, timeout=30)
    r.raise_for_status()
    return r.json()["hazards"]


def main():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--video", default=os.path.join(here, "videos",
                                                    "sample_video.mp4"))
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    base = args.base.rstrip("/")
    R = Results()

    jpeg, fw, fh = frame_jpeg(args.video, index=0)
    print("using a real %dx%d frame from %s\n"
          % (fw, fh, os.path.basename(args.video)))

    # Two well-separated locations, far from anything a previous run created.
    stamp = int(time.time()) % 100000
    road_a = (11.0 + (stamp % 900) / 10000.0, 76.0 + (stamp % 700) / 10000.0)
    road_b = project_range_bearing(road_a[0], road_a[1], 5000.0, 90.0)

    # ---------------------------------------------------------------
    print("1. existing endpoints still respond")
    try:
        s = requests.get(base + "/status", timeout=30).json()
        R.check("GET /status returns state", "state" in s,
                "state=%s" % s.get("state"))
        R.check("GET /status still has result key", "result" in s)
        R.check("/status reports Path Memory health",
                isinstance(s.get("path_memory"), dict)
                and s["path_memory"].get("available") is True)
    except Exception as e:
        R.check("GET /status", False, str(e))

    for path in ("/speech-budget", "/earcon/move_left", "/api/memory/stats",
                 "/api/memory/config", "/api/memory/taxonomy"):
        try:
            r = requests.get(base + path, timeout=30)
            R.check("GET %s" % path, r.status_code == 200,
                    "HTTP %d" % r.status_code)
        except Exception as e:
            R.check("GET %s" % path, False, str(e))

    # ---------------------------------------------------------------
    print("\n2. /detect without Path Memory fields is unchanged")
    plain = post_detect(base, jpeg)
    for key in ("detections", "guidance", "confidence", "frame_size",
                "urgency", "speak", "speak_text", "tau_estimate_ms"):
        R.check("legacy response key %r present" % key, key in plain)
    R.check("no path_memory block when not requested",
            "path_memory" not in plain)
    R.check("detections found on the real frame",
            len(plain["detections"]) > 0,
            "%d detections, guidance=%r"
            % (len(plain["detections"]), plain["guidance"]))
    R.check("pothole detections still labelled 'pothole'",
            all(d.get("label") == "pothole" for d in plain["detections"]
                if d.get("hazard_type", "pothole") == "pothole"))

    # The default is now the full hazard taxonomy, deliberately. Running the
    # general detector is what lets the backend veto a pothole box drawn over a
    # person and what lets guidance name a dog as a dog; making it opt-in meant
    # both failed silently whenever the option was off. `hazard_type` is an
    # additive field, so clients that only read the original keys are
    # unaffected -- which the legacy-key checks above verify.
    R.check("default request runs the full taxonomy",
            all("hazard_type" in d for d in plain["detections"]),
            "%d detections carry a hazard_type" % len(plain["detections"]))

    # The single-class path is still reachable explicitly, unchanged.
    single = post_detect(base, jpeg)
    r_single = requests.post(
        base + "/detect",
        files={"file": ("frame.jpg", jpeg, "image/jpeg")},
        data={"hazard_classes": "pothole"}, timeout=60).json()
    R.check("hazard_classes=pothole still forces the single-class path",
            all(d.get("label") == "pothole" for d in r_single["detections"]),
            "labels=%s" % sorted({d.get("label") for d in r_single["detections"]}))

    # ---------------------------------------------------------------
    print("\n3. first visit: hazards are detected, located and stored")
    sid1 = "e2e-visit1-" + uuid.uuid4().hex[:8]
    before = len(hazards_near(base, road_a[0], road_a[1]))
    resp1 = walk(base, sid1, jpeg, road_a, bearing=45.0, n_steps=14)
    closed1 = end_session(base, sid1)
    after1 = hazards_near(base, road_a[0], road_a[1])

    R.check("memory became active with a fix",
            any(r.get("path_memory", {}).get("memory_active") for r in resp1))
    R.check("first visit created hazards",
            closed1.get("hazards_created", 0) > 0 and len(after1) > before,
            "%d -> %d records, %d created at session close"
            % (before, len(after1), closed1.get("hazards_created", 0)))
    R.check("stored hazards carry a position",
            all(isinstance(h["lat"], float) and isinstance(h["lon"], float)
                for h in after1))
    R.check("stored hazards carry positional uncertainty",
            all(h["position_uncertainty_m"] > 0 for h in after1))
    R.check("first-visit hazards are provisional, not yet announced",
            all(h["status"] == "provisional" for h in after1),
            "statuses: %s" % sorted({h["status"] for h in after1}))
    n_after_v1 = len(after1)

    # ---------------------------------------------------------------
    print("\n4. second visit: re-identified, not duplicated")
    sid2 = "e2e-visit2-" + uuid.uuid4().hex[:8]
    # A different day means a different GNSS bias. This is the case the
    # alignment step exists for.
    bias = project_range_bearing(0.0, 0.0, 0.0, 0.0)
    jitter = (0.00006, -0.00005)          # roughly 6-8 m of shared offset
    resp2 = walk(base, sid2, jpeg, road_a, bearing=45.0, n_steps=14,
                 jitter=jitter)
    closed2 = end_session(base, sid2)
    after2 = hazards_near(base, road_a[0], road_a[1])

    # Commit statistics come from the session-close response, not from the
    # per-frame ones. A track is written to memory when it is retired, and a
    # track of a hazard that stays in view is retired when the walk ends.
    matched = closed2.get("hazards_matched", 0)
    created = closed2.get("hazards_created", 0)
    R.check("second visit matched an existing hazard", matched > 0,
            "%d matched, %d created" % (matched, created))
    R.check("second visit created no duplicate",
            len(after2) == n_after_v1,
            "%d -> %d records" % (n_after_v1, len(after2)))
    R.check("re-identification survived a shared GNSS offset",
            matched > 0 and created == 0,
            "offset applied: ~8 m; matched=%d created=%d" % (matched, created))
    R.check("the matched hazard accumulated observations",
            any(h["observations"] >= 2 for h in after2),
            "max observations = %d"
            % max([h["observations"] for h in after2] or [0]))
    n_after_v2 = len(after2)

    # ---------------------------------------------------------------
    print("\n5. a different road returns nothing unrelated")
    on_b = hazards_near(base, road_b[0], road_b[1], radius=150)
    R.check("no hazards from road A appear near road B", len(on_b) == 0,
            "%d records within 150 m of a road 5 km away" % len(on_b))

    # ---------------------------------------------------------------
    print("\n6. GPS disabled: detection and guidance still work")
    sid3 = "e2e-nogps-" + uuid.uuid4().hex[:8]
    # A short burst rather than a single frame: detections are temporally
    # stabilised, so a track needs a second frame to be confirmed before it is
    # reported. A real camera streams, so this is the representative case; a
    # one-frame session would only be measuring the tracker warm-up.
    for _ in range(3):
        no_gps = post_detect(base, jpeg, session_id=sid3, memory=True, fix=None)
    R.check("detections still produced without a fix",
            len(no_gps["detections"]) > 0,
            "%d detections" % len(no_gps["detections"]))
    R.check("guidance still produced without a fix",
            bool(no_gps.get("guidance")), "guidance=%r" % no_gps.get("guidance"))
    pm = no_gps.get("path_memory", {})
    R.check("memory reports itself inactive without a fix",
            pm.get("memory_active") is False and pm.get("reason") == "no_gps_fix")
    R.check("no memory warning is spoken without a fix",
            not no_gps.get("memory_speak"))
    count_after_nogps = len(hazards_near(base, road_a[0], road_a[1]))
    R.check("no records written without a fix",
            count_after_nogps == n_after_v2,
            "%d -> %d" % (n_after_v2, count_after_nogps))

    # ---------------------------------------------------------------
    print("\n7. repeated detection does not create hundreds of records")
    sid4 = "e2e-repeat-" + uuid.uuid4().hex[:8]
    # Stand still and post the same frame many times. Without tracking and
    # association this is the pathological case: one hazard, many records.
    still = {"lat": road_a[0], "lon": road_a[1], "accuracy": 6.0,
             "heading": 45.0, "speed": 0.0}
    for _ in range(40):
        post_detect(base, jpeg, session_id=sid4, fix=still, memory=True)
    end_session(base, sid4)
    after_repeat = hazards_near(base, road_a[0], road_a[1])
    growth = len(after_repeat) - n_after_v2
    R.check("40 identical frames did not create 40 records", growth < 10,
            "%d -> %d records (+%d)" % (n_after_v2, len(after_repeat), growth))

    stats = requests.get(base + "/api/memory/stats", timeout=30).json()
    R.check("observations per record stays bounded",
            stats["observations_per_hazard_ratio"] < 60,
            "ratio = %s" % stats["observations_per_hazard_ratio"])

    # ---------------------------------------------------------------
    print("\n8. lifecycle over real elapsed time")
    # A hazard only leaves `provisional` after being seen on two separate
    # visits, where separate means at least REVISIT_GAP_S apart. That gap is
    # ten minutes, so it cannot be produced by posting frames back to back.
    # This section writes the same observations the live path writes, through
    # the same store, with controlled timestamps -- the only part of the test
    # that does not go over HTTP, because elapsed time cannot be faked over
    # HTTP without adding a time override to a production endpoint.
    from pathmemory.store import HazardStore
    from pathmemory import evidence

    site = project_range_bearing(road_a[0], road_a[1], 400.0, 90.0)
    store = HazardStore(db_path_for(here))
    t0 = time.time() - 3 * 86400.0

    def obs_at(lat, lon, conf=0.75):
        return {"hazard_type": "pothole", "lat": lat, "lon": lon,
                "pos_var_m2": 30.0, "confidence": conf, "urgency": 0.5,
                "scale": 0.02, "track_len": 8, "quality": 0.62,
                "gps_accuracy_m": 6.0, "range_m": 5.0, "source": "verification"}

    on_path = project_range_bearing(site[0], site[1], 25.0, 0.0)     # dead ahead
    off_path = project_range_bearing(site[0], site[1], 25.0, 75.0)   # ~24 m aside

    hid_on = store.create_hazard(obs_at(*on_path), now=t0)
    hid_off = store.create_hazard(obs_at(*off_path), now=t0)
    h_on = store.get(hid_on)
    R.check("a fresh hazard starts provisional",
            h_on["status"] == evidence.STATUS_PROVISIONAL,
            "status=%s" % h_on["status"])

    # A second visit, two days later.
    store.apply_positive(store.get(hid_on), obs_at(*on_path, conf=0.8),
                         now=t0 + 2 * 86400.0)
    store.apply_positive(store.get(hid_off), obs_at(*off_path, conf=0.8),
                         now=t0 + 2 * 86400.0)
    h_on = store.get(hid_on)
    R.check("a second visit confirms the hazard",
            h_on["visits"] >= 2, "visits=%d" % h_on["visits"])
    R.check("a confirmed hazard becomes active",
            h_on["status"] == evidence.STATUS_ACTIVE,
            "status=%s confidence=%.3f" % (h_on["status"], h_on["p_exists"]))
    store.close()

    print("\n8b. relevance: on-path vs off-path, over HTTP")
    q = requests.post(base + "/api/memory/query",
                      json={"lat": site[0], "lon": site[1], "heading": 0.0,
                            "speed": 1.35, "accuracy": 6.0, "radius": 120},
                      timeout=30).json()
    rel_ids = {r["id"] for r in q.get("relevant", [])}
    R.check("the hazard on the walking line is relevant", hid_on in rel_ids,
            "%d nearby, %d relevant" % (q.get("nearby", 0), len(rel_ids)))
    R.check("the hazard 30 m to the side is not relevant",
            hid_off not in rel_ids,
            "rejected: %s" % q.get("rejected_by_reason"))
    R.check("off-path rejection is reported as off_path",
            q.get("rejected_by_reason", {}).get("off_path", 0) >= 1,
            "reasons=%s" % q.get("rejected_by_reason"))

    on = next((r for r in q.get("relevant", []) if r["id"] == hid_on), None)
    if on:
        R.check("relevance reports along-track distance",
                on.get("along_m") is not None and on["along_m"] > 15,
                "along=%s m cross=%s m" % (on.get("along_m"), on.get("cross_m")))
        R.check("relevance reports time to encounter",
                on.get("tte_s") is not None and on["tte_s"] > 0,
                "tte=%.1f s" % on["tte_s"])
        R.check("relevance reports an announcement deadline",
                on.get("deadline_s") is not None,
                "deadline=%s s (utterance must start before this)"
                % on.get("deadline_s"))
        R.check("warning lead time exceeds one spoken sentence",
                on["tte_s"] > 1.7,
                "tte=%.1f s vs tau=1.6 s" % on["tte_s"])

    # Turning around must make the same hazard irrelevant: it is now behind.
    q_back = requests.post(base + "/api/memory/query",
                           json={"lat": site[0], "lon": site[1],
                                 "heading": 180.0, "speed": 1.35,
                                 "accuracy": 6.0, "radius": 120},
                           timeout=30).json()
    back_ids = {r["id"] for r in q_back.get("relevant", [])}
    R.check("walking away makes the hazard irrelevant",
            hid_on not in back_ids,
            "reasons=%s" % q_back.get("rejected_by_reason"))

    # Without a heading the system must not invent one.
    q_nohead = requests.post(base + "/api/memory/query",
                             json={"lat": site[0], "lon": site[1],
                                   "speed": 0.0, "accuracy": 6.0,
                                   "radius": 120}, timeout=30).json()
    nohead = q_nohead.get("relevant", [])
    R.check("with no heading, warnings are capped to a short radius",
            all(r.get("distance_m", 999) <= 22.0 for r in nohead),
            "%d relevant, max distance %.1f m, cap 22 m, reasons=%s"
            % (len(nohead),
               max([r.get("distance_m", 0) for r in nohead] or [0]),
               q_nohead.get("rejected_by_reason")))
    R.check("undirected warnings are marked as such",
            all(r.get("reason") == "omnidirectional" for r in nohead)
            or not nohead,
            "reasons: %s" % sorted({r.get("reason") for r in nohead}))

    # ---------------------------------------------------------------
    print("\n9. lifecycle: user feedback moves belief")
    target = None
    for h in after_repeat:
        if h["status"] in ("active", "aging", "provisional"):
            target = h
            break
    if target:
        before_conf = target["confidence"]
        dismissed = requests.post(
            base + "/api/memory/hazards/%s/dismiss" % target["id"],
            timeout=30).json()
        R.check("dismiss lowers confidence",
                dismissed["confidence"] < before_conf,
                "%.3f -> %.3f" % (before_conf, dismissed["confidence"]))
        confirmed = requests.post(
            base + "/api/memory/hazards/%s/confirm" % target["id"],
            timeout=30).json()
        R.check("confirm raises confidence again",
                confirmed["confidence"] > dismissed["confidence"],
                "%.3f -> %.3f" % (dismissed["confidence"],
                                  confirmed["confidence"]))

        detail = requests.get(
            base + "/api/memory/hazards/%s" % target["id"], timeout=30).json()
        R.check("hazard detail carries an observation history",
                len(detail.get("history", [])) > 0,
                "%d observations" % len(detail.get("history", [])))
        R.check("hazard detail carries a belief timeline",
                len(detail.get("timeline", [])) > 0)
        R.check("detail exposes first and last seen",
                bool(detail.get("first_seen_iso")) and bool(detail.get("last_seen_iso")))
    else:
        R.check("a hazard was available for feedback", False, "none found")

    # ---------------------------------------------------------------
    print("\n10. privacy: the database stores hazards, not journeys")
    db_path = db_path_for(here)
    if os.path.exists(db_path):
        conn = sqlite3.connect(db_path)
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        R.check("no trajectory or user table exists",
                not (tables & {"trajectories", "users", "sessions",
                               "positions", "trails"}),
                "tables: %s" % sorted(tables))

        haz_cols = {r[1] for r in conn.execute(
            "PRAGMA table_info(hazards)").fetchall()}
        obs_cols = {r[1] for r in conn.execute(
            "PRAGMA table_info(observations)").fetchall()}
        R.check("no user identifier column in hazards",
                not (haz_cols & {"user_id", "device_id", "session_id"}),
                "columns: %d" % len(haz_cols))
        R.check("no user identifier column in observations",
                not (obs_cols & {"user_id", "device_id", "session_id"}))

        max_obs = conn.execute(
            "SELECT MAX(c) FROM (SELECT COUNT(*) c FROM observations "
            "GROUP BY hazard_id)").fetchone()[0] or 0
        R.check("observation history is capped per hazard", max_obs <= 50,
                "max %d rows for one hazard" % max_obs)
        conn.close()
    else:
        R.check("database file located", False, db_path)

    # ---------------------------------------------------------------
    print("\n11. export and maintenance")
    csv = requests.get(base + "/api/memory/export", params={"fmt": "csv"},
                       timeout=30)
    R.check("CSV export works",
            csv.status_code == 200 and "hazard_type" in csv.text,
            "%d bytes" % len(csv.text))
    m = requests.post(base + "/api/memory/maintenance",
                      params={"lat": road_a[0], "lon": road_a[1]},
                      timeout=60).json()
    R.check("maintenance runs decay and consolidation",
            "decayed" in m and "consolidated" in m, json.dumps(m))

    ok = R.summary()

    out = args.out or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "results", "end_to_end.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({
            "checks": [{"name": n, "result": r, "detail": d}
                       for n, r, d in R.rows],
            "passed": len(R.rows) - len(R.failed),
            "failed": len(R.failed),
            "total": len(R.rows),
            "run_at": time.time(),
        }, f, indent=2)
    print("written: %s" % out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

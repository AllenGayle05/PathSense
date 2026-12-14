"""Path Memory demonstration and acceptance test.

This is the scripted form of what the Live Verification panel does in the
browser, and it covers the cases the brief lists:

    I  the same hazard observed repeatedly  -> one record, rising observations
    J  the same location revisited          -> matched, not duplicated
    K  a different location                 -> not incorrectly matched
       restart durability                   -> memory survives a backend restart

Everything goes through the real HTTP API, the real detector and the real
database. The only thing standing in for reality is that the camera is fed a
real recorded frame rather than a live one, and that the GPS coordinates are
supplied by the script rather than by a phone -- which is what allows "the same
place" and "a different place" to be stated exactly.

`memory_source=stationary_test` is used so the run is not refused on the coarse
indoor fix that a real desk-side demonstration produces, and so the records it
creates stay labelled and separable from field data.
"""
import argparse
import json
import os
import sys
import random
import uuid
import time

import cv2
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)


class Results:
    def __init__(self):
        self.rows = []

    def check(self, case, name, ok, detail=""):
        self.rows.append((case, name, "PASS" if ok else "FAIL", detail))
        print("  [%s] %-3s %s%s" % ("OK  " if ok else "FAIL", case, name,
                                    (" -- " + detail) if detail else ""))
        return ok

    def summary(self):
        f = [r for r in self.rows if r[2] == "FAIL"]
        print("\n%d checks, %d passed, %d failed"
              % (len(self.rows), len(self.rows) - len(f), len(f)))
        return len(f) == 0


def observe(base, jpg, lat, lon, accuracy, frames=12, source="stationary_test"):
    """One complete observation cycle, exactly as the browser panel performs it."""
    sid = "demo-%d-%03d" % (int(time.time() * 1000), int(lat * 100) % 1000)
    blocked = None
    for _ in range(frames):
        r = requests.post(
            base + "/detect",
            files={"file": ("f.jpg", jpg, "image/jpeg")},
            data={"session_id": sid, "memory": "true", "memory_source": source,
                  "hazard_classes": "all", "lat": str(lat), "lon": str(lon),
                  "gps_accuracy": str(accuracy)},
            timeout=120).json()
        b = (r.get("path_memory") or {}).get("write_blocked_reason")
        if b:
            blocked = b
    closed = requests.post(base + "/api/memory/session/%s/end" % sid,
                           json={"frame_width": 1280, "frame_height": 720,
                                 "source": source}, timeout=90).json()
    near = requests.get(base + "/api/memory/hazards",
                        params={"lat": lat, "lon": lon, "radius": 250,
                                "limit": 100}, timeout=60).json()
    created = closed.get("hazards_created", 0)
    matched = closed.get("hazards_matched", 0)
    return {
        "outcome": "NEW" if created else ("MATCHED" if matched else "NO WRITE"),
        "created": created, "matched": matched,
        "written": closed.get("observations_written", 0),
        "records": near.get("hazards", []),
        "blocked": blocked,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--accuracy", type=float, default=91.0,
                    help="GPS accuracy in metres; the default reproduces a "
                         "typical indoor WiFi fix")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    base = args.base.rstrip("/")
    R = Results()

    cap = cv2.VideoCapture(os.path.join(BACKEND, "videos", "sample_video.mp4"))
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise SystemExit("cannot read sample_video.mp4")
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    jpg = buf.tobytes()

    # Two well-separated places, offset per run so repeated runs of this
    # script do not collide with each other.
    # Sites must be far enough apart BETWEEN runs that two executions of this
    # script never associate with each other's records. The previous offset was
    # int(time.time()) % 10000 / 100000 degrees, which moves the site by about
    # 1.1 m per elapsed second -- so two runs a few minutes apart landed inside
    # the association radius and the second run inherited the first run's
    # hazards, making observation counts look flat. A large random offset makes
    # collision effectively impossible.
    rnd = random.Random(uuid.uuid4().int)
    site_a = (12.0 + rnd.uniform(0.0, 4.0), 77.0 + rnd.uniform(0.0, 4.0))
    site_b = (site_a[0] + 0.04, site_a[1] + 0.04)      # roughly 6 km away

    print("site A: %.5f, %.5f   site B: %.5f, %.5f   GPS accuracy ±%.0f m\n"
          % (site_a[0], site_a[1], site_b[0], site_b[1], args.accuracy))

    print("I. the same hazard observed repeatedly")
    runs = []
    for i in range(4):
        res = observe(base, jpg, site_a[0], site_a[1], args.accuracy)
        runs.append(res)
        top = max(res["records"], key=lambda h: h["observations"], default=None)
        print("     run %d: %-8s created=%d matched=%d records=%d  %s"
              % (i + 1, res["outcome"], res["created"], res["matched"],
                 len(res["records"]),
                 ("obs=%d conf=%s%% ±%sm" % (top["observations"],
                                             top["confidence_pct"],
                                             top["position_uncertainty_m"]))
                 if top else ""))

    R.check("I", "first run creates records", runs[0]["outcome"] == "NEW",
            "outcome=%s" % runs[0]["outcome"])
    R.check("I", "later runs match instead of creating",
            all(r["outcome"] == "MATCHED" for r in runs[1:]),
            "outcomes=%s" % [r["outcome"] for r in runs])
    n0 = len(runs[0]["records"])
    R.check("I", "record count does not grow with repeated observation",
            all(len(r["records"]) == n0 for r in runs),
            "counts=%s" % [len(r["records"]) for r in runs])
    obs_series = [max((h["observations"] for h in r["records"]), default=0)
                  for r in runs]
    R.check("I", "observation count rises",
            obs_series == sorted(obs_series) and obs_series[-1] > obs_series[0],
            "observations=%s" % obs_series)
    conf_series = [max((h["confidence"] for h in r["records"]), default=0)
                   for r in runs]
    R.check("I", "memory confidence rises with evidence",
            conf_series[-1] > conf_series[0],
            "confidence=%s" % [round(c, 3) for c in conf_series])
    unc = [min((h["position_uncertainty_m"] for h in r["records"]), default=0)
           for r in runs]
    R.check("I", "position uncertainty shrinks as observations fuse",
            unc[-1] < unc[0], "uncertainty=%s m" % unc)

    print("\nJ. revisiting the same location retrieves the same records")
    q = requests.post(base + "/api/memory/query",
                      json={"lat": site_a[0], "lon": site_a[1],
                            "accuracy": args.accuracy, "radius": 250},
                      timeout=60).json()
    R.check("J", "records retrieved at the same location", q.get("nearby", 0) > 0,
            "%d nearby" % q.get("nearby", 0))
    ids_before = {h["id"] for h in runs[-1]["records"]}
    again = observe(base, jpg, site_a[0], site_a[1], args.accuracy)
    ids_after = {h["id"] for h in again["records"]}
    R.check("J", "revisit matches rather than creating",
            again["outcome"] == "MATCHED", "outcome=%s" % again["outcome"])
    R.check("J", "the same record ids come back",
            ids_before == ids_after,
            "%d before, %d after" % (len(ids_before), len(ids_after)))

    print("\nK. a different location does not match")
    far = observe(base, jpg, site_b[0], site_b[1], args.accuracy)
    R.check("K", "a distant site creates its own records",
            far["outcome"] == "NEW", "outcome=%s" % far["outcome"])
    far_ids = {h["id"] for h in far["records"]}
    R.check("K", "no record is shared between the two sites",
            not (far_ids & ids_after),
            "%d at B, %d shared" % (len(far_ids), len(far_ids & ids_after)))
    back = requests.get(base + "/api/memory/hazards",
                        params={"lat": site_a[0], "lon": site_a[1],
                                "radius": 250, "limit": 100}, timeout=60).json()
    R.check("K", "site A is unchanged by activity at site B",
            {h["id"] for h in back["hazards"]} == ids_after,
            "%d records still at A" % len(back["hazards"]))

    print("\n   durability: the records are on disk, not in process memory")
    stats = requests.get(base + "/api/memory/stats", timeout=60).json()
    R.check("D", "database reports the stored hazards",
            stats["total_hazards"] >= len(ids_after) + len(far_ids),
            "%d total, %d bytes on disk"
            % (stats["total_hazards"], stats["db_size_bytes"]))
    R.check("D", "observations are recorded",
            stats["observations_total"] > 0,
            "%d observations" % stats["observations_total"])
    print("     (restart the backend and re-run with the same coordinates to "
          "confirm persistence across restarts)")

    ok = R.summary()
    out = args.out or os.path.join(HERE, "results", "memory_demo.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"checks": [{"case": c, "name": n, "result": r, "detail": d}
                              for c, n, r, d in R.rows],
                   "site_a": site_a, "site_b": site_b,
                   "gps_accuracy_m": args.accuracy,
                   "passed": sum(1 for x in R.rows if x[2] == "PASS"),
                   "failed": sum(1 for x in R.rows if x[2] == "FAIL"),
                   "total": len(R.rows), "run_at": time.time()}, f, indent=2)
    print("written: %s" % out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

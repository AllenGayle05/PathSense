"""Does live detection actually suppress the memory channel?

The paired experiment in `memory_benefit.py` could not answer this. There, memory
announced on the first frame of every approach -- retrieval needs only a GPS fix,
while vision needs MIN_TRACK_LEN_FOR_MEMORY frames to confirm a track -- so at
the moment memory spoke the live channel genuinely had nothing to say, and the
suppression branch was never reached.

Isolating the rule needs the live channel to be *already* busy at the instant the
memory channel first becomes eligible. That is done here by warming the tracker
up with `memory=false`, so no memory session exists and no memory ledger is
charged, and only then enabling memory at the same standing position:

    phase 1   WARMUP frames, memory=false   -> vision settles, memory untouched
    phase 2   DECIDE frames, memory=true    -> memory is fresh; is it allowed?

The two arms differ only in what the camera sees; the walker never moves.

    arm SUPPRESS   pothole imagery  -> live channel busy  -> expect suppression
    arm YIELD      clear imagery    -> live channel idle  -> expect announcement

An earlier version warmed up 42 m from the hazard and walked in. That failed for
a reason worth recording: the memory channel was already relevant at 42 m and
announced there, which consumed MEMORY_ALERT_MIN_GAP_S and the per-hazard
cooldown, so by the decision point no warning was available and neither branch
could be observed.

    python research/experiments/arbitration.py
"""

import json
import math
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import requests

REPO = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:8000"
VIDEO = REPO / "backend" / "videos" / "sample_video.mp4"
OUT = REPO / "research" / "results"
SOURCE = "stationary_test"

STAND_M = 28.0      # inside retrieval range for a confirmed hazard
WARMUP = 8          # frames with memory OFF, to settle the tracker
DECIDE = 4          # frames with memory ON
SITES = {20: 90.0, 21: 45.0, 22: 135.0, 23: 0.0, 24: 270.0, 25: 180.0}
POTHOLE_FRAME = 42
CLEAR_FRAME = 310   # verified: guidance 'path clear', 0 detections
GPS_ACC, SPEED = 8.0, 1.3


def m_to_deg_lat(m):
    return m / 111_320.0


def m_to_deg_lon(m, lat):
    return m / (111_320.0 * math.cos(math.radians(lat)))


def offset(lat, lon, heading_deg, metres):
    th = math.radians(heading_deg)
    return (lat + m_to_deg_lat(metres * math.cos(th)),
            lon + m_to_deg_lon(metres * math.sin(th), lat))


def load(idxs):
    cap = cv2.VideoCapture(str(VIDEO))
    want, out, i = set(idxs), {}, 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if i in want:
            out[i] = cv2.imencode(".jpg", fr,
                                  [int(cv2.IMWRITE_JPEG_QUALITY), 88])[1].tobytes()
        i += 1
    cap.release()
    return out


def post(sid, img, lat, lon, heading, memory):
    data = {"session_id": sid, "hazard_classes": "pothole",
            "lat": "%.7f" % lat, "lon": "%.7f" % lon,
            "gps_accuracy": str(GPS_ACC), "heading": str(heading),
            "speed": str(SPEED), "memory": "true" if memory else "false"}
    if memory:
        data["memory_source"] = SOURCE
    r = requests.post(BASE + "/detect",
                      files={"file": ("f.jpg", img, "image/jpeg")},
                      data=data, timeout=180)
    r.raise_for_status()
    return r.json()


def end_session(sid):
    requests.post("%s/api/memory/session/%s/end" % (BASE, sid),
                  json={"frame_width": 1280, "frame_height": 720,
                        "source": SOURCE}, timeout=120)


def confirmed():
    out = []
    for n, head in SITES.items():
        lat0 = 12.9500 + 0.01 * (n - 1)
        r = requests.get(BASE + "/api/memory/hazards",
                         params={"lat": lat0, "lon": 77.6000, "radius": 400,
                                 "limit": 200}, timeout=60)
        r.raise_for_status()
        best = [h for h in r.json().get("hazards", [])
                if h["status"] == "active" and h["visits"] >= 2]
        best.sort(key=lambda h: -(h.get("confidence") or 0))
        if best:
            out.append({"site": n, "heading": head, **best[0]})
    return out


def run_arm(h, img, arm):
    head, back = h["heading"], (h["heading"] + 180.0) % 360.0
    lat, lon = offset(h["lat"], h["lon"], back, STAND_M)
    sid = "arb-%s-%d-%d" % (arm, h["site"], int(time.time() * 1000))

    warm = None
    for _ in range(WARMUP):
        warm = post(sid, img, lat, lon, head, memory=False)

    seq = [post(sid, img, lat, lon, head, memory=True) for _ in range(DECIDE)]
    end_session(sid)

    spoke = [r for r in seq if r.get("memory_speak")]
    sup = next((r.get("memory_warning_suppressed") for r in seq
                if r.get("memory_warning_suppressed")), None)
    first = seq[0]
    mem0 = first.get("path_memory") or {}
    return {
        "arm": arm, "site": h["site"], "hazard_id": h["id"],
        "guidance_after_warmup": warm.get("guidance"),
        "live_channel_busy": warm.get("guidance") not in (None, "path clear"),
        "guidance_at_decision": first.get("guidance"),
        "relevant_at_decision": len(mem0.get("relevant") or []),
        "memory_announced": bool(spoke),
        "memory_text": spoke[0].get("memory_speak_text") if spoke else None,
        "memory_suppressed": bool(sup),
        "suppressed_text": (sup or {}).get("text"),
        "suppressed_distance_m": (sup or {}).get("distance_m"),
    }


def main():
    imgs = load([POTHOLE_FRAME, CLEAR_FRAME])
    haz = confirmed()
    if not haz:
        print("no confirmed hazards; run memory_benefit --learn first")
        return 2
    print("\nARBITRATION  (%s)   %d hazards, one per site"
          % (datetime.now().strftime("%H:%M:%S"), len(haz)))
    print("  standing %.0f m before the hazard; %d warm-up frames with memory OFF, "
          "then %d with memory ON\n" % (STAND_M, WARMUP, DECIDE))
    print("  %-5s %-9s %-15s %-15s %-5s %-11s %s"
          % ("site", "arm", "after warmup", "at decision", "rel", "mem spoke", "suppressed"))

    rows = []
    for h in haz:
        for arm, img in (("SUPPRESS", imgs[POTHOLE_FRAME]),
                         ("YIELD", imgs[CLEAR_FRAME])):
            r = run_arm(h, img, arm)
            rows.append(r)
            print("  %-5d %-9s %-15r %-15r %-5d %-11s %s"
                  % (r["site"], r["arm"], r["guidance_after_warmup"],
                     r["guidance_at_decision"], r["relevant_at_decision"],
                     r["memory_announced"], r["memory_suppressed"]))

    def agg(name):
        a = [r for r in rows if r["arm"] == name]
        return {"n": len(a),
                "live_channel_busy": sum(1 for r in a if r["live_channel_busy"]),
                "memory_relevant": sum(1 for r in a if r["relevant_at_decision"] > 0),
                "memory_announced": sum(1 for r in a if r["memory_announced"]),
                "memory_suppressed": sum(1 for r in a if r["memory_suppressed"])}

    res = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "evaluation": "controlled indoor replay; scripted coordinates; "
                      "source=stationary_test; NOT field validation",
        "design": {"stand_m": STAND_M, "warmup_frames_memory_off": WARMUP,
                   "decide_frames_memory_on": DECIDE,
                   "note": "arms differ only in imagery; the walker does not move"},
        "SUPPRESS": agg("SUPPRESS"), "YIELD": agg("YIELD"), "rows": rows,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "arbitration.json").write_text(json.dumps(res, indent=2), encoding="utf-8")

    print("\n  %-9s %-4s %-11s %-17s %-12s %s"
          % ("arm", "n", "live busy", "memory relevant", "mem spoke", "suppressed"))
    for k in ("SUPPRESS", "YIELD"):
        a = res[k]
        print("  %-9s %-4d %-11d %-17d %-12d %d"
              % (k, a["n"], a["live_channel_busy"], a["memory_relevant"],
                 a["memory_announced"], a["memory_suppressed"]))
    print("\n  wrote research/results/arbitration.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())

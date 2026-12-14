"""
PathSense — conference presenter for Path Memory.

WHAT THIS IS
------------
A presentation layer over the existing system. It calls only the public HTTP
endpoints the browser already uses, and it changes nothing about how Path
Memory works. Every state it displays was produced by the real algorithm:

    real road video  ->  real detector (best.pt, unmodified)
                     ->  real tracker
                     ->  real association + Bayesian evidence
                     ->  real SQLite database

WHAT IT DOES NOT DO
-------------------
It does not write to the database directly, set `visits`, inject an `active`
status, fabricate a warning, or shorten the revisit interval. A hazard becomes
`active` here for exactly one reason: it was observed on two visits more than
REVISIT_GAP_S apart, and `evidence.classify()` decided it had earned it. If the
gap is too short, nothing is promoted and the script says so.

WHAT IS CONTROLLED RATHER THAN REAL
-----------------------------------
The coordinates. Indoors there is no usable satellite fix (measured at 92 m,
against a 35 m write ceiling), so the route is supplied as scripted lat/lon --
which `/detect` already accepts as form fields. Frames, detections, tracking,
evidence, lifecycle and timestamps are all real.

Every record written here carries `source="stationary_test"`, so controlled
records can always be separated from field data. **This is a functional
demonstration, not field validation.**

USAGE
-----
    # ~20 minutes before the talk, hands-off:
    python research/experiments/demo_presenter.py --seed --auto

    # or run the two visits yourself, >10 minutes apart:
    python research/experiments/demo_presenter.py --seed
    ...wait...
    python research/experiments/demo_presenter.py --seed

    # in front of the panel:
    python research/experiments/demo_presenter.py --live

    # check what is in the database at any time:
    python research/experiments/demo_presenter.py --status
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import cv2
import requests

REPO = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:8000"
VIDEO = REPO / "backend" / "videos" / "sample_video.mp4"
PEOPLE_IMAGE = REPO / "backend" / "eval" / "assets" / "bus.jpg"
SOURCE = "stationary_test"          # relaxed GPS ceiling; tags every record

# A demo site well away from anything else. --site shifts it by ~1.1 km so a
# repeated demo opens fresh records instead of matching yesterday's.
SITE_LAT, SITE_LON = 12.9500, 77.6000
HEADING = 90.0                      # travelling east
SPEED = 1.3                         # m/s, a walking pace
GPS_ACC = 8.0                       # metres; plausible open-sky accuracy

# Where the route's frames are sampled from. Frames with potholes seed memory;
# frame 300 is one the detector reports as clear, which is what lets the
# anticipatory channel speak (memory only speaks when the live rule is idle).
POTHOLE_FRAMES = [50, 56, 62, 68, 74, 80]
CLEAR_FRAME = 300


def m_to_deg_lat(m):
    return m / 111_320.0


def m_to_deg_lon(m, lat):
    return m / (111_320.0 * math.cos(math.radians(lat)))


def site(n):
    return SITE_LAT + 0.01 * (n - 1), SITE_LON


def jpg(frame):
    return cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88])[1].tobytes()


def load_frames(idxs):
    cap = cv2.VideoCapture(str(VIDEO))
    want, out = set(idxs), {}
    i = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if i in want:
            out[i] = fr
        i += 1
    cap.release()
    return out


def post_frame(sid, img_bytes, lat, lon, hazard_classes="pothole"):
    r = requests.post(f"{BASE}/detect",
                      files={"file": ("f.jpg", img_bytes, "image/jpeg")},
                      data={"session_id": sid, "memory": "true",
                            "memory_source": SOURCE,
                            "hazard_classes": hazard_classes,
                            "lat": f"{lat:.7f}", "lon": f"{lon:.7f}",
                            "gps_accuracy": str(GPS_ACC),
                            "heading": str(HEADING), "speed": str(SPEED)},
                      timeout=180)
    r.raise_for_status()
    return r.json()


def end_session(sid):
    return requests.post(f"{BASE}/api/memory/session/{sid}/end",
                         json={"frame_width": 1280, "frame_height": 720,
                               "source": SOURCE}, timeout=120).json()


def hazards_near(lat, lon, radius=300):
    return requests.get(f"{BASE}/api/memory/hazards",
                        params={"lat": lat, "lon": lon, "radius": radius,
                                "limit": 200}, timeout=60).json().get("hazards", [])


def hazard_detail(hid):
    return requests.get(f"{BASE}/api/memory/hazards/{hid}",
                        params={"history": 50}, timeout=60).json()


def require_backend():
    try:
        requests.get(f"{BASE}/status", timeout=10).raise_for_status()
    except Exception:
        raise SystemExit(
            f"\nThe backend is not answering on {BASE}.\n"
            "Start it first:\n"
            "    .\\.venv\\Scripts\\python.exe -m uvicorn backend.app:app "
            "--host 127.0.0.1 --port 8000\n")


def rule(title=""):
    print("\n" + "=" * 74)
    if title:
        print(title)
        print("=" * 74)


# ---------------------------------------------------------------- seed ----
def run_visit(n, lat0, lon0, frames):
    """One traversal of the route. Returns what memory did."""
    sid = f"demo-visit{n}-{int(time.time())}"
    print(f"  session {sid}")
    created = matched = 0
    for k, fi in enumerate(POTHOLE_FRAMES):
        # walk 4 m east per sampled frame
        lat = lat0
        lon = lon0 + m_to_deg_lon(4.0 * k, lat0)
        for _ in range(6):                     # dwell so tracks confirm
            res = post_frame(sid, jpg(frames[fi]), lat, lon)
        mem = res.get("path_memory") or {}
        blocked = mem.get("write_blocked_reason")
        if blocked:
            print(f"    ! write blocked: {blocked}")
    closed = end_session(sid)
    created = closed.get("hazards_created", 0)
    matched = closed.get("hazards_matched", 0)
    print(f"  flushed at session end: {closed.get('tracks_pending_at_close', 0)} "
          f"tracks -> created={created} matched={matched}")
    return closed


def cmd_seed(args):
    require_backend()
    lat0, lon0 = site(args.site)
    frames = load_frames(POTHOLE_FRAMES)
    if len(frames) < len(POTHOLE_FRAMES):
        raise SystemExit("could not read the demo frames from the video")

    existing = [h for h in hazards_near(lat0, lon0)
                if (h.get("visits") or 0) >= 1]
    visit_no = 1 if not existing else 2

    rule(f"SEED — visit {visit_no} at demo site {args.site}")
    print(f"  route origin {lat0:.5f}, {lon0:.5f}   source={SOURCE}")
    print(f"  {len(POTHOLE_FRAMES)} route points from real road video\n")
    run_visit(visit_no, lat0, lon0, frames)
    show_site(lat0, lon0, brief=True)

    if visit_no == 1:
        if args.auto:
            wait = 610
            print(f"\n  waiting {wait}s for the revisit interval "
                  f"(REVISIT_GAP_S = 600). Leave this running.")
            for left in range(wait, 0, -30):
                print(f"    {left}s remaining...", end="\r", flush=True)
                time.sleep(min(30, left))
            print(" " * 40, end="\r")
            rule("SEED — visit 2 (the revisit interval has elapsed)")
            run_visit(2, lat0, lon0, frames)
            show_site(lat0, lon0, brief=True)
            verdict(lat0, lon0)
        else:
            ready = time.strftime("%H:%M:%S", time.localtime(time.time() + 610))
            print(f"\n  Visit 1 done. Run --seed again after {ready} "
                  f"(REVISIT_GAP_S = 600 s).")
            print("  Anything sooner counts as the SAME visit and will not promote.")
    else:
        verdict(lat0, lon0)


def verdict(lat0, lon0):
    hz = hazards_near(lat0, lon0)
    act = [h for h in hz if h.get("status") == "active"]
    rule("RESULT")
    if act:
        print(f"  {len(act)} hazard(s) promoted to ACTIVE by the real algorithm.")
        print("  Ready to present:  python research/experiments/demo_presenter.py --live")
    else:
        print("  Nothing reached ACTIVE yet.")
        print("  Most likely the two visits were less than 600 s apart, so they")
        print("  counted as one visit. Wait past the interval and --seed again.")


# ---------------------------------------------------------------- live ----
def show_site(lat0, lon0, brief=False):
    hz = hazards_near(lat0, lon0)
    if not hz:
        print("  (no records at this site yet)")
        return hz
    by = {}
    for h in hz:
        by[h.get("status", "?")] = by.get(h.get("status", "?"), 0) + 1
    print(f"  database now holds {len(hz)} record(s) here: {by}")
    if not brief:
        print(f"\n  {'id':14s} {'class':10s} {'persist':10s} {'status':12s} "
              f"{'visits':>6s} {'belief':>7s}")
        for h in sorted(hz, key=lambda x: -(x.get("visits") or 0))[:10]:
            print(f"  {str(h['id'])[:12]:14s} {str(h.get('hazard_type'))[:9]:10s} "
                  f"{str(h.get('persistence') or '?'):10s} "
                  f"{str(h.get('status')):12s} {h.get('visits', 0):6d} "
                  f"{str(h.get('confidence_pct')) + '%':>7s}")
    return hz


def cmd_live(args):
    require_backend()
    lat0, lon0 = site(args.site)
    frames = load_frames(POTHOLE_FRAMES + [CLEAR_FRAME])

    # ---- 1. what memory already knows -------------------------------
    rule("1  WHAT PATH MEMORY ALREADY KNOWS  (learned on earlier visits)")
    hz = show_site(lat0, lon0)
    active = [h for h in hz if h.get("status") == "active"]
    if not active:
        print("\n  No ACTIVE hazard here. Run --seed twice, >600 s apart, first.")
        return 1

    # ---- 2. the proof: two timestamps and the gap --------------------
    h = max(active, key=lambda x: x.get("visits") or 0)
    d = hazard_detail(h["id"])
    hist = sorted(d.get("history", []), key=lambda o: o.get("ts") or 0)
    pos = [o for o in hist if o.get("kind") == "positive"]
    rule("2  WHY IT IS ACTIVE  —  straight from the database, not the UI")
    persist = h.get("persistence") or ("static" if h.get("hazard_type") == "pothole"
                                       else "recurrent")
    print(f"  hazard      {h['id']}")
    print(f"  class       {h.get('hazard_type')}   persistence={persist}  "
          f"({'may be anticipated' if persist == 'static' else 'may NOT be anticipated'})")
    print(f"  status      {h.get('status')}")
    print(f"  visits      {h.get('visits')}   (CONFIRM_VISITS = 2)")
    print(f"  confidence  {h.get('confidence_pct')}%   log-odds {h.get('log_odds')}")
    if len(pos) >= 2:
        t1, t2 = pos[0]["ts"], pos[-1]["ts"]
        gap = t2 - t1
        print(f"\n  observation 1   {time.strftime('%H:%M:%S', time.localtime(t1))}")
        print(f"  observation N   {time.strftime('%H:%M:%S', time.localtime(t2))}")
        print(f"  elapsed         {gap:.0f} s"
              f"   {'>= 600 -> counted as separate visits' if gap >= 600 else '< 600 -> ONE visit'}")
    print(f"\n  evidence trail ({len(pos)} positive observations):")
    for o in pos[:8]:
        print(f"    {time.strftime('%H:%M:%S', time.localtime(o['ts']))} "
              f"detector={o.get('detector_confidence') or 0:.2f}  "
              f"llr={o.get('llr') or 0:+.3f}  "
              f"-> belief {(o.get('confidence_after') or 0) * 100:5.1f}%")

    # ---- 3. anticipatory retrieval, camera off -----------------------
    rule("3  ANTICIPATORY RETRIEVAL  —  GPS only, camera off")
    approach_lon = h["lon"] - m_to_deg_lon(25.0, h["lat"])
    q = requests.post(f"{BASE}/api/memory/query",
                      json={"lat": h["lat"], "lon": approach_lon,
                            "heading": HEADING, "speed": SPEED,
                            "accuracy": GPS_ACC, "radius": 150},
                      timeout=60).json()
    rel = q.get("relevant") or []
    print(f"  standing 25 m short of it, walking toward it:")
    print(f"    hazards nearby            {q.get('nearby')}")
    print(f"    judged relevant to path   {len(rel)}")
    if rel:
        r0 = rel[0]
        print(f"    -> {r0.get('hazard_type')} at {r0.get('distance_m')} m, "
              f"status={r0.get('status')}")
    if q.get("rejected_by_reason"):
        print(f"    rejected, with reason     {q['rejected_by_reason']}")

    # ---- 4. live write: a brand-new record in front of the panel -----
    rule("4  LIVE WRITE  —  a new hazard, created now")
    # Offset by the clock so each --live run writes at a place nothing has
    # been recorded before; otherwise a second rehearsal MATCHES the first
    # run's record and the panel sees no new row appear.
    fresh_lon = lon0 + m_to_deg_lon(400.0 + (int(time.time()) % 900), lat0)
    before = len(hazards_near(lat0, lon0, radius=800))
    sid = f"demo-live-{int(time.time())}"
    for _ in range(8):
        post_frame(sid, jpg(frames[POTHOLE_FRAMES[0]]), lat0, fresh_lon)
    closed = end_session(sid)
    after_h = hazards_near(lat0, lon0, radius=800)
    new = [x for x in after_h
           if abs(x["lon"] - fresh_lon) < m_to_deg_lon(30.0, lat0)]
    print(f"  records at this site: {before} -> {len(after_h)}")
    if new:
        n0 = new[0]
        print(f"  new record  {n0['id']}")
        print(f"    class {n0.get('hazard_type')}   status {n0.get('status')}   "
              f"visits {n0.get('visits')}")
        print("    -> PROVISIONAL on a first sighting. One visit cannot promote it.")

    # ---- 5. transient obstacle ---------------------------------------
    rule("5  TRANSIENT OBSTACLE  —  a person, seen once")
    if PEOPLE_IMAGE.exists():
        people = open(PEOPLE_IMAGE, "rb").read()
        tlon = lon0 + m_to_deg_lon(700.0, lat0)
        sid = f"demo-transient-{int(time.time())}"
        for _ in range(8):
            post_frame(sid, people, lat0, tlon, hazard_classes="all")
        end_session(sid)
        tz = [x for x in hazards_near(lat0, lon0, radius=1200)
              if abs(x["lon"] - tlon) < m_to_deg_lon(30.0, lat0)]
        for t in tz[:3]:
            pers = t.get("persistence") or "?"
            anticipatable = (pers == "static" and t.get("status") == "active")
            print(f"  {str(t.get('hazard_type')):10s} persistence={pers:10s} "
                  f"status={str(t.get('status')):12s} visits={t.get('visits')}  "
                  f"anticipatable={anticipatable}")
        print("\n  A person is RECURRENT in the taxonomy. It gets a live warning,")
        print("  and it can still be remembered -- but what memory asserts about it")
        print("  class, not by luck.")
    else:
        print(f"  (skipped: {PEOPLE_IMAGE} not found)")

    # ---- 6. vision vs memory ----------------------------------------
    rule("6  VISION vs MEMORY  —  which channel spoke")
    # A single frame to a fresh session cannot produce a stable detection --
    # the tracker needs several frames before a track is confirmed -- so each
    # case posts a short burst, exactly as a walking client would.
    lat_h, lon_h = h["lat"], h["lon"]

    sid = f"demo-arb-vision-{int(time.time())}"
    r_vis = None
    for _ in range(8):
        r_vis = post_frame(sid, jpg(frames[POTHOLE_FRAMES[0]]), lat_h, lon_h)
    print("  (a) camera sees a pothole, standing on a remembered one:")
    print(f"      guidance={r_vis.get('guidance')!r}")
    print(f"      speak (VISION)={bool(r_vis.get('speak'))}   "
          f"memory_speak={bool(r_vis.get('memory_speak'))}")
    if r_vis.get("speak"):
        print(f"      VISION said: {r_vis.get('speak_text')!r}")
    if "memory_warning_suppressed" in r_vis:
        print("      memory had something to say and was SUPPRESSED -- "
              "sight outranks memory")
    end_session(sid)

    sid = f"demo-arb-memory-{int(time.time())}"
    r_mem = None
    for k in range(8):
        # approach the remembered hazard from 30 m back, on a clear frame
        lon_k = lon_h - m_to_deg_lon(30.0 - k * 1.5, lat_h)
        r_mem = post_frame(sid, jpg(frames[CLEAR_FRAME]), lat_h, lon_k)
        if r_mem.get("memory_speak"):
            break
    print()
    print("  (b) camera reports clear, a remembered hazard lies ahead:")
    print(f"      guidance={r_mem.get('guidance')!r}")
    print(f"      speak (VISION)={bool(r_mem.get('speak'))}   "
          f"memory_speak={bool(r_mem.get('memory_speak'))}")
    if r_mem.get("memory_speak"):
        w = r_mem.get("memory_warning") or {}
        print(f"      MEMORY said: {r_mem.get('memory_speak_text')!r}")
        print(f"      from hazard {str(w.get('hazard_id'))[:12]} at "
              f"{w.get('distance_m')} m, status={w.get('status')}, "
              f"belief={w.get('p_exists') or w.get('confidence')}")
    else:
        mw = (r_mem.get("path_memory") or {}).get("warning")
        if mw:
            print(f"      memory HAD a warning ready: {mw.get('text')!r} at "
                  f"{mw.get('distance_m')} m")
            print("      but did not speak -- it announces a given hazard once,")
            print("      and this one was already announced in this session.")
        else:
            print("      no memory warning was relevant at this position")
    end_session(sid)

    rule("DONE")
    print("  Every value above came from the live database through the public API.")
    print("  Records are tagged source='stationary_test': controlled indoor")
    print("  replay, NOT field validation.")
    return 0


def cmd_status(args):
    require_backend()
    lat0, lon0 = site(args.site)
    rule(f"STATUS — demo site {args.site}  ({lat0:.5f}, {lon0:.5f})")
    show_site(lat0, lon0)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", action="store_true", help="run one route visit")
    ap.add_argument("--auto", action="store_true",
                    help="with --seed: run visit 1, wait out the real revisit "
                         "interval, then run visit 2")
    ap.add_argument("--live", action="store_true", help="the presenter flow")
    ap.add_argument("--status", action="store_true", help="what is in the database")
    ap.add_argument("--site", type=int, default=1,
                    help="demo site number; each is ~1.1 km from the last, so a "
                         "repeat demo opens fresh records")
    args = ap.parse_args()
    if args.seed:
        return cmd_seed(args) or 0
    if args.live:
        return cmd_live(args)
    if args.status:
        return cmd_status(args)
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())

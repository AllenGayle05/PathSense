"""VISION ONLY vs VISION + PATH MEMORY -- a paired controlled comparison.

The question this answers is the one the contribution stands or falls on:

    does persistent hazard memory produce useful anticipatory warnings that the
    current-frame vision system cannot produce?

Design
------
Six independent route instances, each with a different stimulus taken from the
same recorded road video, plus one transient-obstacle site.

  learning   visit 1 and visit 2, separated by a real >= REVISIT_GAP_S wait, so
             hazards are confirmed by the deployed algorithm exactly as in
             normal operation. Nothing is injected.

  measurement  for every confirmed hazard, the walker is placed at a fixed
             approach distance and one frame is posted under two conditions and
             two arms. The input is byte-identical across arms; only the
             `memory` flag differs.

               C1  detector misses    the posted frame is one the detector
                                      reports as clear. This is the condition
                                      memory exists to cover, and it is stated
                                      as a manipulation, not as a measurement of
                                      how often the detector misses.
               C2  detector fires     the posted frame contains a pothole the
                                      detector reports. Measures arbitration.

               arm A  memory = false  (vision only)
               arm B  memory = true   (vision + memory)

Each trial uses a fresh session so the speech de-duplication of one trial cannot
suppress the next.

`guidance` is the measured signal, not `speak`: guidance is the system's hazard
decision, while `speak` additionally reflects the audio governor's scheduling
and per-session de-duplication, which are not what this experiment is about.

Usage
-----
    python research/experiments/memory_benefit.py --learn 1
    (wait > REVISIT_GAP_S)
    python research/experiments/memory_benefit.py --learn 2
    python research/experiments/memory_benefit.py --measure
    python research/experiments/memory_benefit.py --analyse
"""

import argparse
import json
import math
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import requests

REPO = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:8000"
VIDEO = REPO / "backend" / "videos" / "sample_video.mp4"
PERSON_IMAGE = REPO / "backend" / "eval" / "assets" / "bus.jpg"
DB = REPO / "backend" / "data" / "path_memory.db"
OUT = REPO / "research" / "results"
SOURCE = "stationary_test"

GPS_ACC = 8.0
SPEED = 1.3
APPROACH_M = 30.0          # where the walker stands for a measurement trial
WAYPOINT_SPACING_M = 4.0   # between learning observations
# Frames posted per waypoint. A track must survive MIN_TRACK_LEN_FOR_MEMORY (4)
# frames before it can be written, so a single post per waypoint never confirms
# a track during the traversal - it is only committed by the session-end flush,
# and the hazard ends up with one observation per visit. Dwelling reproduces
# what a walker actually does: several frames of the same hazard while
# approaching it.
DWELL = 6

# Six route instances. Each takes a different span of the recorded video, so the
# six are repetitions of the *mechanism* under different stimuli rather than six
# copies of one clip. Headings differ so the relevance corridor is exercised
# from more than one bearing.
SITES = [
    {"n": 20, "heading": 90.0,  "frames": [30, 36, 42, 48, 54, 60]},
    {"n": 21, "heading": 45.0,  "frames": [66, 72, 78, 84, 90, 96]},
    {"n": 22, "heading": 135.0, "frames": [102, 108, 114, 120, 126, 132]},
    {"n": 23, "heading": 0.0,   "frames": [138, 144, 150, 156, 162, 168]},
    {"n": 24, "heading": 270.0, "frames": [210, 216, 222, 228, 234, 240]},
    {"n": 25, "heading": 180.0, "frames": [216, 222, 228, 234, 240, 246]},
]
TRANSIENT_SITE = {"n": 26, "heading": 90.0}

# Varied-stimulus replication (sites 30-35).
#
# In the main run both visits post the *same* frames, so the ablation in section
# 4 of MEMORY_EVALUATION.md can only compare two counting policies -- it cannot
# speak to whether separate traversals carry different evidence, because the
# evidence is identical by construction. Here visit 2 posts *different* frames
# of the same scene at the same waypoints, so the second visit is a genuinely
# different observation of the same place. Everything else is unchanged.
VARIED_SITES = [
    {"n": 30, "heading": 90.0,  "frames": [30, 36, 42, 48, 54, 60],
     "frames2": [33, 39, 45, 51, 57, 63]},
    {"n": 31, "heading": 45.0,  "frames": [66, 72, 78, 84, 90, 96],
     "frames2": [69, 75, 81, 87, 93, 99]},
    {"n": 32, "heading": 135.0, "frames": [102, 108, 114, 120, 126, 132],
     "frames2": [105, 111, 117, 123, 129, 135]},
    {"n": 33, "heading": 0.0,   "frames": [138, 144, 150, 156, 162, 168],
     "frames2": [141, 147, 153, 159, 165, 171]},
    {"n": 34, "heading": 270.0, "frames": [210, 216, 222, 228, 234, 240],
     "frames2": [213, 219, 225, 231, 237, 243]},
    {"n": 35, "heading": 180.0, "frames": [216, 222, 228, 234, 240, 246],
     "frames2": [219, 225, 231, 237, 243, 249]},
]

# Frames for which the *system* reports `path clear` with zero detections when
# posted to a fresh session.
#
# An earlier version of this list was taken from the cached per-frame detection
# dump and included frames 315, 335 and 340. Those carry a detection at the
# deployed operating point and produce a movement instruction, so 17 of 38 C1
# trials were not detector-misses at all -- the condition was contaminated. The
# list below was verified empirically against the running system rather than
# inferred from the cache.
CLEAR_FRAMES = [300, 302, 305, 308, 310, 312]


# ---------------------------------------------------------------- geometry
def m_to_deg_lat(m):
    return m / 111_320.0


def m_to_deg_lon(m, lat):
    return m / (111_320.0 * math.cos(math.radians(lat)))


def site_origin(n):
    return 12.9500 + 0.01 * (n - 1), 77.6000


def offset(lat, lon, heading_deg, metres):
    """Move `metres` along `heading_deg` (0 = north, 90 = east)."""
    th = math.radians(heading_deg)
    return (lat + m_to_deg_lat(metres * math.cos(th)),
            lon + m_to_deg_lon(metres * math.sin(th), lat))


# ---------------------------------------------------------------- io
def jpg(frame):
    return cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88])[1].tobytes()


def load_frames(idxs):
    cap = cv2.VideoCapture(str(VIDEO))
    want, out, i = set(idxs), {}, 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if i in want:
            out[i] = fr
        i += 1
    cap.release()
    return out


def post(sid, img, lat, lon, heading, memory, classes="pothole"):
    data = {"session_id": sid, "hazard_classes": classes,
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
    return requests.post("%s/api/memory/session/%s/end" % (BASE, sid),
                         json={"frame_width": 1280, "frame_height": 720,
                               "source": SOURCE}, timeout=120).json()


def hazards_at(n, radius=400):
    lat, lon = site_origin(n)
    r = requests.get(BASE + "/api/memory/hazards",
                     params={"lat": lat, "lon": lon, "radius": radius,
                             "limit": 200}, timeout=60)
    r.raise_for_status()
    return r.json().get("hazards", [])


# ---------------------------------------------------------------- learning
def cmd_learn(visit, varied=False):
    sites = VARIED_SITES if varied else SITES
    key = "frames2" if (varied and visit == 2) else "frames"
    frames = load_frames(sorted({f for s in sites for f in s.get(key, s["frames"])}))
    person = open(PERSON_IMAGE, "rb").read()
    print("\nLEARNING VISIT %d%s  (%s)"
          % (visit, "  [VARIED STIMULUS]" if varied else "",
             datetime.now().strftime("%H:%M:%S")))
    for s in sites:
        lat0, lon0 = site_origin(s["n"])
        sid = "mb-s%d-v%d-%d" % (s["n"], visit, int(time.time()))
        for k, fi in enumerate(s.get(key, s["frames"])):
            lat, lon = offset(lat0, lon0, s["heading"], k * WAYPOINT_SPACING_M)
            img = jpg(frames[fi])
            for _ in range(DWELL):
                post(sid, img, lat, lon, s["heading"], memory=True)
        closed = end_session(sid)
        hz = hazards_at(s["n"])
        by = {}
        for h in hz:
            by[h["status"]] = by.get(h["status"], 0) + 1
        print("  site %-3d heading %5.1f  flushed=%s  -> %d record(s) %s"
              % (s["n"], s["heading"], closed.get("tracks_pending_at_close", 0),
                 len(hz), by))

    if varied:
        return 0

    # transient site: a person, observed on both visits, so that by visit 2 it
    # has the same visit count a confirmed pothole would have.
    t = TRANSIENT_SITE
    lat0, lon0 = site_origin(t["n"])
    sid = "mb-transient-v%d-%d" % (visit, int(time.time()))
    for k in range(6):
        lat, lon = offset(lat0, lon0, t["heading"], k * WAYPOINT_SPACING_M)
        for _ in range(DWELL):
            post(sid, person, lat, lon, t["heading"], memory=True,
                 classes="pothole,person,animal,vehicle,cycle,heavy_vehicle")
    end_session(sid)
    hz = hazards_at(t["n"])
    print("  site %-3d TRANSIENT           -> %d record(s) %s"
          % (t["n"], len(hz), {h["hazard_type"]: h["visits"] for h in hz}))
    return 0


# ---------------------------------------------------------------- measurement
def approach(sid, img, lat, lon, heading, memory, n=None):
    """Post a short approach and return what each channel did over it.

    Two different frames matter, and taking only one of them was a real
    measurement error earlier in this experiment:

      vision  a track must survive MIN_TRACK_LEN_FOR_MEMORY frames before the
              system treats it as a stable detection, so the *last* frame
              carries the settled guidance.
      memory  a remembered hazard is announced once per approach and then held
              back by the per-hazard cooldown, so the announcement occurs on the
              *first* frame that satisfies the arbitration rule. Reading only
              the last frame reports "memory said nothing" for an approach in
              which it plainly did.
    """
    responses = []
    for _ in range(n or DWELL):
        responses.append(post(sid, img, lat, lon, heading, memory=memory))
    return responses


def outcome(responses):
    """Collapse an approach into the quantities this experiment measures."""
    last = responses[-1]
    spoke = [r for r in responses if r.get("memory_speak")]
    mem = spoke[0] if spoke else last
    mw = mem.get("memory_warning") or {}
    sup = next((r.get("memory_warning_suppressed") for r in responses
                if r.get("memory_warning_suppressed")), None) or {}
    return {
        "frames": len(responses),
        "guidance": last.get("guidance"),
        "guidance_any_hazard": any(r.get("guidance") not in (None, "path clear")
                                   for r in responses),
        "detections_last": len(last.get("detections") or []),
        "speak": any(bool(r.get("speak")) for r in responses),
        "speak_text": next((r.get("speak_text") for r in responses
                            if r.get("speak_text")), None),
        "memory_speak": bool(spoke),
        "memory_frames_spoken": len(spoke),
        "memory_text": mem.get("memory_speak_text"),
        "memory_hazard_id": mw.get("hazard_id") or mw.get("id"),
        "memory_distance_m": mw.get("distance_m"),
        "memory_suppressed": bool(sup),
        "memory_suppressed_text": sup.get("text"),
    }


def cmd_measure(varied=False):
    sites = VARIED_SITES if varied else SITES
    pot = load_frames(sorted({f for s in sites for f in s["frames"]}))
    clr = load_frames(CLEAR_FRAMES)
    trials = []
    print("\nMEASUREMENT  (%s)" % datetime.now().strftime("%H:%M:%S"))
    print("  %-5s %-13s %-9s %-16s %-16s %-6s %s"
          % ("site", "hazard", "condition", "A guidance", "B guidance", "B mem", "lead m"))

    for s in sites:
        confirmed = [h for h in hazards_at(s["n"])
                     if h["status"] == "active" and h["visits"] >= 2]
        for hi, h in enumerate(confirmed):
            back = (s["heading"] + 180.0) % 360.0
            lat, lon = offset(h["lat"], h["lon"], back, APPROACH_M)
            for cond, img in (("C1_miss", jpg(clr[CLEAR_FRAMES[hi % len(CLEAR_FRAMES)]])),
                              ("C2_fires", jpg(pot[s["frames"][hi % len(s["frames"])]]))):
                row = {"site": s["n"], "hazard_id": h["id"], "condition": cond,
                       "approach_m": APPROACH_M, "heading": s["heading"],
                       "hazard_type": h["hazard_type"],
                       "persistence": h.get("persistence")}
                for arm, mem in (("A_vision", False), ("B_vis+mem", True)):
                    sid = "mb-%d-%s-%s-%d" % (s["n"], cond, arm, int(time.time() * 1000))
                    rs = approach(sid, img, lat, lon, s["heading"], memory=mem)
                    row[arm] = outcome(rs)
                    if mem:
                        end_session(sid)
                a, b = row["A_vision"], row["B_vis+mem"]
                print("  %-5d %-13s %-9s %-16r %-16r %-6s %s"
                      % (s["n"], h["id"][:12], cond, a["guidance"], b["guidance"],
                         b["memory_speak"],
                         ("%.1f" % b["memory_distance_m"]) if b["memory_distance_m"] is not None else "-"))
                trials.append(row)

    # transient control: a recurrent class carried to the same visit count as a
    # confirmed pothole. The question is not only whether it is announced, but
    # *what proposition* the announcement makes.
    t = TRANSIENT_SITE
    tr = hazards_at(t["n"])
    print("\n  transient control, site %d: %d record(s)" % (t["n"], len(tr)))
    trans = []
    for h in tr:
        back = (t["heading"] + 180.0) % 360.0
        lat, lon = offset(h["lat"], h["lon"], back, APPROACH_M)
        sid = "mb-trans-%d" % int(time.time() * 1000)
        rs = approach(sid, jpg(clr[CLEAR_FRAMES[0]]), lat, lon, t["heading"], memory=True)
        o = outcome(rs)
        rec = {"hazard_id": h["id"], "hazard_type": h["hazard_type"],
               "persistence": h.get("persistence"), "status": h["status"],
               "visits": h["visits"], "confidence": h.get("confidence"),
               "announced_from_memory": o["memory_speak"],
               "memory_text": o["memory_text"],
               "proposition": ("place_level_rate" if (o["memory_text"] or "").endswith("often here")
                               else ("object_level_presence" if o["memory_text"] else None))}
        end_session(sid)
        print("    %-13s %-14s %-10s visits=%d %-10s announced=%-5s text=%r"
              % (h["id"][:12], h["hazard_type"], h.get("persistence"),
                 h["visits"], h["status"], rec["announced_from_memory"],
                 rec["memory_text"]))
        trans.append(rec)

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "memory_benefit_trials.json").write_text(
        json.dumps({"generated_at": datetime.now().isoformat(timespec="seconds"),
                    "approach_m": APPROACH_M, "dwell_frames_per_arm": DWELL,
                    "clear_frames": CLEAR_FRAMES,
                    "sites": sites, "transient_site": TRANSIENT_SITE,
                    "trials": trials, "transient": trans}, indent=2),
        encoding="utf-8")
    print("\n  wrote research/results/memory_benefit_trials.json  (%d trials)" % len(trials))
    return 0


# ---------------------------------------------------------------- analysis
def visit_gate_ablation(hazard_ids, revisit_gap_s):
    """What a naive 'every observation is a visit' policy would have concluded.

    Read-only over the recorded observation timestamps. This compares two
    *policies* on the same evidence; it does not claim the replay establishes
    that separate traversals carry independent evidence -- the stimulus is
    identical across visits by construction, so this data cannot test that.
    """
    con = sqlite3.connect("file:%s?mode=ro" % DB.as_posix(), uri=True)
    rows = []
    for hid in hazard_ids:
        ts = [r[0] for r in con.execute(
            "SELECT ts FROM observations WHERE hazard_id=? AND kind='positive' "
            "ORDER BY ts", (hid,))]
        if not ts:
            continue
        gated, last = 1, ts[0]
        for t in ts[1:]:
            if t - last > revisit_gap_s:
                gated += 1
            last = t
        # observations belonging to the first traversal only
        first_pass = 1
        for t in ts[1:]:
            if t - ts[0] > revisit_gap_s:
                break
            first_pass += 1
        rows.append({"hazard_id": hid, "positive_observations": len(ts),
                     "visits_gated": gated, "visits_naive": len(ts),
                     "observations_in_first_traversal": first_pass,
                     "naive_would_confirm_within_first_traversal": first_pass >= 2,
                     "gated_confirms_within_first_traversal": False})
    con.close()
    return rows


def cmd_analyse():
    tf = OUT / "memory_benefit_trials.json"
    if not tf.exists():
        print("run --measure first"); return 2
    data = json.loads(tf.read_text(encoding="utf-8"))
    trials, trans = data["trials"], data["transient"]
    cfg = requests.get(BASE + "/api/memory/config", timeout=60).json()
    gap = float(cfg["evidence"]["revisit_gap_s"])
    confirm = int(cfg["evidence"]["confirm_visits"])

    def sel(cond):
        return [t for t in trials if t["condition"] == cond]

    res = {"generated_at": datetime.now().isoformat(timespec="seconds"),
           "evaluation": "controlled indoor replay; scripted coordinates; "
                         "source=stationary_test; NOT field validation",
           "constants_from_running_system": {"revisit_gap_s": gap,
                                             "confirm_visits": confirm},
           "n_route_instances": len(data["sites"]),
           "approach_distance_m": data["approach_m"]}

    for cond, label in (("C1_miss", "detector misses the hazard"),
                        ("C2_fires", "detector reports the hazard")):
        rows = sel(cond)
        if not rows:
            continue
        a_hazard = sum(1 for t in rows if t["A_vision"]["guidance"] != "path clear")
        b_hazard = sum(1 for t in rows if t["B_vis+mem"]["guidance"] != "path clear")
        b_mem = sum(1 for t in rows if t["B_vis+mem"]["memory_speak"])
        recovered = sum(1 for t in rows
                        if t["A_vision"]["guidance"] == "path clear"
                        and t["B_vis+mem"]["memory_speak"])
        suppressed = sum(1 for t in rows if t["B_vis+mem"]["memory_suppressed"])
        leads = [t["B_vis+mem"]["memory_distance_m"] for t in rows
                 if t["B_vis+mem"]["memory_distance_m"] is not None]
        res[cond] = {
            "label": label,
            "trials": len(rows),
            "vision_only_flagged_hazard": a_hazard,
            "vision_plus_memory_flagged_hazard": b_hazard,
            "memory_warnings": b_mem,
            "recovered_by_memory_alone": recovered,
            "recovery_rate": round(recovered / len(rows), 4) if rows else None,
            "memory_suppressed_while_vision_spoke": suppressed,
            "lead_distance_m": {
                "n": len(leads),
                "mean": round(sum(leads) / len(leads), 2) if leads else None,
                "min": round(min(leads), 2) if leads else None,
                "max": round(max(leads), 2) if leads else None,
            },
        }

    props = {}
    for t in trans:
        props[t.get("proposition")] = props.get(t.get("proposition"), 0) + 1
    res["transient_control"] = {
        "records": len(trans),
        "classes": sorted({t["hazard_type"] for t in trans}),
        "max_visits_reached": max([t["visits"] for t in trans], default=0),
        "any_promoted_to_active": any(t["status"] == "active" for t in trans),
        "any_announced_from_memory": any(t["announced_from_memory"] for t in trans),
        "proposition_types": props,
        "finding": ("recurrent classes ARE promoted and ARE announced, but the "
                    "announcement is a place-level rate statement (\"<noun> often "
                    "here\"), not an object-level presence claim. See "
                    "taxonomy.py (\"remembered as a property of the place\") and "
                    "relevance.py."),
        "detail": trans,
    }

    ids = sorted({t["hazard_id"] for t in trials})
    abl = visit_gate_ablation(ids, gap)
    naive_conf = sum(1 for r in abl if r["naive_would_confirm_within_first_traversal"])
    res["visit_gate_ablation"] = {
        "question": "how would a naive policy that counts every observation as a "
                    "visit have classified these same hazards?",
        "hazards": len(abl),
        "mean_positive_observations_per_hazard":
            round(sum(r["positive_observations"] for r in abl) / len(abl), 2) if abl else None,
        "mean_observations_in_first_traversal":
            round(sum(r["observations_in_first_traversal"] for r in abl) / len(abl), 2) if abl else None,
        "naive_confirmed_within_first_traversal": naive_conf,
        "gated_confirmed_within_first_traversal": 0,
        "naive_false_confirmation_rate":
            round(naive_conf / len(abl), 4) if abl else None,
        "caveat": "this compares two policies on the same recorded evidence. The "
                  "replay posts identical frames on both visits, so it cannot and "
                  "does not test whether separate real traversals carry "
                  "independent evidence.",
        "per_hazard": abl,
    }

    (OUT / "memory_benefit.json").write_text(json.dumps(res, indent=2), encoding="utf-8")

    print("\n" + "=" * 74)
    print("VISION ONLY  vs  VISION + PATH MEMORY")
    print("=" * 74)
    print("  %d route instances, approach distance %.0f m, %d trials"
          % (res["n_route_instances"], res["approach_distance_m"], len(trials)))
    for cond in ("C1_miss", "C2_fires"):
        if cond not in res:
            continue
        r = res[cond]
        print("\n  %s  (%s)  n=%d" % (cond, r["label"], r["trials"]))
        print("    vision only flagged a hazard      %d / %d" % (r["vision_only_flagged_hazard"], r["trials"]))
        print("    vision+memory flagged a hazard    %d / %d" % (r["vision_plus_memory_flagged_hazard"], r["trials"]))
        print("    memory warnings issued            %d" % r["memory_warnings"])
        print("    RECOVERED BY MEMORY ALONE         %d / %d  (%.0f%%)"
              % (r["recovered_by_memory_alone"], r["trials"], 100 * (r["recovery_rate"] or 0)))
        print("    memory suppressed, vision spoke   %d" % r["memory_suppressed_while_vision_spoke"])
        ld = r["lead_distance_m"]
        if ld["n"]:
            print("    lead distance                     mean %.1f m  (%.1f-%.1f), n=%d"
                  % (ld["mean"], ld["min"], ld["max"], ld["n"]))
    tc = res["transient_control"]
    print("\n  TRANSIENT CONTROL  (%s)" % ", ".join(tc["classes"]))
    print("    records=%d  max visits reached=%d" % (tc["records"], tc["max_visits_reached"]))
    print("    promoted to active                %s" % tc["any_promoted_to_active"])
    print("    ever announced from memory        %s" % tc["any_announced_from_memory"])
    ab = res["visit_gate_ablation"]
    print("\n  VISIT-GATE ABLATION  (n=%d hazards)" % ab["hazards"])
    print("    mean positive observations/hazard %.2f" % (ab["mean_positive_observations_per_hazard"] or 0))
    print("    mean observations in traversal 1  %.2f" % (ab["mean_observations_in_first_traversal"] or 0))
    print("    naive policy confirms in pass 1   %d / %d  (%.0f%%)"
          % (ab["naive_confirmed_within_first_traversal"], ab["hazards"],
             100 * (ab["naive_false_confirmation_rate"] or 0)))
    print("    visit-gated confirms in pass 1    %d / %d" % (0, ab["hazards"]))
    print("\n  wrote research/results/memory_benefit.json")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--learn", type=int, choices=(1, 2))
    ap.add_argument("--varied", action="store_true",
                    help="with --learn: use the sites 30-35 replication in which "
                         "visit 2 posts different frames of the same scene")
    ap.add_argument("--measure", action="store_true")
    ap.add_argument("--analyse", action="store_true")
    a = ap.parse_args()
    if a.learn:
        return cmd_learn(a.learn, varied=a.varied)
    if a.measure:
        return cmd_measure(varied=a.varied)
    if a.analyse:
        return cmd_analyse()
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())

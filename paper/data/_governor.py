"""The central experiment: does closing the loop on measured utterance duration
deliver commands the user can actually receive?

Three schedulers are replayed over the same measured guidance stream, on the same
110 ms client polling grid the deployed client uses:

  none      speak on every poll
  fixed     the deployed two-stage stabiliser (900 ms hold, 7 misses, edge-triggered)
  governor  backend/utils/governor.SpeechGovernor, swept over alpha

Each is scored on two criteria that are deliberately not the same:

  uninterrupted  no later event begins before this one would finish
  valid          Section III-A: the underlying command is unchanged for the whole
                 utterance, so what the user hears still describes the world when
                 the sentence ends

Validity is the stricter and the honest one. An utterance can run to completion
and still be wrong by the time it finishes.

The costs of waiting are reported alongside the benefits, because a scheduler that
says nothing is trivially valid: mean onset latency (how stale a command is when
speech starts) and coverage (what fraction of distinct command runs are ever
announced at all).

Every tau comes from paper/data/tau_encoding.json, measured from rendered WAVs.

Output: paper/data/governor_results.json
"""
import json
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
from backend.utils.governor import SpeechGovernor
from backend.utils.urgency import guidance_baseline, guidance_urgency, urgency as urgency_score

CACHE = os.path.join(HERE, "detections_per_frame.json")
TAU = os.path.join(HERE, "tau_encoding.json")
OUT = os.path.join(HERE, "governor_results.json")

CLIENT_MS = 110          # setInterval(processFrame, 110) in LiveWebcam.jsx
HOLD_MS, MISS_LIMIT = 900, 7      # deployed stabiliser constants
ALPHAS = [0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0]
ENCODINGS = ["sentence", "word", "tone"]

data = json.load(open(CACHE))
frames = data["frames"]
SRC_FPS = data["source_fps"]
DUR_S = len(frames) / SRC_FPS

tau_data = json.load(open(TAU))


def tau_table(encoding, key):
    """Mean tau per command for one encoding, from the measured sweep."""
    out = {}
    for m in tau_data["measurements"]:
        if m["encoding"] != encoding:
            continue
        if encoding != "tone" and m["rate_wpm"] != 150:
            continue
        out.setdefault(m["command"], []).append(m[key])
    return {k: round(st.mean(v), 1) for k, v in out.items()}


TAU_TRIM = {e: tau_table(e, "tau_ms") for e in ENCODINGS}
TAU_FILE = {e: tau_table(e, "tau_file_ms") for e in ENCODINGS}


# ---------------------------------------------------------------- streams
def build_stream(rule):
    seq, urg = [], []
    for f in frames:
        dets = [dict(d) for d in f["detections"]]
        if rule == "baseline":
            g, sel = guidance_baseline(dets, f["w"])
            u = urgency_score(sel["box"], f["w"], f["h"]) if sel is not None else 0.0
        else:
            g, sel, u = guidance_urgency(dets, f["w"], f["h"],
                                         lambda_area=0.5, floor=0.35)
        seq.append(g)
        urg.append(u)
    return seq, urg


def to_grid(seq, urg):
    """Resample the 25 fps stream onto the client 110 ms polling grid."""
    grid = []
    t = 0.0
    while t < len(seq) / SRC_FPS * 1000.0:
        i = min(len(seq) - 1, int(t / 1000.0 * SRC_FPS))
        grid.append((t, seq[i], urg[i]))
        t += CLIENT_MS
    return grid


# ---------------------------------------------------------------- scoring
def score(events, truth, duration_s):
    """events: (t_ms, command, tau). truth: (t_ms, command, urgency)."""
    if not events:
        return {"speech_events": 0, "events_per_second": 0.0, "pct_valid": 0.0,
                "pct_uninterrupted": 0.0, "valid": 0, "uninterrupted": 0,
                "mean_gap_ms": None, "command_runs": None, "runs_announced": 0,
                "pct_runs_announced": 0.0, "mean_onset_latency_ms": None,
                "valid_per_second": 0.0}
    gaps = [events[i + 1][0] - events[i][0] for i in range(len(events) - 1)]
    unint = 0
    valid = 0
    for i, (t0, c, tau) in enumerate(events):
        nxt = events[i + 1][0] if i + 1 < len(events) else float("inf")
        if nxt - t0 < tau:
            continue
        unint += 1
        still = True
        for ts, tc, _u in truth:
            if ts < t0:
                continue
            if ts > t0 + tau:
                break
            if tc != c:
                still = False
                break
        if still:
            valid += 1

    runs, prev = [], None
    for ts, tc, _u in truth:
        if tc != prev:
            runs.append((ts, tc))
            prev = tc
    lat, covered = [], 0
    for r_start, r_cmd in runs:
        spoken = [e for e in events if e[0] >= r_start and e[1] == r_cmd]
        if spoken:
            covered += 1
            lat.append(spoken[0][0] - r_start)

    return {
        "speech_events": len(events),
        "events_per_second": round(len(events) / duration_s, 2),
        "mean_gap_ms": round(st.mean(gaps), 1) if gaps else None,
        "uninterrupted": unint,
        "pct_uninterrupted": round(100.0 * unint / len(events), 1),
        "valid": valid,
        "pct_valid": round(100.0 * valid / len(events), 1),
        "valid_per_second": round(valid / duration_s, 2),
        "command_runs": len(runs),
        "runs_announced": covered,
        "pct_runs_announced": round(100.0 * covered / len(runs), 1) if runs else 0.0,
        "mean_onset_latency_ms": round(st.mean(lat), 1) if lat else None,
    }


# ---------------------------------------------------------------- schedulers
def sched_none(grid, taus):
    return [(t, g, taus.get(g, 0.0)) for t, g, _u in grid]


def sched_fixed(grid, taus):
    """The deployed two-stage stabiliser, verbatim from LiveWebcam.jsx."""
    held, last_det_t, misses, stable = [], None, 0, "path clear"
    for t, g, u in grid:
        if g != "path clear":
            last_det_t, misses, stable = t, 0, g
            held.append((t, g, u))
        else:
            misses += 1
            if last_det_t is not None and (t - last_det_t <= HOLD_MS or misses <= MISS_LIMIT):
                held.append((t, stable, u))
            else:
                held.append((t, "path clear", u))
    ev, last, pc = [], None, False
    for t, g, u in held:
        if g == "path clear":
            if not pc:
                ev.append((t, g, taus.get(g, 0.0)))
                last, pc = g, True
        elif g != last:
            ev.append((t, g, taus.get(g, 0.0)))
            last, pc = g, False
    return ev


def sched_governor(grid, taus, alpha, tau_init):
    gov = SpeechGovernor(tau_init_ms=tau_init, alpha=alpha)
    ev = []
    for t, g, u in grid:
        spoken = gov.step(t, g, urgency=u, tau_for=taus.get(g))
        if spoken is not None:
            ev.append((t, spoken, taus.get(spoken, gov.tau_hat)))
    return ev, gov


# ---------------------------------------------------------------- run
results = {}
for rule in ("baseline", "urgency"):
    seq, urg = build_stream(rule)
    grid = to_grid(seq, urg)
    truth = grid
    per_rule = {}
    for tau_name, TAUS in (("file", TAU_FILE), ("trimmed", TAU_TRIM)):
        per_enc = {}
        for enc in ENCODINGS:
            taus = TAUS[enc]
            tau_mean = round(st.mean(list(taus.values())), 1)
            rows = {}
            rows["none"] = dict(score(sched_none(grid, taus), truth, DUR_S),
                                scheduler="none (speak every poll)")
            rows["fixed"] = dict(score(sched_fixed(grid, taus), truth, DUR_S),
                                 scheduler="fixed stabiliser (900 ms / 7)")
            for a in ALPHAS:
                ev, gov = sched_governor(grid, taus, a, tau_mean)
                rows["governor_alpha_%.2f" % a] = dict(
                    score(ev, truth, DUR_S),
                    scheduler="governor alpha=%.2f" % a,
                    alpha=a, dwell_ms=round(gov.dwell_ms, 1),
                    blocked_by_dwell=gov._dwell_blocked,
                    deferred_by_refractory=gov._deferred)
            per_enc[enc] = {"tau_mean_ms": tau_mean, "tau_per_command_ms": taus,
                            "schedulers": rows}
        per_rule[tau_name] = per_enc
    results[rule] = per_rule

out = {
    "source": {"video": data["video"], "frames": len(frames),
               "duration_s": round(DUR_S, 2), "source_fps": SRC_FPS,
               "client_poll_ms": CLIENT_MS},
    "tau_source": "paper/data/tau_encoding.json (decoded from rendered WAVs)",
    "tau_variants": {
        "file": "untrimmed WAV length; what the file-playback path occupies",
        "trimmed": "silence-trimmed at -40 dBFS; the intrinsic cost of the token",
    },
    "guidance_rules": {
        "baseline": "deployed lateral thirds rule (backend/app.py)",
        "urgency": "proximity-weighted rule, lambda=0.5, floor=0.35",
    },
    "criteria": {
        "uninterrupted": "no later speech event begins before this one would finish",
        "valid": ("Section III-A: the guidance command is unchanged for the entire "
                  "utterance, so the instruction still describes the world when it ends"),
    },
    "alphas": ALPHAS,
    "results": results,
}
with open(OUT, "w") as f:
    json.dump(out, f, indent=2)

# ---------------------------------------------------------------- report
for rule in ("baseline", "urgency"):
    for tau_name in ("file", "trimmed"):
        print("")
        print("=== rule=%s  tau=%s ===" % (rule, tau_name))
        for enc in ENCODINGS:
            blk = results[rule][tau_name][enc]
            print(" %s (tau_mean %.0f ms)" % (enc, blk["tau_mean_ms"]))
            print("   %-26s %6s %7s %7s %8s %7s" % (
                "scheduler", "ev/s", "%unint", "%valid", "onset", "%runs"))
            for k, r in blk["schedulers"].items():
                print("   %-26s %6.2f %7.1f %7.1f %8s %7.1f" % (
                    r["scheduler"], r["events_per_second"], r["pct_uninterrupted"],
                    r["pct_valid"],
                    "-" if r["mean_onset_latency_ms"] is None else "%.0f" % r["mean_onset_latency_ms"],
                    r["pct_runs_announced"]))
print("")
print("wrote " + OUT)

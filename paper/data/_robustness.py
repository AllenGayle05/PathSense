"""Three robustness checks the draft asserted but did not measure.

1. CAPTURE RATE. The paper claims that making the perception stage faster makes the
   delivered result worse, because a shorter frame period re-evaluates the guidance
   rule more often and shortens command lifetime. That claim is central and was
   argued rather than measured. Here the same stream is replayed at capture periods
   from 55 to 880 ms under both the deployed configuration and the proposed one.

2. TAU CONDITION. Every scheduler number in the paper uses tau at 150 wpm on the
   default voice. If the conclusion only holds at that setting it is not a
   conclusion. Here the main comparison is re-run at all eight measured speech
   conditions (2 voices x 4 rates).

3. WITHIN-CLIP VARIANCE. There is only one evaluation clip, so no across-clip
   interval can be computed. What can be computed is the spread across disjoint
   segments of that clip, which is reported as exactly that and not as a
   generalisation.

Output: paper/data/robustness_results.json
"""
import json
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
from backend.utils.governor import SpeechGovernor
from backend.utils.urgency import guidance_baseline, guidance_urgency, urgency as u_score

CACHE = os.path.join(HERE, "detections_per_frame.json")
TAU = os.path.join(HERE, "tau_encoding.json")
OUT = os.path.join(HERE, "robustness_results.json")

HOLD_MS, MISS_LIMIT = 900, 7
CAPTURE_PERIODS = [55, 110, 220, 440, 880]
DEPLOYED_MS = 110

data = json.load(open(CACHE))
frames = data["frames"]
SRC_FPS = data["source_fps"]
DUR_S = len(frames) / SRC_FPS
tau_data = json.load(open(TAU))


def tau_table(encoding, key, rate=150, voice=None):
    out = {}
    for m in tau_data["measurements"]:
        if m["encoding"] != encoding:
            continue
        if encoding != "tone":
            if m["rate_wpm"] != rate:
                continue
            if voice is not None and m["voice"] != voice:
                continue
        out.setdefault(m["command"], []).append(m[key])
    return {k: round(st.mean(v), 1) for k, v in out.items()}


def build_stream(rule):
    seq, urg = [], []
    for f in frames:
        dets = [dict(d) for d in f["detections"]]
        if rule == "baseline":
            g, sel = guidance_baseline(dets, f["w"])
            u = u_score(sel["box"], f["w"], f["h"]) if sel is not None else 0.0
        else:
            g, sel, u = guidance_urgency(dets, f["w"], f["h"],
                                         lambda_area=0.5, floor=0.35)
        seq.append(g)
        urg.append(u)
    return seq, urg


def to_grid(seq, urg, period_ms):
    grid, t = [], 0.0
    while t < len(seq) / SRC_FPS * 1000.0:
        i = min(len(seq) - 1, int(t / 1000.0 * SRC_FPS))
        grid.append((t, seq[i], urg[i]))
        t += period_ms
    return grid


def score(events, truth, duration_s):
    if not events:
        return {"speech_events": 0, "events_per_second": 0.0, "pct_valid": 0.0,
                "valid_per_second": 0.0, "pct_runs_announced": 0.0,
                "mean_onset_latency_ms": None}
    valid = 0
    for i, (t0, c, tau) in enumerate(events):
        nxt = events[i + 1][0] if i + 1 < len(events) else float("inf")
        if nxt - t0 < tau:
            continue
        ok = True
        for ts, tc, _u in truth:
            if ts < t0:
                continue
            if ts > t0 + tau:
                break
            if tc != c:
                ok = False
                break
        if ok:
            valid += 1
    runs, prev = [], None
    for ts, tc, _u in truth:
        if tc != prev:
            runs.append((ts, tc))
            prev = tc
    lat, covered = [], 0
    for r0, rc in runs:
        sp = [e for e in events if e[0] >= r0 and e[1] == rc]
        if sp:
            covered += 1
            lat.append(sp[0][0] - r0)
    return {
        "speech_events": len(events),
        "events_per_second": round(len(events) / duration_s, 2),
        "valid": valid,
        "pct_valid": round(100.0 * valid / len(events), 1),
        "valid_per_second": round(valid / duration_s, 2),
        "command_runs": len(runs),
        "pct_runs_announced": round(100.0 * covered / len(runs), 1) if runs else 0.0,
        "mean_onset_latency_ms": round(st.mean(lat), 1) if lat else None,
    }


def sched_fixed(grid, taus):
    held, last_det, misses, stable = [], None, 0, "path clear"
    for t, g, u in grid:
        if g != "path clear":
            last_det, misses, stable = t, 0, g
            held.append((t, g, u))
        else:
            misses += 1
            if last_det is not None and (t - last_det <= HOLD_MS or misses <= MISS_LIMIT):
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


def sched_gov(grid, taus, alpha, tau_init):
    gov = SpeechGovernor(tau_init_ms=tau_init, alpha=alpha)
    ev = []
    for t, g, u in grid:
        s = gov.step(t, g, urgency=u, tau_for=taus.get(g))
        if s is not None:
            ev.append((t, s, taus.get(s, gov.tau_hat)))
    return ev


def command_lifetime_ms(grid):
    """Mean run length of the command stream as seen on this polling grid."""
    seq = [g for _t, g, _u in grid]
    if not seq:
        return None
    runs, cur, k = [], seq[0], 1
    for s in seq[1:]:
        if s == cur:
            k += 1
        else:
            runs.append(k)
            cur, k = s, 1
    runs.append(k)
    period = grid[1][0] - grid[0][0] if len(grid) > 1 else 0
    return round(st.mean(runs) * period, 1)


# ------------------------------------------------- 1. capture-rate sweep
base_seq, base_urg = build_stream("baseline")
urg_seq, urg_urg = build_stream("urgency")
TAU_SENT = tau_table("sentence", "tau_file_ms")
TAU_TONE = tau_table("tone", "tau_file_ms")
tone_mean = round(st.mean(list(TAU_TONE.values())), 1)
sent_mean = round(st.mean(list(TAU_SENT.values())), 1)

capture = {}
for p_ms in CAPTURE_PERIODS:
    gb = to_grid(base_seq, base_urg, p_ms)
    gu = to_grid(urg_seq, urg_urg, p_ms)
    capture["%dms" % p_ms] = {
        "capture_period_ms": p_ms,
        "effective_fps": round(1000.0 / p_ms, 2),
        "polls": len(gb),
        "command_lifetime_on_grid_ms": command_lifetime_ms(gb),
        "deployed_sentence_fixed": score(sched_fixed(gb, TAU_SENT), gb, DUR_S),
        "earcon_governor_a0": score(sched_gov(gu, TAU_TONE, 0.0, tone_mean), gu, DUR_S),
        "earcon_governor_a075": score(sched_gov(gu, TAU_TONE, 0.75, tone_mean), gu, DUR_S),
    }

# ------------------------------------------------- 2. tau condition sweep
voices = sorted({m["voice"] for m in tau_data["measurements"]
                 if m["encoding"] == "sentence"})
rates = tau_data["rates_wpm"]
tau_sweep = {}
gb110 = to_grid(base_seq, base_urg, DEPLOYED_MS)
gu110 = to_grid(urg_seq, urg_urg, DEPLOYED_MS)
for v in voices:
    for r in rates:
        ts = tau_table("sentence", "tau_file_ms", rate=r, voice=v)
        if not ts:
            continue
        tsm = round(st.mean(list(ts.values())), 1)
        tau_sweep["%s@%dwpm" % (v, r)] = {
            "voice": v, "rate_wpm": r, "tau_sentence_mean_ms": tsm,
            "deployed_sentence_fixed": score(sched_fixed(gb110, ts), gb110, DUR_S),
            "earcon_governor_a0": score(
                sched_gov(gu110, TAU_TONE, 0.0, tone_mean), gu110, DUR_S),
        }

dep_valids = [v["deployed_sentence_fixed"]["pct_valid"] for v in tau_sweep.values()]
gov_valids = [v["earcon_governor_a0"]["pct_valid"] for v in tau_sweep.values()]

# ------------------------------------------------- 3. within-clip variance
SEGMENTS = 5
seg_len = len(frames) // SEGMENTS
segments = []
for i in range(SEGMENTS):
    a, b = i * seg_len, (i + 1) * seg_len if i < SEGMENTS - 1 else len(frames)
    bs, bu = base_seq[a:b], base_urg[a:b]
    us_, uu = urg_seq[a:b], urg_urg[a:b]
    dur = (b - a) / SRC_FPS
    gb = []
    t = 0.0
    while t < dur * 1000.0:
        idx = min(len(bs) - 1, int(t / 1000.0 * SRC_FPS))
        gb.append((t, bs[idx], bu[idx]))
        t += DEPLOYED_MS
    gu = []
    t = 0.0
    while t < dur * 1000.0:
        idx = min(len(us_) - 1, int(t / 1000.0 * SRC_FPS))
        gu.append((t, us_[idx], uu[idx]))
        t += DEPLOYED_MS
    segments.append({
        "segment": i + 1, "frames": b - a, "duration_s": round(dur, 2),
        "deployed_pct_valid": score(sched_fixed(gb, TAU_SENT), gb, dur)["pct_valid"],
        "earcon_governor_pct_valid": score(
            sched_gov(gu, TAU_TONE, 0.0, tone_mean), gu, dur)["pct_valid"],
    })
seg_dep = [s["deployed_pct_valid"] for s in segments]
seg_gov = [s["earcon_governor_pct_valid"] for s in segments]

out = {
    "note": ("All three checks replay the same cached perception pass. The within-clip "
             "segment spread is a spread across parts of ONE clip and must never be "
             "reported as an across-clip confidence interval."),
    "boundary_effect_warning": (
        "The last speech event in any window has nothing following it, so it always "
        "scores as uninterrupted. In short windows with few events this inflates "
        "pct_valid substantially: the 5-segment deployed mean (17.4 %) is an artefact "
        "of this and is NOT comparable to the whole-clip figure (2.6 %). Segment values "
        "are only comparable BETWEEN configurations under the same segmentation, never "
        "against the whole-clip result. The same caveat applies, more weakly, to the "
        "880 ms row of the capture sweep, which yields few events."),
    "tau_used": {"sentence_mean_ms": sent_mean, "earcon_mean_ms": tone_mean},
    "capture_rate_sweep": capture,
    "capture_rate_finding": {
        "deployed_valid_by_period": {
            k: v["deployed_sentence_fixed"]["pct_valid"] for k, v in capture.items()},
        "governor_valid_by_period": {
            k: v["earcon_governor_a0"]["pct_valid"] for k, v in capture.items()},
        "command_lifetime_by_period": {
            k: v["command_lifetime_on_grid_ms"] for k, v in capture.items()},
    },
    "tau_condition_sweep": tau_sweep,
    "tau_condition_summary": {
        "n_conditions": len(tau_sweep),
        "deployed_pct_valid": {
            "min": min(dep_valids), "max": max(dep_valids),
            "mean": round(st.mean(dep_valids), 1)},
        "earcon_governor_pct_valid": {
            "min": min(gov_valids), "max": max(gov_valids),
            "mean": round(st.mean(gov_valids), 1)},
    },
    "within_clip_segments": segments,
    "within_clip_summary": {
        "n_segments": SEGMENTS,
        "deployed_pct_valid": {"mean": round(st.mean(seg_dep), 1),
                               "std": round(st.pstdev(seg_dep), 1),
                               "min": min(seg_dep), "max": max(seg_dep)},
        "earcon_governor_pct_valid": {"mean": round(st.mean(seg_gov), 1),
                                      "std": round(st.pstdev(seg_gov), 1),
                                      "min": min(seg_gov), "max": max(seg_gov)},
    },
}
with open(OUT, "w") as f:
    json.dump(out, f, indent=2)

print("1. CAPTURE-RATE SWEEP  (does a faster capture loop hurt?)")
print("   %-10s %-8s %-12s %-12s %-12s" % (
    "period", "fps", "cmd life", "deployed", "earcon+gov"))
for k, v in capture.items():
    print("   %-10s %-8.2f %-12s %-12s %-12s" % (
        k, v["effective_fps"],
        "%.0f ms" % v["command_lifetime_on_grid_ms"],
        "%.1f%%" % v["deployed_sentence_fixed"]["pct_valid"],
        "%.1f%%" % v["earcon_governor_a0"]["pct_valid"]))

print("")
print("2. TAU CONDITION SWEEP (%d conditions: 2 voices x 4 rates)" % len(tau_sweep))
print("   deployed        valid %.1f-%.1f%% (mean %.1f)" % (
    min(dep_valids), max(dep_valids), st.mean(dep_valids)))
print("   earcon+governor valid %.1f-%.1f%% (mean %.1f)" % (
    min(gov_valids), max(gov_valids), st.mean(gov_valids)))

print("")
print("3. WITHIN-CLIP SEGMENTS (%d disjoint segments of the SAME clip)" % SEGMENTS)
print("   NOTE: short windows inflate validity (last event never pre-empted);")
print("   compare configurations to each other, not to the whole-clip figure.")
print("   deployed        %.1f%% +/- %.1f  (range %.1f-%.1f)" % (
    st.mean(seg_dep), st.pstdev(seg_dep), min(seg_dep), max(seg_dep)))
print("   earcon+governor %.1f%% +/- %.1f  (range %.1f-%.1f)" % (
    st.mean(seg_gov), st.pstdev(seg_gov), min(seg_gov), max(seg_gov)))
print("")
print("wrote " + OUT)

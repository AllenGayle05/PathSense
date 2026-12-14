"""
PathSense — Phases 8/9: speech scheduling under measured utterance cost,
evaluated over many real recording sequences.

What this fixes relative to paper/data/_governor.py
---------------------------------------------------
The existing governor experiment is run on a single 15 s video (375 frames).
One sequence cannot support a mean, a standard deviation, or any claim about
generality. This script runs the same comparison over every recording session
in the DashCam archive that contains a long enough run of consecutive frames,
giving one independent observation per sequence.

It also changes what "truth" means. The original experiment scored utterances
against the detector's own output, so detector jitter and scheduler behaviour
were entangled. Here the reference command trajectory is computed from the
GROUND-TRUTH boxes, so validity is measured against what the system should
have said. The detector is not involved at all, which additionally means this
experiment is immune to the train/test leakage documented in
research/results/dataset_audit.json.

Timing model
------------
Session ids carry a `_0060` suffix and the frame indices of a full session run
0..99, so one session is 100 sampled frames of a 60 s clip => 0.6 s between
consecutive frames. That is an INFERENCE from the naming convention, not a
documented fact, and it is the only timing assumption here.

The source is vehicle dashcam footage while the target user is a pedestrian,
so the scene evolves far faster than in deployment. Rather than invent a
vehicle speed to convert between the two, the experiment sweeps a time
dilation factor k: k = 1 is the native dashcam rate, larger k stretches the
same spatial sequence over more time, which is what walking instead of driving
does. Conclusions are reported as a function of k instead of resting on a
guessed speed.

Utterance costs tau come from paper/data/tau_encoding.json, which are decoded
durations of real rendered WAV files.

Usage:  python research/experiments/audio_scheduling.py
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "backend"))

from backend.utils.governor import SpeechGovernor          # noqa: E402
from backend.utils.urgency import guidance_baseline, guidance_urgency  # noqa: E402

DATASET = Path(r"C:\DOW\PathSense_research\dataset_original\BharatPotHole\BharatPotHole")
OUT = REPO / "research" / "results" / "audio_scheduling.json"
TAU_PATH = REPO / "paper" / "data" / "tau_encoding.json"

FR = re.compile(r"^(.+)_frame_(\d+)_jpg\.rf\.[0-9a-f]+\.jpg$")
IMG_SIZE = 640
MIN_SEQ_LEN = 30
FRAME_INTERVAL_S = 0.6      # see "Timing model" above (inference)
POLL_MS = 110.0             # deployed client poll period (LiveWebcam.jsx)
DILATIONS = [1, 2, 4, 8]
ALPHAS = [0.0, 0.25, 0.5, 0.75, 1.0, 1.5]
FIXED_STABILISER_MS = 900.0  # the deployed fixed hold


def load_sequences() -> dict[str, list[tuple[int, list]]]:
    """session -> [(frame_index, [boxes in pixels]), ...] for long runs."""
    per = defaultdict(dict)
    for split in ("train", "valid", "test"):
        for img in (DATASET / split / "images").glob("*.jpg"):
            m = FR.match(img.name)
            session, frame = m.group(1), int(m.group(2))
            if frame in per[session]:
                continue                      # duplicate re-export; keep one
            lbl = DATASET / split / "labels" / f"{img.stem}.txt"
            boxes = []
            text = lbl.read_text().strip()
            for line in (text.splitlines() if text else []):
                p = line.split()
                if len(p) == 5:
                    _, cx, cy, w, h = (float(v) for v in p)
                elif len(p) >= 7 and len(p) % 2 == 1:
                    c = [float(v) for v in p[1:]]
                    xs, ys = c[0::2], c[1::2]
                    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
                    w, h = max(xs) - min(xs), max(ys) - min(ys)
                else:
                    continue
                boxes.append([(cx - w / 2) * IMG_SIZE, (cy - h / 2) * IMG_SIZE,
                              (cx + w / 2) * IMG_SIZE, (cy + h / 2) * IMG_SIZE])
            per[session][frame] = boxes

    seqs = {}
    for session, frames in per.items():
        idx = sorted(frames)
        if len(idx) < MIN_SEQ_LEN:
            continue
        # keep the longest strictly-consecutive run
        best, cur = [], [idx[0]]
        for a, b in zip(idx, idx[1:]):
            if b == a + 1:
                cur.append(b)
            else:
                best, cur = (cur if len(cur) > len(best) else best), [b]
        best = cur if len(cur) > len(best) else best
        if len(best) >= MIN_SEQ_LEN:
            seqs[session] = [(f, frames[f]) for f in best]
    return seqs


def command_trace(seq, rule: str) -> list[str]:
    out = []
    for _frame, boxes in seq:
        dets = [{"box": b, "confidence": 1.0} for b in boxes]
        if rule == "baseline":
            cmd, _ = guidance_baseline(dets, IMG_SIZE)
        else:
            cmd, _sel, _u = guidance_urgency(dets, IMG_SIZE, IMG_SIZE, floor=0.35)
        out.append(cmd)
    return out


def poll_timeline(commands: list[str], dilation: int) -> list[tuple[float, str]]:
    """Piecewise-constant command signal sampled at the client poll rate."""
    step_ms = FRAME_INTERVAL_S * 1000.0 * dilation
    total_ms = step_ms * len(commands)
    truth = []
    t = 0.0
    while t < total_ms:
        truth.append((t, commands[min(int(t // step_ms), len(commands) - 1)]))
        t += POLL_MS
    return truth


def run_scheduler(truth, scheduler: str, tau_ms: float, alpha: float = 0.0):
    """Return a SpeechGovernor whose events reflect the chosen policy."""
    if scheduler == "none":
        g = SpeechGovernor(tau_init_ms=tau_ms, alpha=0.0, refractory=False)
    elif scheduler == "fixed":
        # the deployed stabiliser: hold a change for 900 ms, then speak,
        # with no notion of how long speech takes
        g = SpeechGovernor(tau_init_ms=tau_ms, alpha=0.0, refractory=False)
        g_fixed = True
        candidate, since, last = None, None, None
        for t, cmd in truth:
            if cmd != candidate:
                candidate, since = cmd, t
            if cmd != last and (t - since) >= FIXED_STABILISER_MS:
                g.events.append((t, cmd, tau_ms, "fixed"))
                last = cmd
        return g
    else:                                     # governor
        g = SpeechGovernor(tau_init_ms=tau_ms, alpha=alpha, refractory=True)
    for t, cmd in truth:
        g.step(t, cmd, urgency=0.0, tau_for=tau_ms)
    return g


def summarise(values: list[float]) -> dict:
    vals = [v for v in values if v is not None]
    if not vals:
        return {"n": 0, "mean": None, "std": None}
    return {
        "n": len(vals),
        "mean": round(statistics.mean(vals), 2),
        "std": round(statistics.pstdev(vals), 2) if len(vals) > 1 else 0.0,
        "median": round(statistics.median(vals), 2),
        "min": round(min(vals), 2),
        "max": round(max(vals), 2),
    }


def main() -> None:
    seqs = load_sequences()
    print(f"sequences with >= {MIN_SEQ_LEN} consecutive frames: {len(seqs)}")
    total_frames = sum(len(v) for v in seqs.values())
    print(f"total frames: {total_frames}")

    tau_data = json.load(open(TAU_PATH))
    taus = {enc: tau_data["tau_by_encoding_file_ms"][enc]["mean"]
            for enc in ("sentence", "word", "tone")}
    print("tau (measured, file duration, ms):", taus)

    # command run-length statistics: the quantity that decides whether an
    # utterance of length tau can survive to the end of its own playback
    runlens = defaultdict(list)
    for rule in ("baseline", "urgency"):
        for s, seq in seqs.items():
            cmds = command_trace(seq, rule)
            run = 1
            for a, b in zip(cmds, cmds[1:]):
                if a == b:
                    run += 1
                else:
                    runlens[rule].append(run * FRAME_INTERVAL_S * 1000.0)
                    run = 1
            runlens[rule].append(run * FRAME_INTERVAL_S * 1000.0)

    results = {
        "meta": {
            "sequences": len(seqs),
            "total_frames": total_frames,
            "min_sequence_len": MIN_SEQ_LEN,
            "frame_interval_s": FRAME_INTERVAL_S,
            "frame_interval_basis": "INFERENCE: session ids carry a _0060 "
                                    "(60 s) suffix and full sessions index "
                                    "frames 0..99, i.e. 100 samples of a 60 s "
                                    "clip",
            "poll_ms": POLL_MS,
            "truth": "guidance command computed from GROUND-TRUTH boxes; the "
                     "detector is not used, so this experiment is unaffected "
                     "by dataset leakage",
            "tau_ms": taus,
            "tau_source": "paper/data/tau_encoding.json (decoded rendered WAVs)",
            "dilations": DILATIONS,
            "dilation_meaning": "k=1 is the native dashcam rate; larger k "
                                "stretches the same spatial sequence over more "
                                "time, approximating slower (pedestrian) "
                                "traversal without assuming a vehicle speed",
        },
        "command_run_length_ms": {r: summarise(v) for r, v in runlens.items()},
        "schedulers": {},
    }

    for rule in ("baseline", "urgency"):
        for k in DILATIONS:
            for enc, tau in taus.items():
                policies = [("none", 0.0), ("fixed", 0.0)] + \
                           [("governor", a) for a in ALPHAS]
                for sched, alpha in policies:
                    name = sched if sched != "governor" else f"governor_a{alpha:.2f}"
                    key = f"{rule}|k{k}|{enc}|{name}"
                    pv, pu, pr, on, evs = [], [], [], [], []
                    for s, seq in seqs.items():
                        cmds = command_trace(seq, rule)
                        truth = poll_timeline(cmds, k)
                        g = run_scheduler(truth, sched, tau, alpha)
                        dur_s = (truth[-1][0] - truth[0][0]) / 1000.0 if truth else 0
                        st = g.stats(dur_s, truth=truth, poll_ms=POLL_MS)
                        pv.append(st.get("pct_valid"))
                        pu.append(st.get("pct_uninterrupted"))
                        pr.append(st.get("pct_runs_announced"))
                        on.append(st.get("mean_onset_latency_ms"))
                        evs.append(st.get("events_per_second"))
                    results["schedulers"][key] = {
                        "pct_valid": summarise(pv),
                        "pct_uninterrupted": summarise(pu),
                        "pct_runs_announced": summarise(pr),
                        "onset_latency_ms": summarise(on),
                        "events_per_second": summarise(evs),
                    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, indent=2))
    print(f"\nSaved {OUT}  ({len(results['schedulers'])} configurations)")

    print("\ncommand run length (ms), ground truth:")
    for r, v in results["command_run_length_ms"].items():
        print(f"  {r:9s} mean={v['mean']} median={v['median']} std={v['std']} n={v['n']}")


if __name__ == "__main__":
    main()

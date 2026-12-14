"""
PathSense — Phase 11: ablation of the guidance-to-speech path.

Each stage adds exactly one mechanism, so the table answers "what caused the
improvement?" rather than only "is the full system better?".

Full factorial over the three mechanisms in the guidance-to-speech path:

  stabiliser  raw detector commands  vs  temporally associated + held
              (backend/utils/stabiliser.py, as deployed)
  governor    speak on every change  vs  tau-aware dwell scheduling
              (backend/utils/governor.py)
  encoding    full sentence (tau 1631 ms)  vs  earcon (tau 167 ms)

2 x 2 x 2 = 8 conditions. The factorial matters: a cumulative ladder shows
that the full system is better but cannot separate "the governor helps" from
"the governor helps only once the stabiliser has run".

Metrics that need no ground truth
---------------------------------
The deployed sample video has no hazard labels, so validity against the world
cannot be scored here (that is done on labelled dataset sequences in
research/results/command_churn_*.json). Two costs can still be measured
exactly, and they are the ones the audio channel imposes:

  completion rate   fraction of utterances that finish before the next one
                    starts. An interrupted utterance delivers nothing.
  stale at end      fraction of utterances whose command is no longer the
                    current command at the moment the utterance finishes. This
                    is the audio-channel cost made concrete: the longer tau is,
                    the more likely the instruction has expired by the time the
                    user has finished hearing it.
  runs announced    fraction of distinct command runs that were ever spoken.
                    A scheduler can trivially reach 100% completion by saying
                    almost nothing, so coverage must be reported beside it.
  speech load       utterances per second: what the user actually endures.

Usage:  python research/experiments/ablation.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from backend.utils.governor import SpeechGovernor              # noqa: E402
from backend.utils.stabiliser import DetectionStabiliser       # noqa: E402
from backend.utils.urgency import guidance_baseline, guidance_urgency  # noqa: E402

VIDEO = REPO / "backend" / "videos" / "sample_video.mp4"
MODEL = REPO / "backend" / "models" / "best.pt"
CACHE = Path(r"C:\DOW\PathSense_research\detection_cache\sample_video.json")
OUT = REPO / "research" / "results" / "ablation.json"
CONF, IOU = 0.35, 0.45
TAU_PATH = REPO / "paper" / "data" / "tau_encoding.json"
ALPHA = 0.75


def detect_video() -> dict:
    if CACHE.exists():
        return json.load(open(CACHE))
    from ultralytics import YOLO

    cap = cv2.VideoCapture(str(VIDEO))
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    cap.release()
    h, w = frames[0].shape[:2]
    model = YOLO(str(MODEL))
    per_frame = []
    for r in model.predict(frames, conf=CONF, iou=IOU, imgsz=640,
                           verbose=False, stream=True):
        per_frame.append([{"box": [round(v, 2) for v in b], "confidence": round(c, 4)}
                          for b, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist())])
    data = {"fps": fps, "w": w, "h": h, "frames": per_frame}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(data))
    return data


def cmd_from(dets, rule, w, h) -> str:
    if not dets:
        return "path clear"
    if rule == "baseline":
        c, _ = guidance_baseline([dict(d) for d in dets], w)
        return c
    c, _s, _u = guidance_urgency([dict(d) for d in dets], w, h, floor=0.35)
    return c


def stabilised_commands(per_frame, fps, w, h, rule) -> list[str]:
    st = DetectionStabiliser()
    out = []
    for i, dets in enumerate(per_frame):
        ts = i / fps
        st.update([{"box": d["box"], "confidence": d["confidence"],
                    "label": "pothole", "hazard_type": "pothole"} for d in dets],
                  w, h, ts=ts)
        vis = st.render(w, h, now=ts)
        out.append(cmd_from([{"box": v.get("box", v.get("bbox")),
                              "confidence": v.get("confidence", 1.0)} for v in vis],
                            rule, w, h))
    return out


def schedule(cmds, dt_ms, tau_ms, policy) -> list[tuple]:
    """Return speech events as (t_ms, command, tau)."""
    if policy == "none":
        ev, last = [], None
        for i, c in enumerate(cmds):
            if c != last:
                ev.append((i * dt_ms, c, tau_ms))
                last = c
        return ev
    g = SpeechGovernor(tau_init_ms=tau_ms, alpha=ALPHA, refractory=True)
    for i, c in enumerate(cmds):
        g.step(i * dt_ms, c, urgency=0.0, tau_for=tau_ms)
    return [(e[0], e[1], e[2]) for e in g.events]


def score(events, cmds, dt_ms, tau_ms) -> dict:
    if not events:
        return {"utterances": 0, "completion_rate_pct": 0.0,
                "jitter_wasted_pct": 0.0, "utterances_per_s": 0.0}
    dur_s = len(cmds) * dt_ms / 1000.0
    done = 0
    stale = 0
    for i, (t0, c, tau) in enumerate(events):
        nxt = events[i + 1][0] if i + 1 < len(events) else float("inf")
        if nxt - t0 >= tau:
            done += 1
        # is the instruction still the current one at the moment it finishes?
        j = int((t0 + tau) / dt_ms)
        if j < len(cmds) and cmds[j] != c:
            stale += 1
    n = len(events)

    # coverage: how many distinct command runs were ever announced
    runs, prev = [], None
    for i, c in enumerate(cmds):
        if c != prev:
            runs.append((i * dt_ms, c))
            prev = c
    announced = sum(1 for rt, rc in runs
                    if any(abs(t0 - rt) < 1e-9 or (t0 >= rt and c == rc)
                           for t0, c, _ in events))
    return {
        "utterances": n,
        "completion_rate_pct": round(100.0 * done / n, 1),
        "stale_at_end_pct": round(100.0 * stale / n, 1),
        "utterances_per_s": round(n / dur_s, 2),
        "command_runs": len(runs),
        "runs_announced_pct": round(100.0 * announced / len(runs), 1) if runs else 0.0,
    }


def main() -> None:
    data = detect_video()
    fps, w, h = data["fps"], data["w"], data["h"]
    per_frame = data["frames"]
    dt_ms = 1000.0 / fps
    taus = json.load(open(TAU_PATH))["tau_by_encoding_file_ms"]
    tau_speech = taus["sentence"]["mean"]
    tau_earcon = taus["tone"]["mean"]

    out = {
        "meta": {
            "video": str(VIDEO), "frames": len(per_frame), "fps": fps,
            "model": str(MODEL), "conf": CONF, "alpha": ALPHA,
            "tau_sentence_ms": tau_speech, "tau_earcon_ms": tau_earcon,
            "note": "no hazard labels exist for this video, so world-validity "
                    "is not scored here; see command_churn_*.json for that",
        },
        "stages": {},
    }

    for rule in ("baseline", "urgency"):
        raw = [cmd_from(d, rule, w, h) for d in per_frame]
        stab = stabilised_commands(per_frame, fps, w, h, rule)
        # Full factorial over the three mechanisms, so each one's contribution
        # can be read independently instead of only in a fixed cumulative
        # order. A purely cumulative ladder cannot distinguish "the governor
        # helped" from "the governor helped only because the stabiliser ran
        # first".
        rows = {}
        for st_name, cmds in (("raw", raw), ("stab", stab)):
            for gv_name, pol in (("nogov", "none"), ("gov", "governor")):
                for enc_name, tau in (("sentence", tau_speech), ("earcon", tau_earcon)):
                    rows[f"{st_name}|{gv_name}|{enc_name}"] = (cmds, pol, tau)
        out["stages"][rule] = {}
        for name, (cmds, pol, tau) in rows.items():
            ev = schedule(cmds, dt_ms, tau, pol)
            s = score(ev, cmds, dt_ms, tau)
            s["tau_ms"] = tau
            s["command_changes"] = sum(1 for a, b in zip(cmds, cmds[1:]) if a != b)
            out["stages"][rule][name] = s

    OUT.write_text(json.dumps(out, indent=2))
    for rule, stages in out["stages"].items():
        print(f"\n######## rule = {rule} ########")
        print(f"{'stabiliser':>10s} {'governor':>9s} {'encoding':>9s} {'tau_ms':>7s} "
              f"{'chg':>5s} {'utts':>5s} {'utt/s':>6s} {'complete%':>10s} "
              f"{'stale%':>7s} {'runs%':>7s}")
        for n, s in stages.items():
            a, b, c = n.split("|")
            print(f"{a:>10s} {b:>9s} {c:>9s} {s['tau_ms']:7.0f} "
                  f"{s['command_changes']:5d} {s['utterances']:5d} "
                  f"{s['utterances_per_s']:6.2f} {s['completion_rate_pct']:10.1f} "
                  f"{s['stale_at_end_pct']:7.1f} {s['runs_announced_pct']:7.1f}")
    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()

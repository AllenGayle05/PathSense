"""
PathSense — the design rule that explains the whole factorial ablation.

Observation to explain
----------------------
In research/results/ablation.json the tau-aware governor costs guidance
coverage in every condition except one. It drops coverage to 12.6% on raw
sentence guidance and to 41.4% even after stabilisation, yet costs nothing at
all when the utterance is a 167 ms earcon. That is not a quirk of one video; it
follows from a comparison the scheduler is implicitly making.

The rule
--------
The governor admits a command only after it has held steady for a dwell
requirement

    D = alpha * tau

where tau is the measured duration of the utterance that would carry it. A
command whose stable lifetime is shorter than D can never be announced. So the
scheduler is free only when

    alpha * tau  <  the typical stable lifetime of a guidance command

and otherwise it buys utterance completion by silently discarding guidance.
This script measures both sides of that inequality on real video.

Output: research/results/dwell_rule.json

Usage:  python research/experiments/dwell_rule.py
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from backend.utils.stabiliser import DetectionStabiliser          # noqa: E402
from backend.utils.urgency import guidance_baseline, guidance_urgency  # noqa: E402

CACHE = Path(r"C:\DOW\PathSense_research\detection_cache\sample_video.json")
TAU_PATH = REPO / "paper" / "data" / "tau_encoding.json"
OUT = REPO / "research" / "results" / "dwell_rule.json"
ALPHA = 0.75


def command_of(dets, rule, w, h):
    if not dets:
        return "path clear"
    if rule == "baseline":
        c, _ = guidance_baseline([dict(d) for d in dets], w)
        return c
    c, _s, _u = guidance_urgency([dict(d) for d in dets], w, h, floor=0.35)
    return c


def run_lengths(cmds, dt_ms):
    out, r = [], 1
    for a, b in zip(cmds, cmds[1:]):
        if a == b:
            r += 1
        else:
            out.append(r * dt_ms)
            r = 1
    out.append(r * dt_ms)
    return out


def main() -> None:
    if not CACHE.exists():
        raise SystemExit(f"{CACHE} not found - run research/experiments/ablation.py first")
    d = json.load(open(CACHE))
    fps, w, h, per = d["fps"], d["w"], d["h"], d["frames"]
    dt = 1000.0 / fps
    taus = json.load(open(TAU_PATH))["tau_by_encoding_file_ms"]

    out = {
        "meta": {
            "source": str(CACHE), "frames": len(per), "fps": fps,
            "alpha": ALPHA,
            "tau_source": "paper/data/tau_encoding.json (85 decoded WAV renders)",
            "rule": "the governor is free only when alpha*tau < the typical "
                    "stable lifetime of a guidance command; otherwise it "
                    "converts utterance completion into lost coverage",
        },
        "rules": {},
    }

    for rule in ("baseline", "urgency"):
        raw = [command_of(x, rule, w, h) for x in per]
        st = DetectionStabiliser()
        stab = []
        for i, dets in enumerate(per):
            ts = i / fps
            st.update([{"box": x["box"], "confidence": x["confidence"],
                        "label": "pothole", "hazard_type": "pothole"} for x in dets],
                      w, h, ts=ts)
            vis = st.render(w, h, now=ts)
            stab.append(command_of([{"box": v.get("box", v.get("bbox")),
                                     "confidence": v.get("confidence", 1.0)}
                                    for v in vis], rule, w, h))

        block = {}
        for name, cmds in (("raw", raw), ("stabilised", stab)):
            R = run_lengths(cmds, dt)
            block[name] = {
                "n_runs": len(R),
                "median_ms": round(statistics.median(R), 1),
                "mean_ms": round(statistics.mean(R), 1),
            }
        med_stab = block["stabilised"]["median_ms"]
        block["stabiliser_gain"] = round(med_stab / block["raw"]["median_ms"], 2)

        block["dwell_vs_stable_run"] = {}
        for enc in ("sentence", "word", "tone"):
            tau = taus[enc]["mean"]
            D = ALPHA * tau
            block["dwell_vs_stable_run"][enc] = {
                "tau_ms": round(tau, 1),
                "dwell_D_ms": round(D, 1),
                "D_over_median_stable_run": round(D / med_stab, 2),
                "scheduler_is_free": bool(D < med_stab),
            }
        out["rules"][rule] = block

    OUT.write_text(json.dumps(out, indent=2))

    for rule, b in out["rules"].items():
        print(f"\n=== {rule} ===")
        print(f"  raw command run        median {b['raw']['median_ms']:7.1f} ms  (n={b['raw']['n_runs']})")
        print(f"  stabilised command run median {b['stabilised']['median_ms']:7.1f} ms  (n={b['stabilised']['n_runs']})")
        print(f"  stabiliser lengthens the typical command by {b['stabiliser_gain']}x")
        for enc, v in b["dwell_vs_stable_run"].items():
            verdict = "FREE" if v["scheduler_is_free"] else "COSTS COVERAGE"
            print(f"    {enc:9s} tau={v['tau_ms']:7.1f}  D={v['dwell_D_ms']:7.1f}  "
                  f"D/run={v['D_over_median_stable_run']:5.2f}  -> {verdict}")
    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()

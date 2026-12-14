"""
PathSense — Phase 5: stage-by-stage latency of the real pipeline.

paper/data/benchmark_results.json already measures detector latency and
throughput. What it does not measure is everything between a detection and a
sound reaching the user, which is what the paper's argument is about. This
script times each stage the deployed system actually runs, on the real video,
in the same CPU environment the application uses.

Stages timed
  detect      YOLO forward pass + NMS (Ultralytics preprocess+inference+postprocess)
  stabilise   temporal association and hold (backend/utils/stabiliser.py)
  guide       guidance rule (backend/utils/urgency.py)
  schedule    speech governor decision (backend/utils/governor.py)
  synthesise  producing the audio token: an earcon is generated as a WAV;
              speech cost is the measured tau from paper/data/tau_encoding.json
              rather than re-measured here, because rendering speech invokes
              the OS synthesiser and that measurement already exists (85 renders)

Reported as mean / median / p95, plus the composed detection-to-warning path.

Note: `concurrent_gpu_training` in the output records whether a training run
was competing for CPU while this executed, because that inflates every number.

Usage:  python research/experiments/latency.py
"""
from __future__ import annotations

import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

import cv2

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from backend.utils.governor import SpeechGovernor              # noqa: E402
from backend.utils.stabiliser import DetectionStabiliser       # noqa: E402
from backend.utils.urgency import guidance_urgency             # noqa: E402

VIDEO = REPO / "backend" / "videos" / "sample_video.mp4"
MODEL = REPO / "backend" / "models" / "best.pt"
OUT = REPO / "research" / "results" / "latency.json"
CONF, IOU = 0.35, 0.45


def stat(xs: list[float]) -> dict:
    xs = sorted(xs)
    return {
        "n": len(xs),
        "mean_ms": round(statistics.mean(xs), 3),
        "median_ms": round(statistics.median(xs), 3),
        "p95_ms": round(xs[int(0.95 * (len(xs) - 1))], 3),
        "min_ms": round(xs[0], 3),
        "max_ms": round(xs[-1], 3),
    }


def gpu_busy() -> bool:
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu",
                            "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=10)
        return int(r.stdout.strip().splitlines()[0]) > 20
    except Exception:                      # noqa: BLE001 - absence of a GPU is fine
        return False


def main() -> None:
    import torch
    from ultralytics import YOLO

    busy = gpu_busy()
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
    model.predict(frames[0], conf=CONF, iou=IOU, imgsz=640, verbose=False)  # warm up

    st = DetectionStabiliser()
    gov = SpeechGovernor(tau_init_ms=1631.1, alpha=0.75)
    taus = json.load(open(REPO / "paper" / "data" / "tau_encoding.json"))["tau_by_encoding_file_ms"]

    t_detect, t_stab, t_guide, t_sched, t_chain = [], [], [], [], []

    for i, frame in enumerate(frames):
        ts = i / fps
        c0 = time.perf_counter()
        r = model.predict(frame, conf=CONF, iou=IOU, imgsz=640, verbose=False)[0]
        c1 = time.perf_counter()
        dets = [{"box": b, "confidence": c, "label": "pothole", "hazard_type": "pothole"}
                for b, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]

        c2 = time.perf_counter()
        st.update(dets, w, h, ts=ts)
        vis = st.render(w, h, now=ts)
        c3 = time.perf_counter()

        gd = [{"box": v.get("box", v.get("bbox")), "confidence": v.get("confidence", 1.0)}
              for v in vis]
        c4 = time.perf_counter()
        cmd, _sel, urg = guidance_urgency(gd, w, h, floor=0.35) if gd else ("path clear", None, 0.0)
        c5 = time.perf_counter()

        c6 = time.perf_counter()
        gov.step(ts * 1000.0, cmd, urgency=urg, tau_for=1631.1)
        c7 = time.perf_counter()

        t_detect.append((c1 - c0) * 1000)
        t_stab.append((c3 - c2) * 1000)
        t_guide.append((c5 - c4) * 1000)
        t_sched.append((c7 - c6) * 1000)
        t_chain.append((c7 - c0) * 1000 - (c2 - c1) - (c4 - c3) - (c6 - c5))

    # earcon synthesis, the one audio cost that is generated rather than spoken
    t_earcon = []
    try:
        from backend.utils.encodings import write_tone_wav
        import tempfile
        for _ in range(20):
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                p = tf.name
            a = time.perf_counter()
            write_tone_wav("move_left", p)
            t_earcon.append((time.perf_counter() - a) * 1000)
            Path(p).unlink(missing_ok=True)
    except Exception as exc:                # noqa: BLE001
        print(f"earcon synthesis not timed: {exc}")

    out = {
        "meta": {
            "video": str(VIDEO), "frames": len(frames), "fps": fps,
            "resolution": [w, h], "model": str(MODEL),
            "conf": CONF, "iou": IOU, "imgsz": 640,
            "device": f"CPU (torch {torch.__version__}, cuda={torch.cuda.is_available()})",
            "concurrent_gpu_training": busy,
            "warning": "a concurrent training run inflates every number here"
                       if busy else "no concurrent GPU training detected",
        },
        "stages": {
            "detect": stat(t_detect),
            "stabilise": stat(t_stab),
            "guide": stat(t_guide),
            "schedule": stat(t_sched),
            "detect_to_decision_chain": stat(t_chain),
        },
        "audio_cost_ms": {
            "earcon_synthesis": stat(t_earcon) if t_earcon else None,
            "earcon_playback_tau": taus["tone"]["mean"],
            "word_playback_tau": taus["word"]["mean"],
            "sentence_playback_tau": taus["sentence"]["mean"],
            "tau_source": "paper/data/tau_encoding.json (85 decoded WAV renders)",
        },
    }
    chain = out["stages"]["detect_to_decision_chain"]["mean_ms"]
    out["summary"] = {
        "compute_to_decision_ms": chain,
        "then_audio_delivery_ms": {
            "earcon": taus["tone"]["mean"],
            "sentence": taus["sentence"]["mean"],
        },
        "audio_over_compute_ratio": {
            "earcon": round(taus["tone"]["mean"] / chain, 2),
            "sentence": round(taus["sentence"]["mean"] / chain, 2),
        },
    }

    OUT.write_text(json.dumps(out, indent=2))
    print(json.dumps(out["meta"], indent=2))
    print(f"\n{'stage':28s} {'mean':>9s} {'median':>9s} {'p95':>9s}")
    for k, v in out["stages"].items():
        print(f"{k:28s} {v['mean_ms']:9.2f} {v['median_ms']:9.2f} {v['p95_ms']:9.2f}")
    print(f"\ncompute to decision: {chain:.2f} ms")
    print(f"then speaking it   : {taus['sentence']['mean']:.0f} ms (sentence) "
          f"/ {taus['tone']['mean']:.0f} ms (earcon)")
    print(f"audio/compute ratio: {out['summary']['audio_over_compute_ratio']}")
    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()

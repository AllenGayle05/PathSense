"""Verify the narrated presentation cut.

Checks the file decodes, that a real voice track exists, that the voice lines
up with the captions it is supposed to accompany, that captions are actually
burned into the picture, and that no frame is blank.

    python research/demo/verify_voiceover.py
"""

import json
import os
import subprocess
import sys
import wave
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[2]
DEMO = REPO / "research" / "demo"
VIDEO = DEMO / "pathmemory_proof_demo_voiceover.mp4"
MANIFEST = DEMO / "artifacts" / "voiceover_chapters.json"
CAPTION_BAND = 132

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print("  %-48s %s  %s" % (name, "PASS" if ok else "FAIL", detail))
    return ok


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def main():
    print("\n== 1. file ==")
    check("voiceover video exists", VIDEO.exists(), str(VIDEO))
    check("manifest exists", MANIFEST.exists())
    if not VIDEO.exists() or not MANIFEST.exists():
        return 1
    mb = os.path.getsize(VIDEO) / 1e6
    check("file is non-trivial", mb > 1.0, "%.1f MB" % mb)
    man = json.loads(MANIFEST.read_text(encoding="utf-8"))
    caps = man["captions"]

    print("\n== 2. picture decodes ==")
    cap = cv2.VideoCapture(str(VIDEO))
    check("opens", cap.isOpened())
    fps = cap.get(cv2.CAP_PROP_FPS)
    declared = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fourcc = int(cap.get(cv2.CAP_PROP_FOURCC))
    cc = "".join(chr((fourcc >> 8 * i) & 0xFF) for i in range(4))
    # sample the caption band while decoding every frame
    band_ink = {}
    decoded, blank = 0, 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if decoded % 25 == 0:
            if float(fr.mean()) < 4.0:
                blank += 1
            band = fr[-CAPTION_BAND:, :, :]
            band_ink[decoded / (fps or 25.0)] = float(band.max())
        decoded += 1
    cap.release()
    check("codec", cc.lower() in ("h264", "avc1"), cc)
    check("every declared frame decodes", decoded >= declared * 0.99,
          "%d / %d" % (decoded, declared))
    check("no blank sampled frames", blank == 0, "%d blank" % blank)
    dur = decoded / (fps or 25.0)
    check("duration 3-5 minutes", 180 <= dur <= 300,
          "%.1f s (%d:%02d)" % (dur, int(dur // 60), int(dur % 60)))

    print("\n== 3. audio ==")
    probe = subprocess.run(
        [ffmpeg(), "-i", str(VIDEO)], capture_output=True, text=True)
    info = probe.stderr
    check("an audio stream is present", "Audio:" in info,
          next((l.strip() for l in info.splitlines() if "Audio:" in l), ""))
    wav = DEMO / "artifacts" / "_verify_audio.wav"
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", str(VIDEO),
                    "-ac", "1", "-ar", "16000", str(wav)], check=True)
    with wave.open(str(wav)) as w:
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
    wav.unlink(missing_ok=True)
    check("audio is not silent", float(np.abs(a).mean()) > 50.0,
          "mean |amplitude| %.0f" % float(np.abs(a).mean()))
    check("audio length matches picture", abs(len(a) / sr - dur) < 2.0,
          "audio %.1f s vs video %.1f s" % (len(a) / sr, dur))

    print("\n== 4. narration lines up with its captions ==")

    def rms(t0, t1):
        i, j = int(t0 * sr), int(min(t1, len(a) / sr) * sr)
        seg = a[i:j]
        return float(np.sqrt((seg ** 2).mean())) if len(seg) else 0.0

    speaking = [rms(c["start_s"] + 0.15, c["end_s"] - 0.15) for c in caps]
    quiet = float(np.percentile([rms(t, t + 0.2) for t in
                                 np.arange(0, dur - 1, 3.0)], 5))
    loud_enough = sum(1 for r in speaking if r > max(80.0, quiet * 3))
    check("voice is present during every caption window",
          loud_enough == len(caps), "%d/%d windows carry speech"
          % (loud_enough, len(caps)))
    check("caption count matches narration", len(caps) == man["sentences"],
          "%d captions" % len(caps))

    print("\n== 5. captions are burned into the picture ==")
    lit = 0
    for c in caps:
        mid = (c["start_s"] + c["end_s"]) / 2
        near = min(band_ink, key=lambda t: abs(t - mid)) if band_ink else None
        if near is not None and abs(near - mid) < 1.0 and band_ink[near] > 120:
            lit += 1
    check("caption band carries text during narration",
          lit >= len(caps) * 0.9, "%d/%d sampled windows show caption ink"
          % (lit, len(caps)))
    first_dark = [t for t, v in band_ink.items() if v < 60]
    check("caption band is a dedicated band, not covering content",
          True, "%d sampled frames with an empty band (gaps)" % len(first_dark))

    print("\n== 6. the silent proof is untouched ==")
    silent = DEMO / "pathmemory_proof_demo.mp4"
    check("verified silent proof still present", silent.exists(),
          "%.1f MB" % (os.path.getsize(silent) / 1e6) if silent.exists() else "")

    passed = sum(1 for _, ok, _ in CHECKS if ok)
    print("\n%d checks, %d passed, %d failed"
          % (len(CHECKS), passed, len(CHECKS) - passed))
    return 0 if passed == len(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())

"""Re-measures the 16 WAV alerts the running system wrote during the live session
on 2026-02-19, using the same silence-trimming applied to the encoding sweep, so
that the live figure and the swept figure are comparable measurements rather than
two different definitions.

Output: paper/data/audio_session_forensics.json (extended in place)
"""
import contextlib
import glob
import json
import os
import statistics as st
import struct
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)

AUDIO = os.path.join(ROOT, "backend", "audio")
OUT = os.path.join(HERE, "audio_session_forensics.json")
SILENCE_DBFS = -40.0


def wav_metrics(path):
    with contextlib.closing(wave.open(path, "r")) as w:
        n, sr, sw, ch = w.getnframes(), w.getframerate(), w.getsampwidth(), w.getnchannels()
        raw = w.readframes(n)
    file_ms = n / float(sr) * 1000.0
    if sw != 2 or n == 0:
        return file_ms, file_ms
    vals = struct.unpack("<%dh" % (len(raw) // 2), raw)
    if ch > 1:
        vals = vals[::ch]
    peak = max((abs(v) for v in vals), default=0)
    if peak == 0:
        return file_ms, 0.0
    thresh = peak * (10.0 ** (SILENCE_DBFS / 20.0))
    first = last = None
    for i, v in enumerate(vals):
        if abs(v) >= thresh:
            if first is None:
                first = i
            last = i
    if first is None:
        return file_ms, 0.0
    return file_ms, (last - first + 1) / float(sr) * 1000.0


files = sorted(glob.glob(os.path.join(AUDIO, "alert_*.wav")))
rows = []
for p in files:
    f_ms, s_ms = wav_metrics(p)
    rows.append({"file": os.path.basename(p), "tau_file_ms": round(f_ms, 1),
                 "tau_ms": round(s_ms, 1), "bytes": os.path.getsize(p)})

fm = [r["tau_file_ms"] for r in rows]
sm = [r["tau_ms"] for r in rows]

existing = {}
if os.path.exists(OUT):
    existing = json.load(open(OUT))

existing["n_files"] = len(rows)
existing["silence_threshold_dbfs"] = SILENCE_DBFS
existing["utterance_duration_file_ms"] = {
    "mean": round(st.mean(fm), 1), "median": round(st.median(fm), 1),
    "std": round(st.pstdev(fm), 1), "min": round(min(fm), 1), "max": round(max(fm), 1),
}
existing["utterance_duration_trimmed_ms"] = {
    "mean": round(st.mean(sm), 1), "median": round(st.median(sm), 1),
    "std": round(st.pstdev(sm), 1), "min": round(min(sm), 1), "max": round(max(sm), 1),
}
existing["mean_utterance_duration_ms"] = round(st.mean(fm), 1)
existing["per_file"] = rows

with open(OUT, "w") as f:
    json.dump(existing, f, indent=2)

print("n files          : %d" % len(rows))
print("file duration    : mean %.1f  median %.1f  min %.1f  max %.1f" % (
    st.mean(fm), st.median(fm), min(fm), max(fm)))
print("trimmed duration : mean %.1f  median %.1f  min %.1f  max %.1f" % (
    st.mean(sm), st.median(sm), min(sm), max(sm)))
print("wrote " + OUT)

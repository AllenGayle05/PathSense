"""Measures tau, the wall-clock duration of one delivered guidance command,
across output encodings, speech rates and voices.

The paper previously carried a single tau (1599.9 ms), taken from the 16 WAV
files the running system wrote during a live session. That number is real but it
is one point: one voice, one rate, one encoding. Since the whole argument turns
on tau, this script measures it as a distribution instead.

Every duration is read back from a rendered WAV file. Nothing is estimated from
word counts or speaking-rate arithmetic.

Each (voice, rate) configuration is rendered in its own subprocess. pyttsx3's
SAPI5 driver does not reliably survive repeated init()/runAndWait() cycles in one
process, so isolating each configuration is what makes the sweep completable.

Output: paper/data/tau_encoding.json
"""
import contextlib
import json
import os
import statistics as st
import struct
import subprocess
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
from backend.utils.encodings import (COMMANDS, SENTENCE, WORD, write_tone_wav,
                                     nominal_tone_ms)

RATES = [120, 150, 180, 200]
OUT = os.path.join(HERE, "tau_encoding.json")


SILENCE_DBFS = -40.0   # anything quieter than this counts as silence


def wav_metrics(path):
    """Return (file_ms, speech_ms) for a mono 16-bit WAV.

    Two durations matter and they are not the same number. `file_ms` is the
    length of the rendered file, which is what the channel is occupied for when
    the server plays a WAV. `speech_ms` trims leading and trailing silence, which
    SAPI5 pads generously, and is the intrinsic cost of the token itself. The
    distinction matters most for short tokens, where the padding is a large
    fraction of the file.
    """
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
    first, last = None, None
    for i, v in enumerate(vals):
        if abs(v) >= thresh:
            if first is None:
                first = i
            last = i
    if first is None:
        return file_ms, 0.0
    speech_ms = (last - first + 1) / float(sr) * 1000.0
    return file_ms, speech_ms


# ---------------------------------------------------------------- worker mode
def worker(voice_index, rate, tmp):
    """Render all sentence and word forms for one (voice, rate) configuration."""
    import pyttsx3
    eng = pyttsx3.init()
    voices = eng.getProperty("voices")
    v = voices[int(voice_index)]
    short = v.name.split()[1] if len(v.name.split()) > 1 else v.name
    eng.setProperty("rate", int(rate))
    eng.setProperty("voice", v.id)
    jobs = []
    for enc_name, table in (("sentence", SENTENCE), ("word", WORD)):
        for cmd in COMMANDS:
            text = table[cmd]
            fp = os.path.join(tmp, "%s_%s_%s_%s.wav" % (
                short, enc_name, rate, cmd.replace(" ", "-")))
            eng.save_to_file(text, fp)
            jobs.append({"encoding": enc_name, "command": cmd, "text": text,
                         "rate_wpm": int(rate), "voice": short, "path": fp})
    eng.runAndWait()
    try:
        eng.stop()
    except Exception:
        pass
    rows = []
    for j in jobs:
        if not os.path.exists(j["path"]):
            continue
        f_ms, s_ms = wav_metrics(j["path"])
        j["tau_file_ms"] = round(f_ms, 1)
        j["tau_ms"] = round(s_ms, 1)          # silence-trimmed: the token's own cost
        j["bytes"] = os.path.getsize(j["path"])
        j["voice_full"] = v.name
        j.pop("path")
        rows.append(j)
    print("@@JSON@@" + json.dumps(rows))


# ---------------------------------------------------------------- driver mode
def list_voices():
    import pyttsx3
    eng = pyttsx3.init()
    out = []
    for i, v in enumerate(eng.getProperty("voices")):
        short = v.name.split()[1] if len(v.name.split()) > 1 else v.name
        out.append({"index": i, "name": v.name, "short": short})
    try:
        eng.stop()
    except Exception:
        pass
    return out


def measure_tones(tmp):
    rows = []
    for cmd in COMMANDS:
        fp = os.path.join(tmp, "tone_%s.wav" % cmd.replace(" ", "-"))
        write_tone_wav(cmd, fp)
        f_ms, s_ms = wav_metrics(fp)
        rows.append({"encoding": "tone", "command": cmd, "text": "earcon",
                     "rate_wpm": None, "voice": "synthesised",
                     "tau_file_ms": round(f_ms, 1),
                     "tau_ms": round(s_ms, 1),
                     "nominal_ms": nominal_tone_ms(cmd),
                     "bytes": os.path.getsize(fp)})
    return rows


def summarise(rows, key="tau_ms", **filt):
    sel = [r for r in rows if all(r.get(k) == v for k, v in filt.items())]
    sel = [r for r in sel if r.get(key) is not None]
    if not sel:
        return None
    t = [r[key] for r in sel]
    return {"n": len(t), "mean": round(st.mean(t), 1),
            "median": round(st.median(t), 1), "std": round(st.pstdev(t), 1),
            "min": round(min(t), 1), "max": round(max(t), 1)}


def main():
    tmp = tempfile.mkdtemp(prefix="pathsense_tau_")
    voices = list_voices()
    rows = []
    for v in voices:
        for rate in RATES:
            cmd = [sys.executable, os.path.abspath(__file__), "--worker",
                   str(v["index"]), str(rate), tmp]
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            except subprocess.TimeoutExpired:
                print("  timeout: voice=%s rate=%d (skipped)" % (v["short"], rate))
                continue
            got = None
            for line in p.stdout.splitlines():
                if line.startswith("@@JSON@@"):
                    got = json.loads(line[len("@@JSON@@"):])
            if got is None:
                print("  failed: voice=%s rate=%d :: %s" % (
                    v["short"], rate, (p.stderr or "").strip()[:200]))
                continue
            rows.extend(got)
            print("  voice=%-6s rate=%3d  ->  %2d renders" % (v["short"], rate, len(got)))

    rows.extend(measure_tones(tmp))

    by_encoding = {e: summarise(rows, encoding=e) for e in ("sentence", "word", "tone")}
    by_encoding_file = {e: summarise(rows, key="tau_file_ms", encoding=e)
                        for e in ("sentence", "word", "tone")}
    by_enc_rate = {}
    for e in ("sentence", "word"):
        for r in RATES:
            s = summarise(rows, encoding=e, rate_wpm=r)
            if s:
                by_enc_rate["%s@%dwpm" % (e, r)] = s

    per_command = {}
    for e in ("sentence", "word", "tone"):
        for c in COMMANDS:
            s = summarise(rows, encoding=e, command=c)
            if s:
                per_command["%s|%s" % (e, c)] = s

    deployed = summarise(rows, encoding="sentence", rate_wpm=150,
                         voice=voices[0]["short"]) if voices else None

    out = {
        "method": ("Every value is the decoded duration of a rendered WAV file. "
                   "Speech is pyttsx3 over Windows SAPI5; earcons are synthesised by "
                   "backend.utils.encodings.write_tone_wav. Each (voice, rate) "
                   "configuration was rendered in an isolated subprocess. tau_ms is "
                   "silence-trimmed at -40 dBFS and is the intrinsic cost of the token; "
                   "tau_file_ms is the untrimmed file length, which is what the "
                   "server's file-playback path actually occupies."),
        "voices": [{"name": v["name"], "short": v["short"]} for v in voices],
        "rates_wpm": RATES,
        "commands": COMMANDS,
        "n_measurements": len(rows),
        "silence_threshold_dbfs": SILENCE_DBFS,
        "tau_by_encoding_ms": by_encoding,
        "tau_by_encoding_file_ms": by_encoding_file,
        "tau_by_encoding_and_rate_ms": by_enc_rate,
        "tau_per_command_ms": per_command,
        "tau_deployed_config_ms": deployed,
        "deployed_config": {"encoding": "sentence", "rate_wpm": 150,
                            "voice": voices[0]["name"] if voices else None},
        "measurements": rows,
    }
    if by_encoding["sentence"] and by_encoding["word"]:
        out["ratio_sentence_over_word"] = round(
            by_encoding["sentence"]["mean"] / by_encoding["word"]["mean"], 2)
    if by_encoding["sentence"] and by_encoding["tone"]:
        out["ratio_sentence_over_tone"] = round(
            by_encoding["sentence"]["mean"] / by_encoding["tone"]["mean"], 2)

    with open(OUT, "w") as f:
        json.dump(out, f, indent=2)
    slim = {k: v for k, v in out.items() if k not in ("measurements", "tau_per_command_ms")}
    print(json.dumps(slim, indent=2))
    print("\nwrote %s  (%d measurements)" % (OUT, len(rows)))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        worker(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        main()

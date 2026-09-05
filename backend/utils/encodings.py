"""Output encodings for guidance commands.

The deployed system speaks a full sentence for every command. A sentence occupies
the auditory channel for as long as it takes to say, which is the constraint this
module exists to relax. Three encodings of the same command alphabet are provided
so that the cost of the output representation can be measured directly rather than
argued about:

    SENTENCE  the deployed form, e.g. "move left"
    WORD      a single word carrying the same instruction, e.g. "left"
    TONE      a non-speech earcon; direction is carried by pitch contour

Nothing here changes what the guidance rule decides. It changes only how long the
decision takes to deliver.
"""
import math
import struct
import wave
from pathlib import Path

COMMANDS = [
    "path clear",
    "pothole detected",
    "pothole ahead",
    "move left",
    "move right",
]

# --- encoding 1: the deployed sentence form -------------------------------
SENTENCE = {c: c for c in COMMANDS}

# --- encoding 2: single word ----------------------------------------------
# Same instruction, one lexical item. "stop" is used for the both-sides case
# because it is the only command that asks the user to do something other than
# steer.
WORD = {
    "path clear": "clear",
    "pothole detected": "hazard",
    "pothole ahead": "stop",
    "move left": "left",
    "move right": "right",
}

# --- encoding 3: non-speech earcon ----------------------------------------
# (frequency_hz, duration_ms) segments. Direction is encoded as pitch contour:
# a falling pair means left, a rising pair means right, so the mapping is
# learnable without words. Silence is encoded as frequency 0.
TONE = {
    "path clear":       [(660, 90)],
    "pothole detected": [(880, 70), (0, 30), (880, 70)],
    "pothole ahead":    [(990, 55), (0, 25), (990, 55), (0, 25), (990, 55)],
    "move left":        [(880, 80), (0, 20), (587, 80)],
    "move right":       [(587, 80), (0, 20), (880, 80)],
}

SAMPLE_RATE = 22050          # matches the SAPI5 output rate of the deployed voice
SAMPLE_WIDTH = 2
AMPLITUDE = 0.35             # headroom, avoids clipping on the ramp


def _segment_samples(freq_hz: float, duration_ms: float, sr: int = SAMPLE_RATE):
    """One tone segment with a 5 ms raised-cosine ramp at each end.

    The ramp is not cosmetic: an abrupt start produces a broadband click that is
    both unpleasant in an earphone and longer in perceived duration than the tone
    itself.
    """
    n = int(sr * duration_ms / 1000.0)
    if n <= 0:
        return []
    if freq_hz <= 0:
        return [0.0] * n
    ramp = max(1, int(sr * 0.005))
    out = []
    for i in range(n):
        v = math.sin(2.0 * math.pi * freq_hz * i / sr)
        if i < ramp:
            v *= 0.5 * (1.0 - math.cos(math.pi * i / ramp))
        elif i > n - ramp - 1:
            j = n - 1 - i
            v *= 0.5 * (1.0 - math.cos(math.pi * j / ramp))
        out.append(v * AMPLITUDE)
    return out


def write_tone_wav(command: str, path, sr: int = SAMPLE_RATE) -> str:
    """Render the earcon for `command` to a mono 16-bit WAV at `path`."""
    spec = TONE.get(command)
    if spec is None:
        raise KeyError(f"no tone defined for command {command!r}")
    samples = []
    for freq, dur in spec:
        samples.extend(_segment_samples(freq, dur, sr))
    path = str(path)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(path, "w") as w:
        w.setnchannels(1)
        w.setsampwidth(SAMPLE_WIDTH)
        w.setframerate(sr)
        w.writeframes(b"".join(
            struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767)) for s in samples
        ))
    return path


def nominal_tone_ms(command: str) -> float:
    """Designed duration of an earcon, before rendering."""
    return float(sum(d for _, d in TONE[command]))


ENCODINGS = {"sentence": SENTENCE, "word": WORD, "tone": TONE}

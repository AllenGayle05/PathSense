"""Choosing a video codec the browser can actually play.

The annotated video was written with `cv2.VideoWriter_fourcc(*"mp4v")`, which
on this OpenCV build produces **MPEG-4 Part 2** (fourcc `FMP4`) inside an MP4
container. OpenCV and VLC decode that happily; **no browser does**. Chrome,
Firefox, Edge and Safari all need H.264 in MP4, or VP8/VP9 in WebM. The result
was a `<video>` element that reported the right duration and showed a black
frame -- the exact symptom reported.

H.264 is the natural first choice, but OpenCV cannot always write it: it needs
the OpenH264 runtime DLL, and when that is missing or the wrong version the
writer still reports `isOpened() == True` and then silently produces a file of
a few hundred bytes containing no frames. Checking `isOpened()` is therefore
not enough -- the only trustworthy test is to write real frames and look at the
resulting file.

`pick_codec()` does exactly that once per process: it encodes a short probe
clip with each candidate and keeps the first that produces a file which is both
substantial and decodable. The answer is cached, because the probe costs a few
hundred milliseconds and the answer cannot change while the process lives.

Order of preference:
    avc1 / H264 -> MP4   widest support, including older iOS
    VP80        -> WebM  no extra runtime needed, plays in every modern browser
    mp4v        -> MP4   last resort; **not browser-playable**, but better than
                         failing outright, and the caller is told which was used
"""
from __future__ import annotations

import os
import tempfile

import cv2
import numpy as np

# (fourcc, container extension, browser-playable?)
_CANDIDATES = [
    ("avc1", ".mp4", True),
    ("H264", ".mp4", True),
    ("VP80", ".webm", True),
    ("mp4v", ".mp4", False),
]

_PROBE_W, _PROBE_H, _PROBE_N = 320, 240, 8
_MIN_PROBE_BYTES = 4096          # a stub header is ~1.3 kB; real frames are far larger

_cached: tuple[str, str, bool] | None = None


def _probe(fourcc: str, ext: str) -> bool:
    """Write a few real frames and check the file is substantial and decodable."""
    path = os.path.join(tempfile.gettempdir(), f"_pathsense_probe_{fourcc}{ext}")
    try:
        writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*fourcc), 15.0,
                                 (_PROBE_W, _PROBE_H))
        if not writer.isOpened():
            writer.release()
            return False
        rng = np.random.default_rng(0)
        for _ in range(_PROBE_N):
            writer.write(rng.integers(0, 255, (_PROBE_H, _PROBE_W, 3),
                                      dtype=np.uint8))
        writer.release()

        if not os.path.exists(path) or os.path.getsize(path) < _MIN_PROBE_BYTES:
            return False
        cap = cv2.VideoCapture(path)
        ok, _frame = cap.read()
        cap.release()
        return bool(ok)
    except Exception:                                     # noqa: BLE001
        return False
    finally:
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass


def pick_codec(force: str | None = None) -> tuple[str, str, bool]:
    """Return (fourcc, extension, browser_playable). Cached after the first call."""
    global _cached
    if force:
        for fourcc, ext, playable in _CANDIDATES:
            if fourcc.lower() == force.lower():
                return fourcc, ext, playable
    if _cached is not None:
        return _cached
    for fourcc, ext, playable in _CANDIDATES:
        if _probe(fourcc, ext):
            _cached = (fourcc, ext, playable)
            print(f"[VIDEO] browser-compatible codec selected: {fourcc} ({ext}), "
                  f"browser_playable={playable}")
            return _cached
    _cached = ("mp4v", ".mp4", False)
    print("[VIDEO] WARNING: no browser-playable codec available; falling back to "
          "mp4v, which browsers cannot decode")
    return _cached


def open_writer(path_without_ext: str, fps: float, size: tuple[int, int]):
    """Open a writer using the best available codec.

    Returns (writer, actual_path, fourcc, browser_playable). The extension is
    chosen by the codec, so the caller must use the returned path rather than
    assuming '.mp4'.
    """
    fourcc, ext, playable = pick_codec()
    path = path_without_ext + ext
    fps = float(fps) if fps and fps > 0 else 25.0
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*fourcc), fps, size)
    return writer, path, fourcc, playable

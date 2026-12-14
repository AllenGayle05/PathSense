"""Per-frame traversal logging for the repeated-traversal experiment.

Every frame of a walk is appended as one JSON object to a per-session JSONL
file. This is the raw evidence the offline analysis consumes; without it a walk
leaves no trace once the browser tab closes, and the experiment cannot be
reconstructed or re-analysed.

Design constraints:

**It must never affect the walk.** Logging is wrapped so that any failure --
a full disk, a permission error, an object that will not serialise -- is
swallowed and the request continues. A walking aid does not stop because a log
file could not be written.

**It records the warning SOURCE explicitly.** The whole experiment turns on
whether a warning came from the camera or from memory, and reconstructing that
after the fact from separate fields is exactly the kind of inference that goes
wrong quietly. It is written down once, at the moment the decision was made.

**It is opt-in.** Set PATHSENSE_TRAVERSAL_LOG=1 to enable. Off by default so
normal use writes nothing.

One file per session: <log_dir>/<session_id>.jsonl
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

_ENV_FLAG = "PATHSENSE_TRAVERSAL_LOG"
_ENV_DIR = "PATHSENSE_TRAVERSAL_LOG_DIR"
_DEFAULT_DIR = Path(__file__).resolve().parents[1] / "data" / "traversals"


def enabled() -> bool:
    return str(os.environ.get(_ENV_FLAG, "")).strip().lower() in ("1", "true", "yes", "on")


def log_dir() -> Path:
    return Path(os.environ.get(_ENV_DIR) or _DEFAULT_DIR)


def _warning_source(response: dict) -> str | None:
    """Which channel actually spoke on this frame.

    'vision'  - the live guidance rule produced an admitted utterance
    'memory'  - the live channel was idle and an anticipatory warning was spoken
    None      - nothing was spoken
    """
    if response.get("speak"):
        return "vision"
    if response.get("memory_speak"):
        return "memory"
    return None


def record(session_id, response, gps=None, source="live", frame_index=None,
           detections=None) -> None:
    """Append one frame. Never raises."""
    if not enabled() or not session_id:
        return
    try:
        mem = response.get("path_memory") or {}
        warning = mem.get("warning") or response.get("memory_warning")
        suppressed = response.get("memory_warning_suppressed")

        row = {
            "ts": round(time.time(), 3),
            "session_id": session_id,
            "source": source,
            "frame_index": frame_index,

            # --- position ---------------------------------------------
            "lat": (gps or {}).get("lat"),
            "lon": (gps or {}).get("lon"),
            "gps_accuracy_m": (gps or {}).get("accuracy"),
            "heading_deg": (gps or {}).get("heading"),
            "speed_mps": (gps or {}).get("speed"),

            # --- perception -------------------------------------------
            "n_detections": len(detections or response.get("detections") or []),
            "detections": [
                {"label": d.get("label"),
                 "confidence": round(float(d.get("confidence") or 0.0), 4),
                 "box": [round(float(v), 1) for v in (d.get("box") or [])]}
                for d in (detections or response.get("detections") or [])
            ],

            # --- guidance ---------------------------------------------
            "guidance": response.get("guidance"),
            "speech_text": response.get("speak_text"),

            # --- the field the experiment turns on --------------------
            "warning_source": _warning_source(response),

            # --- memory state -----------------------------------------
            "memory_active": mem.get("memory_active", False),
            "memory_reason": mem.get("reason"),
            "hazards_created": mem.get("hazards_created", 0),
            "hazards_matched": mem.get("hazards_matched", 0),
            "negatives_applied": mem.get("negatives_applied", 0),
            "nearby": mem.get("nearby", 0),
            "n_relevant": len(mem.get("relevant") or []),
            "write_blocked_reason": mem.get("write_blocked_reason"),

            # --- lifecycle transitions on this frame ------------------
            "events": mem.get("events") or [],

            # --- the anticipatory warning, if any ---------------------
            "memory_warning": ({
                "hazard_id": warning.get("hazard_id") or warning.get("id"),
                "hazard_type": warning.get("hazard_type"),
                "text": warning.get("text"),
                "distance_m": warning.get("distance_m"),
                "time_to_encounter_s": warning.get("time_to_encounter_s"),
                "spoken": bool(response.get("memory_speak")),
            } if warning else None),
            "memory_warning_suppressed": bool(suppressed),
        }

        d = log_dir()
        d.mkdir(parents=True, exist_ok=True)
        safe = "".join(c for c in str(session_id) if c.isalnum() or c in "-_")[:80]
        with open(d / f"{safe or 'session'}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row, default=str) + "\n")
    except Exception as exc:                                  # noqa: BLE001
        # A logging fault must never take the walking aid down.
        print(f"[TRAVERSAL_LOG] skipped a frame: {exc}")


# ---------------------------------------------------------------------------
# Ground-truth survey capture
# ---------------------------------------------------------------------------
# The survey walk is what makes coverage measurable: the operator stands at each
# real hazard and records its position by hand. Without it the analysis can only
# report what the system did, never whether it was right.

def ground_truth_path() -> Path:
    return log_dir() / "ground_truth.json"


def add_ground_truth(lat, lon, hazard_type="pothole", accuracy_m=None, note=None) -> dict:
    """Append one surveyed hazard. Returns the current survey."""
    p = ground_truth_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    survey = {"hazards": []}
    if p.exists():
        try:
            survey = json.loads(p.read_text(encoding="utf-8")) or {"hazards": []}
        except json.JSONDecodeError:
            survey = {"hazards": []}
    survey.setdefault("hazards", []).append({
        "lat": float(lat), "lon": float(lon),
        "type": str(hazard_type or "pothole"),
        "accuracy_m": float(accuracy_m) if accuracy_m is not None else None,
        "note": note,
        "ts": round(time.time(), 3),
    })
    p.write_text(json.dumps(survey, indent=2), encoding="utf-8")
    return survey

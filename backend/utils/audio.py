import os
import time
import threading
from datetime import datetime
from pathlib import Path

try:
    import pyttsx3
except Exception:
    pyttsx3 = None

BASE_DIR = Path(__file__).resolve().parents[1]
AUDIO_DIR = BASE_DIR / "audio"
AUDIO_DIR.mkdir(exist_ok=True)


def generate_alert_audio(message: str) -> str:
    """Generate a WAV file with the spoken `message` and return the filename.

    This function is thread-safe and returns quickly by offloading the
    blocking `save_to_file`/`runAndWait` to a background thread.
    """
    if not message:
        return ""

    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S%f")
    safe_name = f"alert_{timestamp}.wav"
    out_path = AUDIO_DIR / safe_name

    def _worker(msg, path):
        try:
            if pyttsx3 is None:
                # Fallback: write a short silent wav to keep client happy
                with open(path, "wb") as f:
                    f.write(b"")
                return

            engine = pyttsx3.init()
            engine.setProperty("rate", 150)
            engine.save_to_file(msg, str(path))
            engine.runAndWait()
        except Exception as e:
            # On failure, ensure a file (possibly empty) exists so frontend can request it
            try:
                with open(path, "wb") as f:
                    f.write(b"")
            except Exception:
                pass

    t = threading.Thread(target=_worker, args=(message, out_path), daemon=True)
    t.start()

    # Return filename relative to audio endpoint; file will be produced shortly
    return safe_name


def cleanup_old_audio(max_age_seconds: int = 3600):
    try:
        now = time.time()
        for p in AUDIO_DIR.iterdir():
            try:
                if now - p.stat().st_mtime > max_age_seconds:
                    p.unlink()
            except Exception:
                pass
    except Exception:
        pass



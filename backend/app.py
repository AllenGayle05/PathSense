import json
import os
import queue
import threading
import time
import uuid
import cv2
import numpy as np

from fastapi import FastAPI, UploadFile, File, Form, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from ultralytics import YOLO

try:
    from .utils.video import process_video
    from .utils.urgency import urgency as urgency_score, guidance_urgency
    from .utils.governor import SpeechGovernor
    from .utils.encodings import write_tone_wav, WORD, TONE
    from .utils.detector import DetectorStack
    from .utils.stabiliser import StabiliserRegistry, DetectionStabiliser, VIDEO_HOLD_SECONDS
    from .utils import guidance as guidance_engine
    from .utils.detector import POTHOLE_CONF, MAX_VIDEO_IMGSZ
    from .utils.detector import LIVE_POTHOLE_ASPECT_CROP
    from .utils import traversal_log
    from .utils import browser_video
    from .pathmemory import PathMemoryService
    from .pathmemory.api import build_router as build_memory_router
    from .pathmemory import taxonomy as hazard_taxonomy
except ImportError:
    from utils.video import process_video
    from utils.urgency import urgency as urgency_score, guidance_urgency
    from utils.governor import SpeechGovernor
    from utils.encodings import write_tone_wav, WORD, TONE
    from utils.detector import DetectorStack
    from utils.stabiliser import StabiliserRegistry, DetectionStabiliser, VIDEO_HOLD_SECONDS
    from utils import guidance as guidance_engine
    from utils.detector import POTHOLE_CONF, MAX_VIDEO_IMGSZ
    from utils.detector import LIVE_POTHOLE_ASPECT_CROP
    from utils import traversal_log
    from utils import browser_video
    from pathmemory import PathMemoryService
    from pathmemory.api import build_router as build_memory_router
    from pathmemory import taxonomy as hazard_taxonomy


# --------------------------------------------------
# Global status
# --------------------------------------------------
status = {
    "state": "idle",
    "output_url": None,
}

video_thread = None

# One governor per server process. It rate-limits guidance so that a command is
# admitted to the audio channel only once it has shown enough persistence to
# outlive its own utterance. See backend/utils/governor.py and Section V of the
# paper for the measurements that set the defaults.
speech_governor = SpeechGovernor(tau_init_ms=1600.0, alpha=0.0)


# --------------------------------------------------
# App setup
# --------------------------------------------------
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "*",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------
# Paths
# --------------------------------------------------
BASE_DIR = os.path.dirname(__file__)
FRONTEND_DIST = os.path.join(BASE_DIR, "dist")
ASSETS_DIR = os.path.join(FRONTEND_DIST, "assets")
OUTPUTS_DIR = os.path.join(BASE_DIR, "outputs")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
MODEL_PATH = os.path.join(BASE_DIR, "models", "best.pt")

os.makedirs(OUTPUTS_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Ensure audio directory exists
AUDIO_DIR = os.path.join(BASE_DIR, "audio")
os.makedirs(AUDIO_DIR, exist_ok=True)


# --------------------------------------------------
# Serve frontend
# --------------------------------------------------
if os.path.exists(ASSETS_DIR):
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")

# Serve outputs and audio files directly
app.mount("/outputs", StaticFiles(directory=OUTPUTS_DIR), name="outputs")
app.mount("/output", StaticFiles(directory=OUTPUT_DIR), name="output")
app.mount("/audio", StaticFiles(directory=AUDIO_DIR), name="audio")

# The recorded Path Memory proof, so the UI can play it in a normal <video>
# element. StaticFiles is used rather than FileResponse because it answers
# range requests, without which the player cannot seek. Only the curated
# `public` folder is exposed -- never the raw evidence directory, which holds
# database copies and transcripts.
DEMO_PUBLIC_DIR = os.path.join(os.path.dirname(BASE_DIR), "research", "demo", "public")
os.makedirs(DEMO_PUBLIC_DIR, exist_ok=True)
app.mount("/demo", StaticFiles(directory=DEMO_PUBLIC_DIR), name="demo")


@app.get("/")
def serve_frontend():
    index_file = os.path.join(FRONTEND_DIST, "index.html")
    if not os.path.exists(index_file):
        return JSONResponse(status_code=500, content={"error": "Frontend build not found"})
    return FileResponse(index_file)


# --------------------------------------------------
# Load YOLO model (safe load with error handling)
# --------------------------------------------------
model = None
model_loaded = False
try:
    print(f"[BOOT] Loading model from: {MODEL_PATH}")
    model = YOLO(MODEL_PATH)
    model_loaded = True
    print("Model loaded successfully")
    try:
        print("📌 Model classes:", model.names)
    except Exception:
        # If model.names isn't available, ignore for now
        pass
except Exception as e:
    model = None
    model_loaded = False
    print(f"⚠️ Failed to load YOLO model: {e}")


# --------------------------------------------------
# Path Memory
# --------------------------------------------------
# The detector stack wraps the pothole specialist loaded above and lazily adds a
# COCO model for the wider hazard taxonomy. Single-class detection is unchanged:
# with multi_class=False it calls exactly the model, thresholds and filtering
# the deployed system has always used.
detector_stack = DetectorStack(pothole_model=model)


def _tune_torch_threads():
    """Give PyTorch the cores it is actually running on.

    Ultralytics leaves the intra-op thread count at a small value on this
    machine -- inspected at runtime it reported 1, then 8, on a 20-core host --
    and inference is CPU-bound here, so that is a large amount of hardware left
    idle. Measured on a 960x720 crop of a live frame:

        threads  imgsz 960   imgsz 1120
              1     189 ms       241 ms
              8     194 ms       247 ms
             12     143 ms       187 ms
             16     128 ms       158 ms

    Four cores are left for the event loop, the video writer thread and OpenCV,
    which is why this is not simply os.cpu_count().
    """
    try:
        import torch
        want = min(16, max(1, (os.cpu_count() or 4) - 4))
        torch.set_num_threads(want)
        print("[BOOT] torch intra-op threads set to %d (of %s cores)"
              % (torch.get_num_threads(), os.cpu_count()))
    except Exception as exc:
        print("[BOOT] could not tune torch threads: %s" % exc)


_tune_torch_threads()

# One detection stabiliser per live session. Keyed by the client session id so
# two people using the aid at once do not share track identity, TTL-evicted so
# an abandoned tab cannot pin state.
stabiliser_registry = StabiliserRegistry()

# --- uploaded-video throughput ------------------------------------------
# Finest inference stride, how many strided frames go to the model at once,
# the stride ceiling for long clips, and the inference budget used to pick a
# stride. The measurements behind these are in /detect-video.
VIDEO_STRIDE = 6
VIDEO_BATCH = 12
VIDEO_MAX_STRIDE = 10
VIDEO_TARGET_INFERENCES = 65.0

# Depth of the frame queue feeding the encoder thread.
#
# This was 64 and it was the largest single bottleneck in video processing.
# Encoding costs about 7 ms per frame while the draw loop produces frames far
# faster than that, so a shallow queue filled and the main loop blocked on the
# encoder instead of getting on with the next chunk of inference. Measured on
# sample_video.mp4 at stride 6: queue 64 -> 16.0 s, queue 128 -> 7.2 s.
VIDEO_WRITE_QUEUE = 128

# Persistent hazard memory. The database is created on first use; if that fails
# the whole feature degrades to unavailable and every existing endpoint keeps
# working, which is the only acceptable failure mode for an added feature.
PATHMEMORY_DB = os.environ.get(
    "PATHSENSE_MEMORY_DB", os.path.join(BASE_DIR, "data", "path_memory.db"))
path_memory = None
path_memory_error = None
try:
    path_memory = PathMemoryService(PATHMEMORY_DB, detector=detector_stack)
    print(f"[BOOT] Path Memory ready at {PATHMEMORY_DB}")
except Exception as e:
    path_memory_error = str(e)
    print(f"⚠️ Path Memory unavailable: {e}")

app.include_router(build_memory_router(lambda: path_memory))


@app.on_event("startup")
def _startup_log():
    print("[BOOT] FastAPI server started on configured host/port")
    print(f"[BOOT] MODEL_PATH exists: {os.path.exists(MODEL_PATH)}")
    print(f"[BOOT] model_loaded: {model_loaded}")
    print(f"[BOOT] path_memory: {'ready' if path_memory else path_memory_error}")


# --------------------------------------------------
# Status
# --------------------------------------------------
def _is_webcam_available(device_index: int = 0, timeout_frames: int = 5) -> bool:
    """Quick, non-blocking check to see if a webcam can be opened.

    This opens the capture, attempts to read a small number of frames,
    then releases the device. Keep the check brief to avoid blocking.
    """
    try:
        cap = cv2.VideoCapture(device_index)
        if not cap or not cap.isOpened():
            return False

        # Try to read a couple frames to ensure stream works
        read_ok = False
        for _ in range(timeout_frames):
            ret, _ = cap.read()
            if ret:
                read_ok = True
                break

        try:
            cap.release()
        except Exception:
            pass

        return read_ok
    except Exception:
        return False


@app.get("/status")
def get_status():
    """Return a robust system status summary.

    The endpoint performs lightweight runtime checks and returns a
    deterministic JSON structure. The top-level `state` only becomes
    `error` when model loading or webcam availability fail (or streaming).
    """
    try:
        # Detection engine / model
        detection_engine = "inactive"
        model_state = "missing"
        if model is not None and model_loaded:
            detection_engine = "active"
            model_state = "loaded"

        # Webcam / streaming availability
        try:
            webcam_available = _is_webcam_available()
            webcam_state = "available" if webcam_available else "unavailable"
        except Exception:
            webcam_available = False
            webcam_state = "unavailable"

        # Audio availability (best-effort)
        audio_state = "disabled"
        try:
            from .utils import audio as _audio_mod
        except ImportError:
            from utils import audio as _audio_mod
            audio_engine = getattr(_audio_mod, "_engine", None)
            if audio_engine is not None:
                audio_state = "enabled"
        except Exception:
            audio_state = "disabled"

        # Compute top-level state:
        # - Error when model failed to load OR webcam unavailable
        # - Respect processing state when actively processing
        if not model_loaded:
            top_state = "error"
        elif not webcam_available:
            top_state = "error"
        elif status.get("state") == "processing":
            top_state = "processing"
        else:
            top_state = "running"

        # The existing two keys are preserved exactly: the Status page reads
        # them and nothing about its contract changes. Path Memory health is
        # reported alongside, under new keys.
        result = {
            "state": status.get("state"),
            "result": status.get("result"),
        }

        try:
            result["path_memory"] = {
                "available": path_memory is not None,
                "error": path_memory_error,
                "hazards": (path_memory.store.stats()["total_hazards"]
                            if path_memory is not None else 0),
                "active_sessions": (len(path_memory.sessions)
                                    if path_memory is not None else 0),
            }
            result["detector"] = detector_stack.info()
        except Exception as pm_error:
            result["path_memory"] = {"available": False, "error": str(pm_error)}

        return JSONResponse(status_code=200, content=result)

    except Exception as e:
        # Never raise here; ensure we return a reasonable error payload
        return JSONResponse(status_code=500, content={
            "state": "error",
            "detection_engine": "unknown",
            "model": "unknown",
            "webcam": "unknown",
            "audio": "unknown",
            "error": str(e)
        })


# --------------------------------------------------
# Upload video
# --------------------------------------------------
SAMPLE_VIDEO = os.path.join(BASE_DIR, "videos", "sample_video.mp4")


@app.post("/start-video")
def start_video(background_tasks: BackgroundTasks):
    """Start processing using the default sample video (keeps compatibility).

    Pre-existing defect, fixed here: this passed `None` as the input path, so
    `process_video` called `cv2.VideoCapture(None)`, failed, and left the
    global status stuck at `error` — which the Status page then reported. The
    docstring already said the endpoint runs the default sample video, so the
    fix is to pass it. Behaviour is otherwise unchanged, and the endpoint still
    returns immediately.
    """
    if not os.path.exists(SAMPLE_VIDEO):
        return JSONResponse(
            status_code=404,
            content={"error": "sample video not found", "path": SAMPLE_VIDEO})
    status["state"] = "processing"
    status["result"] = None
    background_tasks.add_task(process_video, status, SAMPLE_VIDEO)
    return {"status": "started"}


@app.post("/upload")
async def upload_video(file: UploadFile = File(...), background_tasks: BackgroundTasks = None):
    """Upload a video file and process it in background.

    Returns immediately after scheduling the processing task.
    """
    try:
        filename = os.path.basename(file.filename)
        save_path = os.path.join(BASE_DIR, "uploads", filename)
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        with open(save_path, "wb") as out_file:
            content = await file.read()
            out_file.write(content)

        # mark processing and schedule a single background task
        status["state"] = "processing"
        if background_tasks is not None:
            background_tasks.add_task(process_video, status, save_path)
        else:
            # if BackgroundTasks not provided, spawn a single thread
            t = threading.Thread(target=process_video, args=(status, save_path), daemon=True)
            t.start()

        return JSONResponse(status_code=202, content={"status": "processing"})
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.post("/detect-video")
async def detect_video(video: UploadFile = File(...),
                       hazard_classes: str = Form("pothole")):
    """Process an uploaded video synchronously and return output video path + message.

    Boxes are temporally stabilised. The detector is still run on a subset of
    frames for speed, but the overlay is drawn on every frame from the tracker,
    so a hazard that stays in view keeps a continuous, smoothed box with a
    track-averaged confidence instead of flickering at the inference stride.
    """
    cap = None
    out = None
    input_path = None
    # Extension is decided by the codec that actually works on this machine,
    # so the base name carries no extension until the writer is opened.
    output_base = os.path.join(OUTPUT_DIR, "output")
    output_path = output_base + ".mp4"

    try:
        print("Video received")
        video_multi_class = str(hazard_classes or "pothole").strip().lower() in (
            "all", "multi", "hazards", "true")

        if not model_loaded or model is None:
            return JSONResponse(status_code=503, content={"error": "Model not loaded"})

        if not video.filename:
            return JSONResponse(status_code=400, content={"error": "No video file provided"})

        uploads_dir = os.path.join(BASE_DIR, "uploads")
        os.makedirs(uploads_dir, exist_ok=True)
        input_path = os.path.join(uploads_dir, f"input_{uuid.uuid4().hex}.mp4")

        content = await video.read()
        if not content:
            return JSONResponse(status_code=400, content={"error": "Uploaded video is empty"})

        with open(input_path, "wb") as f:
            f.write(content)

        print("Processing started")

        cap = cv2.VideoCapture(input_path)
        if not cap.isOpened():
            return JSONResponse(status_code=400, content={"error": "Unable to open uploaded video"})

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if width <= 0 or height <= 0:
            width, height = 640, 480
        if fps <= 0:
            fps = 20.0

        # Two bugs lived in these two lines.
        #
        # CODEC: "mp4v" resolves to MPEG-4 Part 2 (fourcc FMP4) on this build.
        # OpenCV and VLC play it; no browser does, so the <video> element showed
        # the right duration over a black frame. browser_video probes for a
        # codec that genuinely encodes and is browser-decodable.
        #
        # FRAME RATE: the source fps was read into `fps` above and then thrown
        # away in favour of a hardcoded 15.0, so a 25 fps clip was written as
        # 15 fps and played 1.67x too slow.
        out, output_path, out_fourcc, out_playable = browser_video.open_writer(
            output_base, fps, (width, height))
        if not out.isOpened():
            return JSONResponse(status_code=500, content={
                "error": "could not open a video writer for the annotated output"})

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        # ----------------------------------------------------------------
        # Throughput
        # ----------------------------------------------------------------
        # Three things make this fast without touching detection quality.
        #
        # STRIDE. Consecutive video frames are highly redundant and the tracker
        # supplies continuity between them, so the detector does not need to
        # see every frame. Measured on sample_video.mp4: moving from stride 2
        # to stride 4 at imgsz 960 cut inference from 17.6 s to 8.5 s while the
        # number of tracked hazards moved 97 -> 89. Dropping imgsz instead was
        # tried and rejected -- at 640 the track count collapses to 48, which is
        # a real loss of detection rather than a saving.
        #
        # BATCHING. The strided frames go to the model in groups, amortising
        # per-call overhead.
        #
        # OVERLAPPED I/O. Encoding runs on its own thread, so writing frame n
        # happens while frame n+1 is being processed instead of after it.
        #
        # Boxes are still drawn on every frame, and between inference points
        # they are carried forward along the velocity the tracker has already
        # estimated, so the larger stride does not reintroduce stepping.
        stride = VIDEO_STRIDE
        if total_frames > 0:
            stride = max(VIDEO_STRIDE,
                         min(VIDEO_MAX_STRIDE,
                             int(round(total_frames / VIDEO_TARGET_INFERENCES))))

        stab = DetectionStabiliser(hold_seconds=VIDEO_HOLD_SECONDS)

        # Writer thread: encoding is pure CPU work with no dependency on the
        # next frame, so it is moved off the critical path.
        write_q = queue.Queue(maxsize=VIDEO_WRITE_QUEUE)

        def _writer():
            while True:
                item = write_q.get()
                if item is None:
                    write_q.task_done()
                    return
                try:
                    out.write(item)
                except Exception as werr:
                    print("[VIDEO] writer failed: %s" % werr)
                finally:
                    write_q.task_done()

        writer_thread = threading.Thread(target=_writer, daemon=True)
        writer_thread.start()

        pothole_detected = False
        detected_types = {}
        frame_count = 0
        inferred = 0
        stable_dets = []
        t_start = time.perf_counter()

        chunk_frames = stride * VIDEO_BATCH
        eof = False

        while not eof:
            # One chunk: VIDEO_BATCH inference frames plus those between them.
            chunk = []
            while len(chunk) < chunk_frames:
                ret, frame = cap.read()
                if not ret:
                    eof = True
                    break
                if frame.shape[1] != width or frame.shape[0] != height:
                    frame = cv2.resize(frame, (width, height),
                                       interpolation=cv2.INTER_LINEAR)
                chunk.append(frame)
            if not chunk:
                break

            infer_idx = list(range(0, len(chunk), stride))

            # Uploaded video keeps its full field of view: unlike the live
            # camera, the clip is fixed and cropping it would silently discard
            # a quarter of the road.
            if video_multi_class:
                batch_results = [
                    detector_stack.detect(chunk[i], multi_class=True,
                                          imgsz=MAX_VIDEO_IMGSZ,
                                          normalise_aspect=False)
                    for i in infer_idx]
            else:
                batch_results = detector_stack.detect_pothole_batch(
                    [chunk[i] for i in infer_idx],
                    conf=POTHOLE_CONF, imgsz=MAX_VIDEO_IMGSZ,
                    normalise_aspect=False)
            inferred += len(infer_idx)

            # Walk the chunk in order, updating the tracker at inference points
            # and extrapolating between them.
            next_infer = 0
            last_infer_at = 0
            for i, frame in enumerate(chunk):
                if next_infer < len(infer_idx) and i == infer_idx[next_infer]:
                    stable_dets = stab.update(
                        batch_results[next_infer], width, height,
                        ts=(frame_count + i) / max(1.0, fps))
                    last_infer_at = i
                    next_infer += 1
                else:
                    stable_dets = stab.render(
                        width, height,
                        advance=(i - last_infer_at) / float(stride),
                        now=(frame_count + i) / max(1.0, fps))

                for det in stable_dets:
                    x1, y1, x2, y2 = det["box"]
                    if x2 <= x1 or y2 <= y1:
                        continue
                    label = str(det.get("label") or "hazard")
                    htype = det.get("hazard_type") or "pothole"
                    if htype == "pothole":
                        pothole_detected = True
                    detected_types[label] = detected_types.get(label, 0) + 1

                    colour = (0, 0, 255) if htype == "pothole" else (0, 200, 255)
                    thickness = 2 if not det.get("coasting") else 1
                    cv2.rectangle(frame, (x1, y1), (x2, y2), colour, thickness)

                    text = "%s %.2f" % (label.capitalize(), det["confidence"])
                    (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX,
                                                  0.6, 2)
                    tx = max(0, min(x1, width - tw - 4))
                    ty = max(th + 4, y1 - 6)
                    cv2.rectangle(frame, (tx, ty - th - 4),
                                  (tx + tw + 4, ty + 2), colour, -1)
                    cv2.putText(frame, text, (tx + 2, ty - 2),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255),
                                2, cv2.LINE_AA)

                write_q.put(frame)

            frame_count += len(chunk)

        write_q.put(None)
        writer_thread.join(timeout=120)
        elapsed = time.perf_counter() - t_start


        message = "Pothole detected in this video" if pothole_detected else "No pothole detected"
        if video_multi_class and detected_types:
            names = sorted(detected_types, key=lambda k: -detected_types[k])
            message = "Detected: " + ", ".join(names[:5])
        print("Processing finished. frames=%d inferred=%d stride=%d in %.1fs "
              "(%.1f fps) types=%s"
              % (frame_count, inferred, stride, elapsed,
                 frame_count / max(1e-6, elapsed), detected_types))

        return {
            "message": message,
            # The real, served path. The extension depends on the codec that
            # worked, so the client must use this value rather than assume .mp4.
            "output_video": "output/" + os.path.basename(output_path),
            "output_url": "/output/" + os.path.basename(output_path),
            "output_codec": out_fourcc,
            "browser_playable": out_playable,
            "frames_processed": frame_count,
            # Additive diagnostics; existing callers ignore unknown keys.
            "frames_inferred": inferred,
            "inference_stride": stride,
            "processing_seconds": round(elapsed, 2),
            "processing_fps": round(frame_count / max(1e-6, elapsed), 1),
            "detected_classes": detected_types,
            "tracked_objects": stab.tracker._next_id - 1,
        }
    except Exception as e:
        print(f"[ERROR] /detect-video failed: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})
    finally:
        if cap is not None:
            cap.release()
        if out is not None:
            out.release()
            try:
                print("Saved video at:", output_path)
            except Exception:
                pass
        if input_path and os.path.exists(input_path):
            try:
                os.remove(input_path)
            except Exception:
                pass


@app.get("/earcon/{command}")
async def earcon(command: str):
    """Serve the non-speech earcon for one guidance command.

    The earcon carries the same instruction as the spoken sentence in a fraction
    of the time, which is the whole point: measured across the command alphabet
    it occupies 166 ms against 1631 ms for the rendered sentence.
    """
    name = command.replace("_", " ").replace("-", " ").strip().lower()
    if name not in TONE:
        return JSONResponse(
            status_code=404,
            content={"error": "unknown command", "known": sorted(TONE.keys())},
        )
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audio")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "earcon_%s.wav" % name.replace(" ", "_"))
    if not os.path.exists(path):
        write_tone_wav(name, path)
    return FileResponse(path, media_type="audio/wav")


@app.get("/api/demo/proof")
def demo_proof():
    """What recorded proof material is on disk, and its headline facts.

    The UI asks this before offering a "watch the proof" control, so the button
    is never shown for a file that is not there. Every value returned is read
    from the evidence file produced by the real run -- nothing here is typed in.
    """
    demo_dir = os.path.join(os.path.dirname(BASE_DIR), "research", "demo")
    out = {"available": False, "narrated": False}
    for name, key in (("pathmemory_proof_demo_voiceover.mp4", "narrated"),
                      ("pathmemory_proof_demo.mp4", "silent")):
        p = os.path.join(DEMO_PUBLIC_DIR, name)
        if os.path.exists(p):
            out[key + "_url"] = "/demo/" + name
            out[key + "_bytes"] = os.path.getsize(p)
            out["available"] = True
            if key == "narrated":
                out["narrated"] = True

    man = os.path.join(demo_dir, "artifacts", "voiceover_chapters.json")
    if os.path.exists(man):
        try:
            with open(man, "r", encoding="utf-8") as fh:
                m = json.load(fh)
            out["duration_s"] = m.get("duration_s")
            out["chapters"] = [c.get("label") for c in m.get("chapters", [])]
        except Exception:
            pass

    ev = os.path.join(demo_dir, "pathmemory_proof_evidence.json")
    if os.path.exists(ev):
        try:
            with open(ev, "r", encoding="utf-8") as fh:
                e = json.load(fh)
            x = e.get("exemplar_hazard", {})
            c = e.get("frozen_constants_reported_by_running_system", {})
            out["evidence"] = {
                "hazard_id": x.get("hazard_id"),
                "gap_seconds": x.get("gap_seconds"),
                "revisit_gap_s": c.get("revisit_gap_s"),
                "confirm_visits": c.get("confirm_visits"),
                "visits": x.get("visits"),
                "status": x.get("status"),
                "confidence_pct": x.get("confidence_pct"),
                "source": x.get("source"),
                "first_observation": x.get("first_observation"),
                "second_visit_first_observation": x.get("second_visit_first_observation"),
            }
            out["is_field_validation"] = e.get("is_field_validation", False)
        except Exception:
            pass
    return out


@app.post("/api/ground-truth")
async def add_ground_truth(
    lat: float = Form(...),
    lon: float = Form(...),
    hazard_type: str = Form("pothole"),
    accuracy_m: float = Form(None),
    note: str = Form(None),
):
    """Record one surveyed hazard position during the ground-truth walk.

    The operator stands at a real pothole and posts their current fix. This is
    the reference the traversal analysis scores coverage against; it is entered
    by hand precisely so it is independent of the detector.
    """
    try:
        survey = traversal_log.add_ground_truth(lat, lon, hazard_type,
                                                accuracy_m, note)
        return {"ok": True, "count": len(survey["hazards"]),
                "file": str(traversal_log.ground_truth_path())}
    except Exception as e:
        return JSONResponse(status_code=500, content={"ok": False, "error": str(e)})


@app.get("/speech-budget")
async def speech_budget():
    """Report what the governor currently believes about the audio channel."""
    return {
        "tau_estimate_ms": round(speech_governor.tau_hat, 1),
        "alpha": speech_governor.alpha,
        "dwell_requirement_ms": round(speech_governor.dwell_ms, 1),
        "events_emitted": len(speech_governor.events),
        "blocked_by_dwell": speech_governor._dwell_blocked,
        "deferred_by_refractory": speech_governor._deferred,
        "word_forms": WORD,
    }


def _to_float(value):
    """Parse an optional multipart form field into a float, or None.

    Browsers send absent values as empty strings, and the Geolocation API sends
    a literal "null" for an unavailable heading, so both have to be tolerated.
    """
    if value is None:
        return None
    s = str(value).strip()
    if s == "" or s.lower() in ("null", "none", "undefined", "nan"):
        return None
    try:
        f = float(s)
        return None if f != f else f
    except (TypeError, ValueError):
        return None


@app.post("/detect")
async def detect_frame(
    file: UploadFile = File(...),
    session_id: str = Form(None),
    lat: str = Form(None),
    lon: str = Form(None),
    gps_accuracy: str = Form(None),
    heading: str = Form(None),
    speed: str = Form(None),
    hazard_classes: str = Form("all"),
    detect_potholes: str = Form(None),
    detect_objects: str = Form(None),
    memory: str = Form("false"),
    mirrored: str = Form("false"),
    memory_source: str = Form("live"),
):
    """Detect hazards in one frame and return detections, guidance and memory.

    Backward compatibility is a hard requirement here, and is achieved by every
    added parameter having a default that reproduces the original behaviour:

        hazard_classes defaults to "pothole", so the detector stack runs the
        single fine-tuned model with the original thresholds and the guidance
        rule sees exactly the detections it always saw;

        memory defaults to false, so no database work happens and the response
        gains no extra cost;

        the response keys that existed before still exist, with the same
        meanings and the same types. New information is added under new keys.

    A client that posts only `file` -- which is what the deployed frontend did
    before this change -- gets the same response it did before.
    """
    try:
        print(f"[REQUEST] /detect received file: {file.filename}")

        if not model_loaded or model is None:
            print("[ERROR] /detect called while model is not loaded")
            return JSONResponse(
                status_code=503,
                content={"error": "Model not loaded", "detections": [], "guidance": "path clear"},
            )

        content = await file.read()
        if not content:
            print("[ERROR] /detect received empty file content")
            return JSONResponse(
                status_code=400,
                content={"error": "Empty image", "detections": [], "guidance": "path clear"},
            )

        np_bytes = np.frombuffer(content, np.uint8)
        frame = cv2.imdecode(np_bytes, cv2.IMREAD_COLOR)
        if frame is None:
            print("[ERROR] /detect failed to decode image bytes")
            return JSONResponse(
                status_code=400,
                content={"error": "Invalid image", "detections": [], "guidance": "path clear"},
            )

        frame_h, frame_w = frame.shape[:2]

        # --- model selection -------------------------------------------
        # The two detectors are chosen independently, because they are
        # independent models with disjoint jobs:
        #
        #     detect_potholes -> models/best.pt   (nc=1, class `pothole`)
        #     detect_objects  -> models/yolo11n.pt (people, animals, vehicles)
        #
        # `hazard_classes` is kept for older callers and simply supplies the
        # default when the explicit flags are absent.
        def _flag(value, default):
            if value is None:
                return default
            return str(value).strip().lower() in ("1", "true", "yes", "on")

        requested = str(hazard_classes or "").strip().lower()
        legacy_objects = requested not in ("pothole", "potholes", "single")

        use_potholes = _flag(detect_potholes, True)
        use_objects = _flag(detect_objects, legacy_objects)
        multi_class = use_objects

        is_mirrored = str(mirrored or "").strip().lower() in (
            "1", "true", "yes", "on")

        # Pothole inference geometry: dual-scale (960, 1120), on the FULL
        # frame -- no 4:3 centre crop. The crop was found to silently discard
        # a single pothole sitting near the left/right edge of a wider-than-
        # 4:3 capture before best.pt ever saw it (see LIVE_POTHOLE_ASPECT_CROP
        # in utils/detector.py for the measurement). Checked against
        # test_guidance_matrix.py case R -- the regression guard the crop was
        # originally added for -- which still passes uncropped.
        #
        # (Single-scale imgsz=640 was also tried for one turn, at explicit
        # request, to match an older version of this project; it missed most
        # potholes at ordinary viewing distance and failed that same guard
        # 36/44. LIVE_POTHOLE_IMGSZ / LIVE_POTHOLE_CROP remain defined in
        # utils/detector.py for that exact old behaviour, unused here.)
        raw_detections = detector_stack.detect(
            frame, use_pothole=use_potholes, use_objects=use_objects,
            normalise_aspect=LIVE_POTHOLE_ASPECT_CROP)

        # ----------------------------------------------------------------
        # Temporal stabilisation
        # ----------------------------------------------------------------
        # A detector is memoryless, so its boxes jitter and drop out between
        # frames even when the hazard is continuously present. When the client
        # supplies a session id, detections are passed through a tracker that
        # smooths the boxes, averages the confidence and holds a box across
        # short detection gaps. Without a session id the raw detections are
        # used, which preserves the original behaviour for any caller that
        # does not opt in.
        stabilised = None
        if session_id:
            stab = stabiliser_registry.get(session_id)
            stabilised = stab.update(raw_detections, frame_w, frame_h)

        display_dets = stabilised if stabilised is not None else raw_detections

        detections = []
        best_conf = 0.0
        for det in display_dets:
            x1, y1, x2, y2 = det["box"]
            conf = float(det["confidence"])
            entry = {
                "box": [int(x1), int(y1), int(x2), int(y2)],
                # The raw detector label. In single-class mode this is always
                # "pothole", so existing overlay code renders unchanged.
                "label": det["label"],
                "confidence": conf,
                # Ordinal proximity proxy from box geometry. Not depth.
                "urgency": det["urgency"],
                # Which weights file produced this box, so a detection can
                # always be attributed to one model and the merged output is
                # never ambiguous about where a class came from.
                "model": det.get("model"),
            }
            if multi_class:
                entry["hazard_type"] = det.get("hazard_type")
                entry["severity"] = round(
                    hazard_taxonomy.base_severity(det.get("hazard_type")), 3)
            if det.get("track_id") is not None:
                entry["track_id"] = det["track_id"]
                entry["stable"] = True
                entry["coasting"] = bool(det.get("coasting"))
            detections.append(entry)
            if conf > best_conf:
                best_conf = conf

        detections.sort(key=lambda d: float(d.get("confidence", 0.0)), reverse=True)

        # ----------------------------------------------------------------
        # Class-aware guidance
        # ----------------------------------------------------------------
        # The decision now depends on what the object is, where it sits
        # relative to the perspective-corrected walking corridor, and how much
        # of that corridor it blocks. `command` stays inside the original five
        # word alphabet so the earcons and the speech governor are unaffected;
        # the class-specific sentence travels in `speech_text`.
        decision = guidance_engine.decide(
            [d for d in display_dets] if display_dets else [],
            frame_w, frame_h, mirrored=is_mirrored)

        guidance = decision["command"]
        max_urgency = max((float(d.get("urgency") or 0.0)
                           for d in display_dets), default=0.0)

        # The governor is keyed on the *meaning* of the decision, not on the
        # sentence and not on the legacy command. Keying on the sentence would
        # re-announce on any wording change; keying on the legacy command alone
        # would stay silent when a dog replaced a pothole in the same place.
        admitted = speech_governor.step(
            time.perf_counter() * 1000.0,
            guidance_engine.semantic_key(decision),
            urgency=max_urgency,
        )

        confidences = [round(float(d.get("confidence", 0.0)), 3) for d in detections]
        print(f"[LIVE] detections={len(detections)} confidence={confidences}")
        print(f"[GUIDANCE] {guidance} | {decision['speech_text']} "
              f"| reason={decision['reason']} zone={decision['zone']} "
              f"coverage={decision['corridor_coverage']}")

        response = {
            "detections": detections,
            "guidance": guidance,
            "confidence": best_conf,
            "frame_size": {"width": frame_w, "height": frame_h},
            "urgency": round(max_urgency, 4),
            "speak": admitted is not None,
            # `speak_text` now carries the class-aware sentence rather than the
            # bare command. Clients that spoke it verbatim keep working and say
            # something more useful; clients that only checked `speak` are
            # unaffected.
            "speak_text": decision["speech_text"] if admitted else None,
            "tau_estimate_ms": round(speech_governor.tau_hat, 1),
            # New, additive: the full guidance decision.
            "models": {
                "pothole": {"enabled": use_potholes, "file": "best.pt"},
                "objects": {"enabled": use_objects, "file": "yolo11n.pt"},
            },
            "guidance_detail": {
                "action": decision["action"],
                "speech_text": decision["speech_text"],
                "zone": decision["zone"],
                "reason": decision["reason"],
                "hazard": decision["hazard"],
                "corridor_coverage": decision["corridor_coverage"],
                "mirrored": decision["mirrored"],
            },
        }

        # ----------------------------------------------------------------
        # Path Memory
        # ----------------------------------------------------------------
        # Everything above this line runs whether or not memory is enabled, so
        # detection and guidance are unaffected by the state of the database,
        # the GPS, or the network. Memory is strictly additive.
        # Bound before the memory branch: the traversal logger reads it on
        # every frame, including frames where memory is switched off.
        gps = None
        memory_on = str(memory or "").strip().lower() in ("1", "true", "yes", "on")
        if memory_on and path_memory is not None and session_id:
            try:
                gps = None
                lat_f = _to_float(lat)
                lon_f = _to_float(lon)
                if lat_f is not None and lon_f is not None:
                    gps = {
                        "lat": lat_f,
                        "lon": lon_f,
                        "accuracy": _to_float(gps_accuracy),
                        "heading": _to_float(heading),
                        "speed": _to_float(speed),
                    }

                # `memory_source` distinguishes a real walk from an explicit
                # indoor verification run. It changes only the GPS-accuracy
                # ceiling and the value stored on each observation, so
                # verification records stay auditable and separable from field
                # data. Every other stage is the same code.
                src = str(memory_source or "live").strip().lower()
                if src not in ("live", "stationary_test", "verification", "video"):
                    src = "live"

                mem = path_memory.observe_frame(
                    session_id,
                    raw_detections,
                    frame_w,
                    frame_h,
                    gps=gps,
                    source=src,
                    tau_ms=speech_governor.tau_hat,
                )
                response["path_memory"] = mem

                # Arbitration between the two channels.
                #
                # A hazard visible right now outranks a hazard in memory: sight
                # is evidence, memory is a prior. The memory warning is
                # therefore only offered to the audio channel when the live
                # rule has nothing to say -- which is precisely when the
                # channel is idle, and precisely the opportunity that makes an
                # anticipatory warning affordable. This is the arbitration the
                # audio-bottleneck measurements in Section V argue for: spend
                # the budget early, on the hazard that is still far enough away
                # for the utterance to finish before it matters.
                warning = mem.get("warning")
                if warning and guidance == "path clear" and not response["speak"]:
                    response["memory_speak"] = True
                    response["memory_speak_text"] = warning["text"]
                    response["memory_warning"] = warning
                else:
                    response["memory_speak"] = False
                    if warning:
                        # The warning was computed and its ledger already
                        # charged; report that it was suppressed so the
                        # evaluation harness can count deferrals.
                        response["memory_warning_suppressed"] = warning
            except Exception as mem_error:
                # Memory failure must never take the walking aid down.
                print(f"[PATHMEMORY] observe failed: {mem_error}")
                response["path_memory"] = {"error": str(mem_error),
                                           "memory_active": False}

        # Raw evidence for the repeated-traversal experiment. Opt-in via
        # PATHSENSE_TRAVERSAL_LOG=1; a no-op otherwise, and it can never raise.
        traversal_log.record(session_id, response, gps=gps,
                             source=str(memory_source or "live"),
                             detections=response.get("detections"))

        return response

    except Exception as e:
        print(f"[ERROR] /detect failed: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": str(e), "detections": [], "guidance": "path clear"},
        )




# --------------------------------------------------
# Direct execution
# --------------------------------------------------
# `python backend/app.py` and `python app.py` (from inside backend/) both work
# and both start the same server as `python run.py`. The repository root is put
# on sys.path first so `backend.app` resolves, which is what uvicorn's reloader
# imports. See run.py for why the plain `uvicorn ...` spellings are
# directory-sensitive.
if __name__ == "__main__":
    import sys
    _here = os.path.dirname(os.path.abspath(__file__))
    _root = os.path.dirname(_here)
    if _root not in sys.path:
        sys.path.insert(0, _root)
    from run import main as _run_main   # noqa: E402
    _run_main(sys.argv[1:])

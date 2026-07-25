import os
import threading
import uuid
import cv2
import numpy as np

from fastapi import FastAPI, UploadFile, File, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from ultralytics import YOLO

try:
    from .utils.video import process_video
except ImportError:
    from utils.video import process_video


# --------------------------------------------------
# Global status
# --------------------------------------------------
status = {
    "state": "idle",
    "output_url": None,
}

video_thread = None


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


@app.on_event("startup")
def _startup_log():
    print("[BOOT] FastAPI server started on configured host/port")
    print(f"[BOOT] MODEL_PATH exists: {os.path.exists(MODEL_PATH)}")
    print(f"[BOOT] model_loaded: {model_loaded}")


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

        result = {
            "state": status.get("state"),
            "result": status.get("result"),
        }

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
@app.post("/start-video")
def start_video(background_tasks: BackgroundTasks):
    """Start processing using the default sample video (keeps compatibility)."""
    status["state"] = "processing"
    background_tasks.add_task(process_video, status, None)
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
async def detect_video(video: UploadFile = File(...)):
    """Process an uploaded video synchronously and return output video path + message."""
    cap = None
    out = None
    input_path = None
    output_path = os.path.join(OUTPUT_DIR, "output.mp4")

    try:
        print("Video received")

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

        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        out = cv2.VideoWriter(output_path, fourcc, 15.0, (width, height))

        pothole_detected = False
        frame_count = 0

        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break

            frame_count += 1

            # Skip heavy inference on 2 out of every 3 frames for a major speed-up.
            if frame_count % 3 != 0:
                processed_frame = cv2.resize(frame, (width, height), interpolation=cv2.INTER_LINEAR)
                if processed_frame is not None:
                    out.write(processed_frame)
                continue

            frame = cv2.resize(frame, (width, height), interpolation=cv2.INTER_LINEAR)
            resized = cv2.resize(frame, (640, 640), interpolation=cv2.INTER_LINEAR)
            resized = np.ascontiguousarray(resized)
            results = model.predict(resized, conf=0.25, iou=0.5, imgsz=640, verbose=False)

            frame_detections = []
            for res in results:
                if res.boxes is None:
                    continue

                for box in res.boxes:
                    cls_id = int(box.cls[0])
                    conf = float(box.conf[0])
                    label = str(model.names.get(cls_id, cls_id)).lower()
                    if "pothole" not in label:
                        continue

                    x1_r, y1_r, x2_r, y2_r = map(float, box.xyxy[0])
                    sx = width / 640.0
                    sy = height / 640.0
                    x1 = max(0, min(width - 1, int(round(x1_r * sx))))
                    y1 = max(0, min(height - 1, int(round(y1_r * sy))))
                    x2 = max(0, min(width - 1, int(round(x2_r * sx))))
                    y2 = max(0, min(height - 1, int(round(y2_r * sy))))

                    if x2 <= x1 or y2 <= y1:
                        continue

                    x1 = max(0, min(width - 1, x1))
                    x2 = max(0, min(width - 1, x2))
                    y1 = max(0, min(height - 1, y1))
                    y2 = max(0, min(height - 1, y2))

                    if x2 <= x1 or y2 <= y1:
                        continue

                    pothole_detected = True
                    frame_detections.append({
                        "box": [x1, y1, x2, y2],
                        "confidence": round(conf, 3),
                    })

                    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 2)
                    text = f"Pothole {conf:.2f}"
                    cv2.putText(
                        frame,
                        text,
                        (x1, max(20, y1 - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        (255, 255, 255),
                        2,
                        cv2.LINE_AA,
                    )

            print(f"[VIDEO] frame={frame_count} detections={len(frame_detections)} details={frame_detections}")

            if frame is not None:
                out.write(frame)

        message = "Pothole detected in this video" if pothole_detected else "No pothole detected"
        print(f"Processing finished. frames={frame_count}, pothole_detected={pothole_detected}")

        return {
            "message": message,
            "output_video": "output/output.mp4",
            "frames_processed": frame_count,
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


@app.post("/detect")
async def detect_frame(file: UploadFile = File(...)):
    """Run pothole detection on a single frame image and return detections + guidance."""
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

        # Ultralytics handles normalization/letterboxing internally.
        # Tuned for live webcam recall while keeping NMS stable for nearby potholes.
        results = model.predict(
            source=np.ascontiguousarray(frame),
            conf=0.35,
            iou=0.45,
            imgsz=640,
            max_det=500,
            agnostic_nms=False,
            verbose=False,
        )

        detections = []
        center_infos = []
        best_conf = 0.0

        for res in results:
            if res.boxes is None:
                continue

            for box in res.boxes:
                cls_id = int(box.cls[0])
                conf = float(box.conf[0])
                label = str(model.names.get(cls_id, cls_id)).lower()

                if "pothole" not in label:
                    continue

                x1, y1, x2, y2 = map(int, box.xyxy[0])

                # Clamp coords to frame bounds.
                x1 = max(0, min(frame_w - 1, x1))
                x2 = max(0, min(frame_w - 1, x2))
                y1 = max(0, min(frame_h - 1, y1))
                y2 = max(0, min(frame_h - 1, y2))

                if x2 <= x1 or y2 <= y1:
                    continue

                center_x = (x1 + x2) / 2.0

                detections.append(
                    {
                        "box": [x1, y1, x2, y2],
                        "label": "pothole",
                        "confidence": conf,
                    }
                )

                center_infos.append(
                    {
                        "box": [x1, y1, x2, y2],
                        "center_x": center_x,
                        "confidence": conf,
                    }
                )

                if conf > best_conf:
                    best_conf = conf
        # Sort detections by confidence (highest first) for frontend rendering priority.
        detections.sort(key=lambda d: float(d.get("confidence", 0.0)), reverse=True)

        guidance = "path clear"
        selected_info = None

        if center_infos:
            one_third = frame_w / 3.0
            two_third = 2.0 * frame_w / 3.0

            left_side = [d for d in center_infos if d["center_x"] < one_third]
            right_side = [d for d in center_infos if d["center_x"] > two_third]

            # Guidance selection: center-most first, then highest confidence.
            frame_center = frame_w / 2.0
            selected_info = sorted(
                center_infos,
                key=lambda d: (abs(d["center_x"] - frame_center), -d["confidence"]),
            )[0]

            center_x = selected_info["center_x"]

            if left_side and right_side:
                guidance = "pothole ahead"
            elif center_x < one_third:
                guidance = "move right"
            elif center_x > two_third:
                guidance = "move left"
            else:
                guidance = "pothole detected"
        else:
            center_x = None

        confidences = [round(float(d.get("confidence", 0.0)), 3) for d in detections]
        print(f"[LIVE] detections={len(detections)} confidence={confidences}")
        print(f"[DEBUG] detections_count={len(detections)}")
        print(f"[DEBUG] confidences={confidences}")
        print(f"[DEBUG] selected_for_guidance={selected_info}")
        print("Center:", center_x, "Guidance:", guidance)
        print(f"[DETECTIONS] {detections}")
        print(f"[GUIDANCE] {guidance}")

        return {
            "detections": detections,
            "guidance": guidance,
            "confidence": best_conf,
            "frame_size": {"width": frame_w, "height": frame_h},
        }

    except Exception as e:
        print(f"[ERROR] /detect failed: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": str(e), "detections": [], "guidance": "path clear"},
        )



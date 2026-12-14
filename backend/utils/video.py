def process_video(status, input_path):

    import cv2
    import os

    cap = None
    writer = None

    try:

        status["state"] = "processing"
        status["result"] = None

        cap = cv2.VideoCapture(input_path)

        if not cap.isOpened():
            status["state"] = "error"
            status["result"] = "Cannot open video"
            return

        # We'll initialize the writer after reading the first frame to ensure correct frame size
        # Ensure outputs directory exists.
        #
        # This was previously built from os.getcwd() plus a literal "backend",
        # so the output landed in a different place depending on the directory
        # uvicorn was launched from -- and created a spurious backend/backend/
        # tree when launched from inside backend/. Deriving it from this
        # module's own location makes it independent of the launch directory,
        # matching how backend/app.py resolves its paths.
        outputs_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "outputs")
        os.makedirs(outputs_dir, exist_ok=True)

        writer = None
        output_path = None

        pothole_found = False

        try:
            from backend.app import model
        except ImportError:
            from app import model

        frame_count = 0

        while True:

            ret, frame = cap.read()

            if not ret:
                break

            frame_count += 1

            # Initialize writer on first valid frame with correct properties
            if writer is None:
                fps = cap.get(cv2.CAP_PROP_FPS)
                try:
                    fps = float(fps)
                except Exception:
                    fps = 0.0
                if not fps or fps <= 0:
                    fps = 30.0

                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                # Fallback to frame shape if capture props failed
                if width <= 0 or height <= 0:
                    height, width = frame.shape[:2]

                # Same codec fault as /detect-video: "mp4v" resolves to
                # MPEG-4 Part 2 here, which no browser can decode. The
                # extension is chosen by whichever codec actually encodes.
                from . import browser_video
                stem = os.path.splitext(os.path.basename(input_path))[0]
                base = os.path.join(outputs_dir, f"processed_{stem}")
                writer, output_path, _fourcc, _playable = browser_video.open_writer(
                    base, fps, (width, height))

            # Run detection (do not modify detection logic)
            results = model(frame, conf=0.5, verbose=False)

            # Draw bounding boxes on the frame using OpenCV
            try:
                # results can be iterated; use the first result object per-frame
                res = results[0]
                if res.boxes is not None and len(res.boxes) > 0:
                    # boxes as xyxy, conf, cls
                    boxes = res.boxes.xyxy
                    classes = res.boxes.cls
                    confs = res.boxes.conf
                    # Convert torch tensors to numpy if needed
                    import numpy as _np
                    if not isinstance(boxes, _np.ndarray):
                        boxes = boxes.cpu().numpy()
                    if not isinstance(classes, _np.ndarray):
                        classes = classes.cpu().numpy()
                    if not isinstance(confs, _np.ndarray):
                        confs = confs.cpu().numpy()

                    for i, b in enumerate(boxes):
                        x1, y1, x2, y2 = map(int, b[:4])
                        cls_id = int(classes[i]) if len(classes) > i else None
                        conf = float(confs[i]) if len(confs) > i else None
                        label = res.names[cls_id] if (cls_id is not None and cls_id in res.names) else str(cls_id)
                        # Draw rectangle and label
                        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                        if conf is not None:
                            text = f"{label} {conf:.2f}"
                        else:
                            text = f"{label}"
                        cv2.putText(frame, text, (x1, max(y1 - 10, 0)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
                    pothole_found = True if len(boxes) > 0 else pothole_found
            except Exception:
                # If drawing fails, continue and still write original frame
                pass

            # Write the (possibly annotated) frame
            if writer is not None:
                writer.write(frame)

        if pothole_found:
            status["result"] = "pothole_detected"
        else:
            status["result"] = "no_pothole_detected"

        status["state"] = "completed"

    except Exception as e:

        status["state"] = "error"
        status["result"] = str(e)

    finally:

        if cap is not None:
            cap.release()

        if writer is not None:
            writer.release()
            try:
                print("Processed video saved at:", output_path)
            except Exception:
                pass

        print("Processing finished:", status.get("result"))

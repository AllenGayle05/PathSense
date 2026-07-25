from typing import List, Dict


_CLASS_TO_ALERT = {
    "person": "person ahead",
    "car": "car ahead",
    "bicycle": "bicycle ahead",
    "motorbike": "motorbike ahead",
    "motorcycle": "motorcycle ahead",
    "truck": "truck ahead",
    "bus": "bus ahead",
}


def detections_to_alerts(detections: List[Dict]) -> List[str]:
    """Convert detection dicts to human-readable alert strings.

    Input detections: [{"class": str, "confidence": float}, ...]
    Returns unique alerts in order of first occurrence.
    """
    alerts = []
    seen = set()
    for det in detections:
        cls = det.get("class")
        if not cls:
            continue
        alert = _CLASS_TO_ALERT.get(cls, f"{cls} ahead")
        if alert not in seen:
            seen.add(alert)
            alerts.append(alert)
    return alerts
# Decision making logic for PathSense

def decide_guidance(detections: List[Dict], frame_width: int) -> str:
    """
    Decide a single guidance command for the current frame.

    detections: list of dicts with keys including 'box' -> [x1,y1,x2,y2]
    frame_width: width of the video frame in pixels

    Returns one of: 'STOP', 'MOVE_LEFT', 'MOVE_RIGHT', or None
    """
    if not detections:
        return None

    frame_center = float(frame_width) / 2.0
    center_threshold = 0.15 * float(frame_width)
    # box width ratio used as proxy for closeness
    close_box_width_ratio = 0.25

    left_count = 0
    right_count = 0
    center_close = False

    for det in detections:
        bx = det.get("box")
        if not bx or len(bx) < 4:
            continue
        x1, y1, x2, y2 = bx
        cx = (x1 + x2) / 2.0
        box_w = abs(x2 - x1)

        # STOP if centered and close
        if abs(cx - frame_center) <= center_threshold and (box_w / float(frame_width)) >= close_box_width_ratio:
            center_close = True
            break

        if cx < (frame_center - center_threshold):
            left_count += 1
        elif cx > (frame_center + center_threshold):
            right_count += 1

    if center_close:
        return "STOP"

    if left_count > right_count:
        return "MOVE_RIGHT"
    if right_count > left_count:
        return "MOVE_LEFT"

    return None

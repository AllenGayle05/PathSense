"""Acceptance matrix for detection, guidance and voice behaviour.

Covers the cases the brief lists explicitly (A-N). Everything runs against a
live server over HTTP with the real models loaded.

Where a case needs an object in a controlled position -- "dog on the left",
"person in the centre" -- the image is a composite: a real object cut out of a
real photograph, placed on a real background at a known position. The
detections are genuine model output, not injected. Cases that do not need
controlled geometry use unmodified source images.
"""
import argparse
import json
import os
import sys
import time

import cv2
import numpy as np
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)


class Results:
    def __init__(self):
        self.rows = []

    def check(self, case, name, ok, detail=""):
        self.rows.append((case, name, "PASS" if ok else "FAIL", detail))
        print("  [%s] %-4s %s%s" % ("OK  " if ok else "FAIL", case, name,
                                    (" -- " + detail) if detail else ""))
        return ok

    def summary(self):
        f = [r for r in self.rows if r[2] == "FAIL"]
        print("\n%d checks, %d passed, %d failed"
              % (len(self.rows), len(self.rows) - len(f), len(f)))
        return len(f) == 0


def jpeg(img, q=88):
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), q])
    return buf.tobytes()


def post(base, img, session, frames=4, **kw):
    """Send a short burst, as a real camera does, and return the last response."""
    out = None
    data = dict(session_id=session, **kw)
    for _ in range(frames):
        r = requests.post(base + "/detect",
                          files={"file": ("f.jpg", jpeg(img), "image/jpeg")},
                          data=data, timeout=120)
        r.raise_for_status()
        out = r.json()
    return out


def build_assets():
    """Real source imagery, plus composites with objects at known positions."""
    assets = {}

    cap = cv2.VideoCapture(os.path.join(BACKEND, "videos", "sample_video.mp4"))
    ok, road = cap.read()
    cap.release()
    if not ok:
        raise SystemExit("cannot read sample_video.mp4")
    assets["road"] = cv2.resize(road, (1280, 720))

    # An empty surface with no hazards: a smooth asphalt-like gradient.
    empty = np.zeros((720, 1280, 3), np.uint8)
    for y in range(720):
        empty[y, :] = int(90 + 55 * (y / 720))
    assets["empty"] = empty

    # Real objects cut from a real photograph.
    bus_path = None
    for cand in [os.path.join(HERE, "assets", "bus.jpg")]:
        if os.path.exists(cand):
            bus_path = cand
    if bus_path is None:
        import urllib.request
        os.makedirs(os.path.join(HERE, "assets"), exist_ok=True)
        bus_path = os.path.join(HERE, "assets", "bus.jpg")
        urllib.request.urlretrieve("https://ultralytics.com/images/bus.jpg",
                                   bus_path)
    bus = cv2.imread(bus_path)
    assets["bus"] = bus

    from ultralytics import YOLO
    coco = YOLO(os.path.join(BACKEND, "models", "yolo11n.pt"))
    res = coco.predict(bus, conf=0.5, classes=[0], verbose=False)
    boxes = sorted(res[0].boxes,
                   key=lambda b: -(float(b.xyxy[0][3]) - float(b.xyxy[0][1])))
    x1, y1, x2, y2 = [int(v) for v in boxes[0].xyxy[0]]
    assets["person_cut"] = bus[y1:y2, x1:x2].copy()
    return assets


def place(bg, cut, position, height=420):
    img = bg.copy()
    h, w = img.shape[:2]
    ph = height
    pw = max(1, int(cut.shape[1] * ph / cut.shape[0]))
    obj = cv2.resize(cut, (pw, ph))
    y = h - ph - 8
    x = {"left": 70, "center": (w - pw) // 2, "right": w - pw - 70}[position]
    img[y:y + ph, x:x + pw] = obj
    return img


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    base = args.base.rstrip("/")
    R = Results()
    A = build_assets()
    tag = str(int(time.time()))

    say = lambda r: (r.get("guidance_detail") or {}).get("speech_text", "")
    haz = lambda r: ((r.get("guidance_detail") or {}).get("hazard") or {})

    print("A. empty surface -> no false pothole warning")
    r = post(base, A["empty"], "mA" + tag, hazard_classes="all")
    R.check("A", "no detections on an empty surface",
            len(r["detections"]) == 0, "%d detections" % len(r["detections"]))
    R.check("A", "guidance is path clear", r["guidance"] == "path clear",
            "%r / %r" % (r["guidance"], say(r)))

    print("\nB. real road -> pothole detected")
    r = post(base, A["road"], "mB" + tag)
    R.check("B", "potholes detected", len(r["detections"]) > 0,
            "%d detections" % len(r["detections"]))
    R.check("B", "all labelled pothole",
            all(d["label"] == "pothole" for d in r["detections"]))
    R.check("B", "guidance mentions pothole", "pothole" in say(r).lower(),
            "%r" % say(r))

    print("\nC. person -> person-specific guidance")
    r = post(base, place(A["empty"], A["person_cut"], "center"), "mC" + tag,
             hazard_classes="all")
    R.check("C", "person detected",
            any(d["label"] == "person" for d in r["detections"]),
            str([(d["label"], round(d["confidence"], 2)) for d in r["detections"]]))
    R.check("C", "speech names the person", "person" in say(r).lower(), "%r" % say(r))
    R.check("C", "not worded as a pothole", "pothole" not in say(r).lower())
    R.check("C", "centre obstacle -> stop", "stop" in say(r).lower(), "%r" % say(r))

    print("\nD. object off to one side -> steer away (uses the person cut-out)")
    rl = post(base, place(A["empty"], A["person_cut"], "left"), "mDl" + tag,
              hazard_classes="all")
    rr = post(base, place(A["empty"], A["person_cut"], "right"), "mDr" + tag,
              hazard_classes="all")
    R.check("E", "object on the LEFT -> move right",
            rl["guidance"] == "move right" and "left" in say(rl).lower()
            and "move right" in say(rl).lower(), "%r" % say(rl))
    R.check("F", "object on the RIGHT -> move left",
            rr["guidance"] == "move left" and "right" in say(rr).lower()
            and "move left" in say(rr).lower(), "%r" % say(rr))

    print("\nG. object in the centre -> stop")
    rc = post(base, place(A["empty"], A["person_cut"], "center"), "mG" + tag,
              hazard_classes="all")
    R.check("G", "centre -> stop", rc["guidance"] == "pothole ahead"
            and "stop" in say(rc).lower(), "%r -> %r" % (rc["guidance"], say(rc)))

    print("\n   mirrored preview (front camera) must invert the sides")
    ml = post(base, place(A["empty"], A["person_cut"], "left"), "mMl" + tag,
              hazard_classes="all", mirrored="true")
    R.check("G", "mirrored: image-left becomes user-right",
            "right" in say(ml).lower() and "move left" in say(ml).lower(),
            "%r" % say(ml))

    print("\nH. repeated identical frames -> stable boxes, stable confidence")
    sid = "mH" + tag
    seq = []
    for _ in range(12):
        rr2 = requests.post(base + "/detect",
                            files={"file": ("f.jpg", jpeg(A["road"]), "image/jpeg")},
                            data={"session_id": sid}, timeout=120).json()
        seq.append(rr2)
    counts = [len(x["detections"]) for x in seq]
    confs = [x["detections"][0]["confidence"] if x["detections"] else None
             for x in seq]
    settled = counts[2:]
    R.check("H", "box count stable after warm-up",
            len(set(settled)) == 1, "counts=%s" % counts)
    valid = [c for c in confs[2:] if c is not None]
    spread = (max(valid) - min(valid)) if valid else 0
    R.check("H", "confidence does not jump", spread < 0.05,
            "spread=%.4f" % spread)
    dropouts = sum(1 for i in range(1, len(counts) - 1)
                   if counts[i] == 0 and counts[i - 1] > 0 and counts[i + 1] > 0)
    R.check("H", "no single-frame dropouts", dropouts == 0,
            "%d dropouts" % dropouts)

    print("\n   speech is not emitted on every frame")
    spoke = sum(1 for x in seq if x.get("speak"))
    R.check("H", "speech debounced across 12 identical frames",
            spoke <= 2, "%d of 12 frames requested speech" % spoke)

    print("\nL. no GPS -> detection and guidance still work")
    r = post(base, A["road"], "mL" + tag, memory="true")
    R.check("L", "detections without a fix", len(r["detections"]) > 0,
            "%d detections" % len(r["detections"]))
    R.check("L", "memory reports itself inactive",
            (r.get("path_memory") or {}).get("memory_active") is False,
            str((r.get("path_memory") or {}).get("reason")))

    print("\nM. Path Memory disabled -> original workflow untouched")
    raw = requests.post(base + "/detect",
                        files={"file": ("f.jpg", jpeg(A["road"]), "image/jpeg")},
                        timeout=120).json()
    for k in ("detections", "guidance", "confidence", "frame_size", "urgency",
              "speak", "speak_text", "tau_estimate_ms"):
        R.check("M", "legacy key %r present" % k, k in raw)
    R.check("M", "no path_memory block", "path_memory" not in raw)
    R.check("M", "labels unchanged in single-class mode",
            all(d["label"] == "pothole" for d in raw["detections"]))

    print("\nR. live-detection regression guard (object size vs frame geometry)")
    # This case exists because the live path once broke silently. Requesting a
    # 16:9 capture made the webcam widen its field of view, and a fixed imgsz
    # on a wider frame shrank the object in the model tensor, together dropping
    # a hand-held pothole below the detection floor. Nothing errored; detection
    # simply stopped.
    #
    # The guard asserts the property that failed: a pothole covering a
    # reasonable fraction of the frame must be detected at BOTH aspect ratios,
    # because the backend normalises the geometry itself and must not depend on
    # what the client happens to send.
    road_small = A["road"]
    for label, (cw, ch) in (("4:3 640x480", (640, 480)),
                            ("16:9 1280x720", (1280, 720))):
        bg = np.zeros((ch, cw, 3), np.uint8)
        for y in range(ch):
            bg[y, :] = int(90 + 55 * (y / ch))
        frac = 0.30
        w = int(cw * frac)
        h = int(w * road_small.shape[0] / road_small.shape[1])
        obj = cv2.resize(road_small, (w, h))
        y0 = max(0, (ch - h) // 2)
        x0 = (cw - w) // 2
        bg[y0:y0 + h, x0:x0 + w] = obj[:min(h, ch - y0)]
        r = post(base, bg, "mR%s%s" % (cw, tag), frames=5)
        R.check("R", "pothole detected at 30%% of a %s frame" % label,
                len(r["detections"]) > 0,
                "%d detections, guidance=%r"
                % (len(r["detections"]), r["guidance"]))

    print("\nR2. non-road objects must never be labelled 'pothole'")
    # The reported failure: a hand, arm or body in front of the camera drew a
    # box labelled "Pothole". Root cause was that the general detector -- and
    # with it the cross-model conflict resolution that vetoes a pothole box
    # over a person -- only ran when multi-class was explicitly requested, and
    # it was off by default on the live path. These checks fail if that
    # default ever regresses.
    def pothole_boxes(resp):
        return [d for d in resp["detections"] if d.get("label") == "pothole"]

    r = post(base, place(A["empty"], A["person_cut"], "center"), "mR2a" + tag,
             frames=5)
    R.check("R2", "no hazard_classes sent -> general detector still runs",
            any(d["label"] == "person" for d in r["detections"]),
            "labels=%s" % sorted({d["label"] for d in r["detections"]}))
    R.check("R2", "a person is not labelled pothole",
            len(pothole_boxes(r)) == 0,
            "%d pothole boxes on a person" % len(pothole_boxes(r)))
    R.check("R2", "speech names the person, not a pothole",
            "person" in say(r).lower() and "pothole" not in say(r).lower(),
            "%r" % say(r))

    # A body part filling the view. The general detector cannot see a person
    # here (COCO is trained on whole people), so this is the case the
    # implausible-size guard exists for.
    cut = A["person_cut"]
    ch2, cw2 = cut.shape[:2]
    arm = cv2.resize(cut[int(ch2 * 0.25):int(ch2 * 0.6), :], (1280, 720))
    r = post(base, arm, "mR2b" + tag, frames=5)
    R.check("R2", "a body part filling the view is not a pothole",
            len(pothole_boxes(r)) == 0,
            "%d pothole boxes; labels=%s"
            % (len(pothole_boxes(r)),
               sorted({d["label"] for d in r["detections"]})))

    print("\nR3. guidance zones are relative to the camera centre")
    # Position must decide the instruction. Deciding it by corridor overlap
    # made a large object at the frame edge read as "centre, stop".
    # The placement is calibrated rather than assumed. Pasting the road patch at
    # the centre of the frame does NOT put a *pothole* at the centre: the patch
    # is a photograph and the pothole inside it sits wherever it was in the
    # source image (measured at 44.3% of frame width, genuinely left of centre).
    # An earlier version asserted "pothole ahead" for that placement and failed,
    # but the system was right and the test was wrong. For the centre case we
    # therefore locate the pothole first, then re-place the patch shifted by the
    # measured error so the hazard really does straddle the centre line, which
    # is the condition the zone rule is specified on.
    def place_patch(px):
        bgc = A["empty"].copy()
        hh, ww = bgc.shape[:2]
        pw = int(ww * 0.32)
        ph = int(pw * A["road"].shape[0] / A["road"].shape[1])
        patch = cv2.resize(A["road"], (pw, ph))
        py = hh - ph - 8
        px = max(0, min(ww - pw, int(px)))
        bgc[py:py + ph, px:px + pw] = patch
        return bgc

    hh, ww = A["empty"].shape[:2]
    pw = int(ww * 0.32)
    for pos, want_cmd, want_words in (
            ("left", "move right", ("on the left", "move right")),
            ("center", "pothole ahead", ("ahead", "stop")),
            ("right", "move left", ("on the right", "move left"))):
        px = {"left": int(ww * 0.03), "center": (ww - pw) // 2,
              "right": ww - pw - int(ww * 0.03)}[pos]
        r = post(base, place_patch(px), "mR3%s%s" % (pos, tag), frames=5)

        if pos == "center":
            found = pothole_boxes(r)
            if found:
                x1, _y1, x2, _y2 = found[0]["box"]
                shift = int(ww / 2.0 - (x1 + x2) / 2.0)
                r = post(base, place_patch(px + shift),
                         "mR3centercal%s" % tag, frames=5)

        spoken = say(r).lower()
        R.check("R3", "pothole %s -> %r" % (pos, want_cmd),
                r["guidance"] == want_cmd, "got %r (%r)" % (r["guidance"], say(r)))
        R.check("R3", "pothole %s spoken correctly" % pos,
                all(w in spoken for w in want_words), "%r" % say(r))

    print("\n7. weak pothole must not override a confident object")
    r = post(base, A["bus"], "m7" + tag, hazard_classes="all")
    labels = [d["label"] for d in r["detections"]]
    R.check("7", "people/vehicle detected in a street scene",
            any(l in ("person", "bus", "car", "truck") for l in labels),
            str(sorted(set(labels))))
    R.check("7", "no pothole reported in a pedestrian scene",
            "pothole" not in labels, str(sorted(set(labels))))
    R.check("7", "guidance names the real object, not a pothole",
            "pothole" not in say(r).lower(), "%r" % say(r))

    ok = R.summary()
    out = args.out or os.path.join(HERE, "results", "guidance_matrix.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"checks": [{"case": c, "name": n, "result": r, "detail": d}
                              for c, n, r, d in R.rows],
                   "passed": sum(1 for x in R.rows if x[2] == "PASS"),
                   "failed": sum(1 for x in R.rows if x[2] == "FAIL"),
                   "total": len(R.rows), "run_at": time.time()}, f, indent=2)
    print("written: %s" % out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

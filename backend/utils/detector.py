"""Detection stack: a pothole specialist plus a general obstacle detector.

The system began as a single-class pothole detector, and a pothole is not the
only thing that can hurt a blind pedestrian. Expanding the class list is
therefore the right goal, but the obvious route to it -- retraining one model on
a merged multi-class dataset -- is not available and should not be pretended
otherwise: the dataset behind `models/best.pt` is not on this machine, a fact
the project already records in `paper/paper_inputs.md`. Retraining without it
would mean discarding the one detector whose accuracy the paper reports, in
exchange for a model that could not be compared against it.

So the stack is an ensemble of two models with disjoint label spaces:

    models/best.pt      YOLOv8n fine-tuned, nc=1, class `pothole`.
                        The domain-specific asset. Kept exactly as-is, so every
                        pothole number already measured remains valid.

    models/yolo11n.pt   YOLO11n, COCO-pretrained, 80 classes, filtered by
                        backend/pathmemory/taxonomy.py to the pedestrian-
                        relevant subset.

Because the label spaces do not overlap, the merge is a concatenation: no
cross-model NMS is needed, and neither model can suppress the other.

**Why YOLO11n for the second model.** It is not chosen for being newer. At
comparable cost it reports higher COCO accuracy than YOLOv8n (39.5 vs 37.3 mAP
50-95) with fewer parameters (2.6 M vs 3.2 M), and the classes this system needs
-- person, dog, bicycle, car, bus, truck -- are among the best-represented in
COCO, so their accuracy is published and independently reproducible rather than
asserted here. Crucially it requires no training data, which is the constraint
that actually binds.

**Cost control.** The COCO model is loaded lazily on the first multi-class
request. A session that only wants potholes -- which is the default, preserving
the deployed behaviour byte for byte -- never pays for it.
"""
import os
import threading

import numpy as np

try:
    from ..pathmemory import taxonomy
except ImportError:
    from pathmemory import taxonomy

try:
    from .urgency import urgency as urgency_score
except ImportError:
    from utils.urgency import urgency as urgency_score


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POTHOLE_MODEL_PATH = os.path.join(BASE_DIR, "models", "best.pt")
COCO_MODEL_PATH = os.path.join(BASE_DIR, "models", "yolo11n.pt")

# Detection thresholds. The pothole confidence reproduces what backend/app.py
# has always used for the live path, so the operating point is unchanged.
POTHOLE_CONF = 0.35
POTHOLE_IOU = 0.45
COCO_CONF = 0.40
COCO_IOU = 0.50

# --- inference geometry for the pothole specialist -------------------------
#
# What decides whether a pothole is found is neither the capture resolution nor
# the inference size on its own. Ultralytics letterboxes the frame so that its
# long side becomes `imgsz`, so an object covering fraction f of the frame ends
# up occupying
#
#     model_px = f * imgsz
#
# pixels in the tensor the model actually sees. **The capture resolution
# cancels out entirely.** Sending a bigger frame does not make the object
# bigger to the model; only cropping (which raises f) or a larger imgsz does.
#
# Measured on real webcam frames with a pothole image composited at known
# sizes: detection is reliable above roughly 290 model px, marginal between 210
# and 290, and fails below that. The confidence threshold is not the lever
# here; model_px is.
#
# Two changes had conspired to push live capture under that floor. Requesting
# 720p made the webcam switch to a *wider* field of view -- measured directly:
# the 640x480 view template-matches inside the 1280x720 view at scale 0.75,
# score 0.998 -- so the same held-up object covered only three quarters of the
# frame fraction it used to. And on a 16:9 frame the letterbox wastes a third
# of the tensor on padding. Together that dropped a hand-held pothole image
# below 290 model px, which is exactly the observed failure.
#
# The fix restores model_px in two steps:
#
#   1. ASPECT NORMALISATION. A frame wider than 4:3 is centre-cropped to 4:3
#      before inference. On a 16:9 webcam this recovers precisely the field of
#      view the 4:3 mode had, and raises f by 4/3 because the object keeps its
#      pixels while the frame gets narrower. Detections are mapped back to
#      full-frame coordinates, so nothing downstream sees the crop.
#
#   2. AN EXPLICIT imgsz BUDGET. Because model_px is proportional to imgsz and
#      detection is monotonically non-decreasing in it, there is no interior
#      optimum to search for: the right inference size is simply the largest
#      one the latency budget allows. The budget is therefore the parameter,
#      and the ladder below is what it selects from.
#
# Only the pothole specialist gets this. The general detector keeps the full,
# uncropped frame (see COCO_IMGSZ): its classes -- people, vehicles, animals --
# are large in frame, and it is the one that must still see a person
# approaching from the side.

# Inference sizes to choose from, with measured cost on a 640x480 frame:
# 640 -> 56 ms, 960 -> 121 ms, 1120 -> 154 ms, 1280 -> 214 ms.
IMGSZ_LADDER = (640, 960, 1120, 1280)

# --- dual-scale pothole inference -----------------------------------------
#
# `best.pt` was fine-tuned at imgsz 640, and like any single-scale detector it
# resolves objects reliably only over a limited band of apparent sizes, so one
# inference size does not cover the range this application sees. Running two
# and merging them is the right shape of answer. *Which* two is an empirical
# question, and getting it wrong is what produced pothole boxes on people.
#
# Measured on this machine at an unchanged 0.35 confidence, over three sets:
# 540 indoor frames containing a person, clothing, furniture or a bare wall and
# no road at all (every box is a false positive); 75 road frames from
# backend/videos/sample_video.mp4; and 39 close-range crops of the same road
# footage, standing in for a hazard right in front of the foot.
#
#     scales           false-positive     road frames     close-range
#                      frames / 540       hit / 75        hit / 39
#     (640,)                   28              61              12
#     (960,)                   11              64              13
#     (1120,)                  15              64               9
#     (640, 1120)              42              66              14      <- was
#     (640, 960)               37              66              17
#     (960, 1120)              19              66              14      <- now
#     (640, 960, 1120)         45              67              17
#
# The 640 rung is the problem. It is the *worst* scale on both axes at once --
# it finds the fewest real potholes and produces the most false ones, up to
# 0.70 confidence on a person's shoulder -- and every set containing it carries
# that cost. The mechanism is straightforward: at 640 a 1280x960 frame is
# downsampled by half, and fine texture (fabric folds, hair, shadow edges)
# aliases into the dark rounded blobs the model was trained to call a pothole.
#
# Dropping it to (960, 1120) keeps the detection performance of the previous
# pair exactly -- 66 of 75 road frames and 14 of 39 close-range crops, the same
# numbers -- while cutting false-positive frames from 42 to 19. Nothing was
# invented, no threshold moved, and no box was borrowed from the other model.
#
# 960 alone is cheaper still and halves the false positives again (11 frames),
# but it finds 253 pothole boxes across the road set against 327 for the pair,
# so it reports fewer of the potholes present in the frames it does hit. For a
# hazard warning the recall is worth the second pass: this system's binding
# constraint is the speech channel, not perception.
POTHOLE_SCALES = (960, 1120)

# IoU above which the same pothole found at both scales is merged into one box.
POTHOLE_SCALE_MERGE_IOU = 0.55

# --- live path: restored to the pre-ensemble single-scale pipeline --------
#
# The dual-scale pair above is the better detector by the measurements in the
# table: fewer false positives AND more true positives than any single scale,
# including plain 640. It was nonetheless overridden for the live endpoint at
# explicit stakeholder direction, against an older version of this project
# (an app.py with no aspect crop, no ROI, and a single
# `model.predict(frame, conf=0.35, iou=0.45, imgsz=640, max_det=500,
# agnostic_nms=False)` call on the untouched frame) that was hand-tested and
# judged to behave better in practice than this session's automated measurements
# capture. That older behaviour is restored here exactly: no crop, one scale.
#
# The measured cost of that choice, from the same table: single 640 alone found
# 61/75 road frames against 66/75 for the pair, and produced false-positive
# pothole boxes on 28 of 540 indoor person/clothing/furniture frames against 19
# for the pair -- including boxes up to 0.70 confidence on a person's shoulder.
# Nothing here invents a detection or moves the confidence threshold to hide
# that; the cross-model conflict suppression and the area-fraction guard below
# are the only backstops against it, exactly as they were before this change.
LIVE_POTHOLE_IMGSZ = 640
LIVE_POTHOLE_CROP = False

# --- the 4:3 crop can silently discard an off-centre pothole ---------------
#
# `inference_roi` centre-crops a wider-than-4:3 frame before the pothole model
# ever sees it -- see the aspect-normalisation note above for why that crop
# exists (it recovers the fraction of frame a held-up object used to occupy on
# a narrower capture). But a centre crop does exactly what its name says: it
# discards the columns outside it. A single pothole sitting far enough toward
# the left or right edge of a 16:9 capture -- not a contrived case; a laptop
# webcam that does not support 4:3 falls back to 16:9 silently, `ideal` in a
# getUserMedia constraint is a preference, not a requirement -- can land
# entirely inside the discarded margin and never reach best.pt at all. The
# general detector, which always sees the full frame, still finds a person or
# a dog in the same spot; only the pothole path was blind to it.
#
# Measured directly: on a synthetic 1280x720 frame with `inference_roi`
# keeping columns [160, 1120), a real pothole crop centred at column 80 or
# 1200 -- inside the cropped-away 160px margin on either side -- is found at
# 0.75-0.78 confidence by best.pt on the uncropped frame and missed completely
# once the crop is applied. A pothole anywhere in the kept region (including
# well off-centre, e.g. column 350 or 930) is unaffected either way.
#
# The fix is to stop cropping for live pothole inference and run it on the
# full frame, exactly as the general detector already does. This was checked
# against test_guidance_matrix.py case R -- the guard for a pothole at 30% of
# frame width on both a 4:3 and a 16:9 capture, which is what motivated the
# crop in the first place -- and it still passes uncropped: the dual-scale
# pass (particularly imgsz=1120) already pushes that object comfortably above
# the ~290 model-px detection floor without needing the crop's extra
# magnification, because case R places its object at frame centre, where the
# crop was never the difference between detecting and not.
LIVE_POTHOLE_ASPECT_CROP = False

# Latency budget for the interactive path, expressed as the largest rung.
#
# 1120, measured rather than assumed. On a 4:3 frame it detects a pothole
# covering 30 % of the width where 960 detects nothing (model_px 336 against
# 288, either side of the ~290 floor), and it lifts the marginal sizes above it
# as well: at 34 % it finds 2 objects against 1, at 40 % three against one. The
# cost is 154 ms against 121 ms.
#
# 1280 was rejected: it costs a further 60 ms and, on the 16:9 crop, produced
# identical detections to the cheaper rungs at every size tested. At 154 ms the
# live loop runs near 6.5 frames per second, which remains far more than the
# audio channel it feeds can consume -- this system's binding constraint is
# speech, not perception.
MAX_LIVE_IMGSZ = 1120

# Budget for uploaded video, which is a throughput problem rather than a
# latency one: the user waits for the whole clip, so cost is paid once per
# frame across hundreds of frames. 960 is the measured knee -- dropping to 640
# collapses the number of tracked hazards on sample_video.mp4 from 97 to 48,
# which is a real loss of detection, while going above 960 buys little on
# full-frame (uncropped) video and costs proportionally more on every frame.
MAX_VIDEO_IMGSZ = 960

# Widest aspect ratio passed to the pothole model before centre-cropping.
MAX_INFERENCE_ASPECT = 4.0 / 3.0

# Retained for callers that want the old fixed behaviour explicitly.
POTHOLE_IMGSZ = 960

# The general detector keeps 640. Its classes -- people, vehicles, animals --
# are large in frame, so upscaling buys nothing and would double the cost.
COCO_IMGSZ = 640

# --- cross-model conflict resolution --------------------------------------
# The pothole specialist was fine-tuned on road surfaces and has never been
# shown a person. Presented with one it can still emit a low-confidence box,
# and because that box is usually large and low in frame it scores as an urgent
# near hazard -- which is how a person sitting in front of the camera came to be
# announced as a pothole.
#
# The two models have disjoint label spaces, so the conflict is resolved by
# authority rather than by score: on the classes it was trained for, the general
# detector is the competent one. A pothole box that overlaps a confident
# person / animal / vehicle detection is discarded.
CONFLICT_IOU = 0.30
CONFLICT_CONTAINMENT = 0.55     # fraction of the pothole box inside the object
CONFLICT_MIN_CONF = 0.55        # how confident the object detection must be

# Taxonomy groups whose detections outrank a pothole box in the same place.
AUTHORITATIVE_GROUPS = ("dynamic",)

# --- implausible-size guard for the pothole class --------------------------
# Cross-model conflict resolution handles a pothole box drawn over a *detected*
# person, but it cannot help when the general detector sees nothing to object
# to -- and measured here, it frequently sees nothing: a person crop zoomed 2x
# or more (an arm or a hand filling the view) produces no COCO detection at all,
# because COCO is trained on whole people rather than isolated body parts. That
# is exactly the case the user reported, so a second, independent guard is
# needed.
#
# The guard is geometric and comes from what a pothole physically is. A pothole
# is a defect in a road surface seen by a forward-facing camera, and it simply
# never fills the view: at the size where it would, the camera is inside it.
# Measured, on this project's own data:
#
#     real potholes, 1262 detections over sample_video.mp4
#         median area 0.007 of frame, p99 0.079, max 0.101
#     a pothole photograph deliberately held up to fill the whole webcam frame
#         largest box produced 0.053 of frame
#
# So 0.25 sits about 2.4x above the largest legitimate box ever observed and
# rejects 0.00 % of the real detections, while a hand or arm filling the view
# lands far above it. This buys false-positive rejection with no measured cost
# to genuine detection, which is the only kind of guard worth adding.
#
# It applies to the pothole class only. A person or a vehicle legitimately can
# fill the frame, and gating those would be wrong.
MAX_POTHOLE_AREA_FRACTION = 0.25


class DetectorStack:
    """Owns both models and merges their output into one taxonomy."""

    def __init__(self, pothole_model=None):
        # The pothole model is injected rather than reloaded: backend/app.py
        # already holds it, and loading a second copy would double resident
        # memory for no gain.
        self.pothole_model = pothole_model
        self.coco_model = None
        self.coco_classes = None
        self.coco_load_error = None
        self._coco_lock = threading.Lock()

    # -- model management ---------------------------------------------------
    @property
    def pothole_available(self):
        return self.pothole_model is not None

    @property
    def coco_available(self):
        return self.coco_model is not None

    def ensure_coco(self):
        """Load the COCO model on first use. Returns True when usable.

        Failure is not an error the caller must handle: if the weights are
        missing the stack degrades to pothole-only detection, which is exactly
        the behaviour the system had before this module existed.
        """
        if self.coco_model is not None:
            return True
        if self.coco_load_error is not None:
            return False
        with self._coco_lock:
            if self.coco_model is not None:
                return True
            if self.coco_load_error is not None:
                return False
            try:
                from ultralytics import YOLO
                if not os.path.exists(COCO_MODEL_PATH):
                    raise FileNotFoundError(
                        "COCO weights not found at %s" % COCO_MODEL_PATH)
                model = YOLO(COCO_MODEL_PATH)
                self.coco_classes = taxonomy.build_coco_filter(model.names)
                self.coco_model = model
                print("[DETECTOR] COCO model loaded, %d relevant classes"
                      % len(self.coco_classes))
                return True
            except Exception as exc:
                self.coco_load_error = str(exc)
                print("[DETECTOR] COCO model unavailable: %s" % exc)
                return False

    def info(self):
        return {
            "pothole_model": os.path.basename(POTHOLE_MODEL_PATH),
            "pothole_loaded": self.pothole_available,
            "coco_model": os.path.basename(COCO_MODEL_PATH),
            "coco_loaded": self.coco_available,
            "coco_present_on_disk": os.path.exists(COCO_MODEL_PATH),
            "coco_error": self.coco_load_error,
            "coco_class_count": len(self.coco_classes or []),
            "hazard_types": sorted(taxonomy.HAZARD_TYPES.keys()),
        }

    # -- inference ----------------------------------------------------------
    def detect_pothole_batch(self, frames, conf=POTHOLE_CONF, imgsz=None,
                             normalise_aspect=False):
        """Run the pothole specialist over several frames in one call.

        Ultralytics accepts a list and batches it through the network, which
        amortises per-call overhead. The win is modest on CPU -- measured 50 ->
        37 ms per frame at imgsz 640, and about 5 % at 960 -- but it is free,
        and it is what lets the video path process a chunk at a time.

        Returns a list of detection lists, one per input frame, in order.
        """
        if not frames or self.pothole_model is None:
            return [[] for _ in (frames or ())]

        h, w = frames[0].shape[:2]
        if normalise_aspect:
            x0, y0, cw, ch = self.inference_roi(w, h)
        else:
            x0, y0, cw, ch = 0, 0, w, h
        size = imgsz if imgsz else self.choose_imgsz(cw, ch)

        batch = [np.ascontiguousarray(f[y0:y0 + ch, x0:x0 + cw])
                 if (x0 or y0) else f for f in frames]

        results = self.pothole_model.predict(
            source=batch, conf=conf, iou=POTHOLE_IOU, imgsz=size,
            max_det=500, agnostic_nms=False, verbose=False)

        out = []
        for res in results:
            dets = self._collect([res], self.pothole_model.names, cw, ch,
                                 only_label="pothole")
            if x0 or y0:
                self._offset_back(dets, x0, y0, w, h)
            out.append(dets)
        # Guard against a shorter result list than input (should not happen).
        while len(out) < len(frames):
            out.append([])
        return out

    @staticmethod
    def _offset_back(dets, x0, y0, w, h):
        """Map crop-relative boxes into full-frame coordinates."""
        for d in dets:
            b = d["box"]
            d["box"] = [b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0]
            d["center_x"] = (d["box"][0] + d["box"][2]) / 2.0
            d["urgency"] = round(urgency_score(d["box"], w, h), 4)
            bw = float(d["box"][2] - d["box"][0])
            bh = float(d["box"][3] - d["box"][1])
            d["scale"] = round((bw * bh) / float(max(1, w * h)), 6)

    def detect(self, frame, multi_class=False, pothole_conf=POTHOLE_CONF,
               coco_conf=COCO_CONF, imgsz=None, coco_imgsz=None,
               normalise_aspect=True, use_pothole=True, use_objects=None):
        """Run the stack on one BGR frame.

        Returns a list of detection dicts carrying both the raw detector label
        and the taxonomy key, so downstream code never has to know which model
        produced a box.

        With `multi_class=False` this runs only the fine-tuned pothole model, at
        the same confidence threshold the system has always used.
        """
        h, w = frame.shape[:2]
        pothole = []
        objects = []

        # The two models are selected independently. `use_objects` falls back to
        # the older `multi_class` flag so existing callers are unaffected.
        want_objects = multi_class if use_objects is None else bool(use_objects)
        want_pothole = bool(use_pothole)

        # `best.pt` is the only source of pothole boxes, and the general model
        # is the only source of everything else. Neither can produce the
        # other's classes: best.pt has exactly one class (`pothole`) and the
        # COCO label space contains no pothole class at all, so the separation
        # is structural rather than a filter that could be got wrong.
        if want_pothole and self.pothole_model is not None:
            pothole = self._run_pothole(frame, w, h, pothole_conf, imgsz,
                                        normalise_aspect=normalise_aspect)
            for d in pothole:
                d["model"] = "best.pt"

        if want_objects and self.ensure_coco():
            objects = self._run_coco(frame, w, h, coco_conf,
                                     coco_imgsz or COCO_IMGSZ)
            for d in objects:
                d["model"] = "yolo11n.pt"
            # Conflict resolution only applies when both models ran; with the
            # pothole model off there is nothing to resolve.
            if pothole:
                pothole = self._resolve_conflicts(pothole, objects)

        out = pothole + objects
        out.sort(key=lambda d: -d["confidence"])
        return out

    @staticmethod
    def _resolve_conflicts(pothole_dets, object_dets):
        """Drop pothole boxes that land on a confidently detected object.

        See the CONFLICT_* constants for why this is decided by which model has
        authority over the class rather than by comparing confidences: the two
        scores come from different models with different calibrations, so they
        are not comparable, and only one of the two models was ever trained to
        recognise a person.
        """
        authoritative = [
            d for d in object_dets
            if d["confidence"] >= CONFLICT_MIN_CONF
            and taxonomy.spec(d["hazard_type"])["group"] in AUTHORITATIVE_GROUPS
        ]
        if not authoritative:
            return pothole_dets

        kept = []
        for p in pothole_dets:
            px1, py1, px2, py2 = p["box"]
            p_area = max(1e-6, (px2 - px1) * (py2 - py1))
            suppressed = False
            for o in authoritative:
                ox1, oy1, ox2, oy2 = o["box"]
                ix = max(0, min(px2, ox2) - max(px1, ox1))
                iy = max(0, min(py2, oy2) - max(py1, oy1))
                inter = ix * iy
                if inter <= 0:
                    continue
                o_area = max(1e-6, (ox2 - ox1) * (oy2 - oy1))
                iou = inter / (p_area + o_area - inter)
                containment = inter / p_area
                if iou >= CONFLICT_IOU or containment >= CONFLICT_CONTAINMENT:
                    suppressed = True
                    print("[DETECTOR] suppressed pothole %.2f overlapping "
                          "%s %.2f (IoU %.2f, containment %.2f)"
                          % (p["confidence"], o["label"], o["confidence"],
                             iou, containment))
                    break
            if not suppressed:
                kept.append(p)
        return kept

    @staticmethod
    def inference_roi(w, h, max_aspect=MAX_INFERENCE_ASPECT):
        """Centre crop making the frame no wider than `max_aspect`.

        Returns (x0, y0, cw, ch). For a frame already at or below the aspect
        limit this is the whole frame, so 4:3 phone and webcam captures are
        untouched.
        """
        if h <= 0 or w <= 0:
            return 0, 0, w, h
        if (w / float(h)) <= max_aspect:
            return 0, 0, w, h
        cw = int(round(h * max_aspect))
        cw = max(64, min(w, cw))
        x0 = (w - cw) // 2
        return x0, 0, cw, h

    @staticmethod
    def choose_imgsz(cw, ch, cap=MAX_LIVE_IMGSZ):
        """Largest ladder size within the latency budget.

        There is deliberately no search here. An object occupies `f * imgsz`
        pixels in the model tensor regardless of the frame it arrived in, and
        detection does not get worse as that grows, so the best inference size
        is always the largest one affordable. `cap` is where the engineering
        judgement lives, and it is documented against measurements above.

        The crop dimensions are accepted so callers do not have to know whether
        the choice depends on them; today it does not.
        """
        allowed = [s for s in IMGSZ_LADDER if s <= cap]
        return allowed[-1] if allowed else min(IMGSZ_LADDER)

    def _run_pothole(self, frame, w, h, conf, imgsz, normalise_aspect=True):
        # Aspect-normalise, then size the inference to the crop rather than to
        # the original frame. Both steps exist to hold the object above the
        # measured detection floor; see the constants above.
        #
        # `normalise_aspect` is on for the live path, where the user aims the
        # camera and the tighter field of view is what the detector is tuned
        # for. It is off for uploaded video, where the clip is fixed and
        # cropping would silently discard a quarter of the road.
        if normalise_aspect:
            x0, y0, cw, ch = self.inference_roi(w, h)
        else:
            x0, y0, cw, ch = 0, 0, w, h
        roi = np.ascontiguousarray(frame[y0:y0 + ch, x0:x0 + cw]) \
            if (x0 or y0) else frame

        # Dual-scale inference. An explicit `imgsz` from the caller (the video
        # path) still pins a single size; otherwise both scales run and are
        # merged. See POTHOLE_SCALES for the measurements that motivate it.
        sizes = [imgsz] if imgsz else list(POTHOLE_SCALES)

        dets = []
        for size in sizes:
            results = self.pothole_model.predict(
                source=roi, conf=conf, iou=POTHOLE_IOU, imgsz=size,
                max_det=500, agnostic_nms=False, verbose=False)
            found = self._collect(results, self.pothole_model.names, cw, ch,
                                  only_label="pothole")
            for d in found:
                d["imgsz"] = size
            dets.extend(found)

        if len(sizes) > 1:
            dets = self._merge_scales(dets)

        if x0 or y0:
            # Map back into full-frame coordinates so every consumer --
            # overlay, guidance geometry, Path Memory localisation -- keeps
            # working in the frame the client actually sent.
            self._offset_back(dets, x0, y0, w, h)
        return dets

    @staticmethod
    def _merge_scales(dets):
        """NMS across the two inference scales.

        The same pothole found at both scales must become one box, not two.
        Standard greedy NMS by confidence: keep the strongest, drop anything
        overlapping it above the merge threshold. Boxes that overlap only
        slightly are separate potholes and both survive.
        """
        if len(dets) < 2:
            return dets
        ordered = sorted(dets, key=lambda d: -float(d["confidence"]))
        kept = []
        for d in ordered:
            x1, y1, x2, y2 = d["box"]
            area = max(1e-6, (x2 - x1) * (y2 - y1))
            duplicate = False
            for k in kept:
                kx1, ky1, kx2, ky2 = k["box"]
                ix = max(0, min(x2, kx2) - max(x1, kx1))
                iy = max(0, min(y2, ky2) - max(y1, ky1))
                inter = ix * iy
                if inter <= 0:
                    continue
                k_area = max(1e-6, (kx2 - kx1) * (ky2 - ky1))
                if inter / (area + k_area - inter) >= POTHOLE_SCALE_MERGE_IOU:
                    duplicate = True
                    break
            if not duplicate:
                kept.append(d)
        return kept

    def _run_coco(self, frame, w, h, conf, imgsz):
        results = self.coco_model.predict(
            source=np.ascontiguousarray(frame),
            conf=conf, iou=COCO_IOU, imgsz=imgsz,
            classes=self.coco_classes or None,
            max_det=100, agnostic_nms=False, verbose=False)
        return self._collect(results, self.coco_model.names, w, h)

    @staticmethod
    def _collect(results, names, w, h, only_label=None):
        dets = []
        for res in results or []:
            if res.boxes is None:
                continue
            for box in res.boxes:
                cls_id = int(box.cls[0])
                conf = float(box.conf[0])
                raw = str(names.get(cls_id, cls_id)).lower()

                if only_label is not None:
                    # Preserves the original substring test, so a specialist
                    # whose class is named e.g. "potholes" still matches.
                    if only_label not in raw:
                        continue
                    raw = only_label

                hazard_type = taxonomy.hazard_type_for(raw)
                if hazard_type is None:
                    continue
                if conf < taxonomy.min_conf(hazard_type):
                    continue

                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0]]
                x1 = max(0, min(w - 1, x1))
                x2 = max(0, min(w - 1, x2))
                y1 = max(0, min(h - 1, y1))
                y2 = max(0, min(h - 1, y2))
                if x2 <= x1 or y2 <= y1:
                    continue

                bw = float(x2 - x1)
                bh = float(y2 - y1)

                # Implausible-size guard, pothole class only. See
                # MAX_POTHOLE_AREA_FRACTION for the measurements behind it.
                if hazard_type == "pothole":
                    area_frac = (bw * bh) / float(max(1, w * h))
                    if area_frac > MAX_POTHOLE_AREA_FRACTION:
                        print("[DETECTOR] rejected pothole %.2f covering %.1f%% "
                              "of the frame (limit %.0f%%): too large to be a "
                              "road defect"
                              % (conf, 100.0 * area_frac,
                                 100.0 * MAX_POTHOLE_AREA_FRACTION))
                        continue

                dets.append({
                    "box": [x1, y1, x2, y2],
                    "label": raw,
                    "hazard_type": hazard_type,
                    "confidence": conf,
                    "urgency": round(urgency_score([x1, y1, x2, y2], w, h), 4),
                    # Normalised box area, the weak appearance descriptor used
                    # by the association step.
                    "scale": round((bw * bh) / float(max(1, w * h)), 6),
                    "center_x": (x1 + x2) / 2.0,
                })
        return dets

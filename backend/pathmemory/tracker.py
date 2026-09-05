"""Multi-object tracking, so that one hazard produces one observation.

The detector is memoryless: it re-detects the same pothole on every frame it is
visible. At the deployed capture period that is roughly nine detections per
second of the same physical object. Feeding those to Path Memory directly would
be wrong twice over. It would inflate the observation count of a hazard by the
length of time the user happened to look at it, corrupting the evidence model,
which is meant to count *independent* sightings. And it would present nine
near-identical positions to the association step every second, which is nine
chances to spawn a duplicate.

A tracker fixes both by inserting the right unit of observation between the
detector and the memory: a **track**, not a frame. One approach to one hazard
yields exactly one observation, whose quality is a function of how long the
track survived -- which is also, usefully, the single best available signal for
telling a real hazard from a one-frame false positive.

The implementation is SORT: a constant-velocity Kalman filter per track,
Hungarian assignment on IoU, with a minimum hit count before a track is
confirmed and a maximum age before it is dropped.

**Why not the Ultralytics tracker.** Ultralytics ships ByteTrack and BoT-SORT,
and either would be a reasonable choice for a video file. They do not fit here
for two structural reasons. The live path is stateless HTTP: the browser posts
one JPEG per frame, so there is no persistent `source` for Ultralytics to track
over, and `persist=True` keeps a single global tracker inside the model object
-- which would silently mix the frames of two users walking in different
cities. Path Memory needs one tracker per walking session, keyed and expired
independently. Additionally, both Ultralytics trackers require the `lap`
package, which is not installed in this environment; SORT needs only
`scipy.optimize.linear_sum_assignment`, which is.
"""
import numpy as np
from scipy.optimize import linear_sum_assignment


def iou_matrix(boxes_a, boxes_b):
    """Pairwise IoU between two sets of xyxy boxes."""
    if len(boxes_a) == 0 or len(boxes_b) == 0:
        return np.zeros((len(boxes_a), len(boxes_b)), dtype=float)
    a = np.asarray(boxes_a, dtype=float)
    b = np.asarray(boxes_b, dtype=float)

    x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    y2 = np.minimum(a[:, None, 3], b[None, :, 3])

    inter = np.clip(x2 - x1, 0.0, None) * np.clip(y2 - y1, 0.0, None)
    area_a = np.clip(a[:, 2] - a[:, 0], 0.0, None) * np.clip(a[:, 3] - a[:, 1], 0.0, None)
    area_b = np.clip(b[:, 2] - b[:, 0], 0.0, None) * np.clip(b[:, 3] - b[:, 1], 0.0, None)
    union = area_a[:, None] + area_b[None, :] - inter
    return np.where(union > 0.0, inter / np.maximum(union, 1e-9), 0.0)


class _KalmanBox:
    """Constant-velocity Kalman filter on a box in [cx, cy, s, r] space.

    State is [cx, cy, s, r, vx, vy, vs]: centre, area, aspect ratio, and the
    velocities of the first three. Aspect ratio is modelled as constant, which
    is the standard SORT simplification and is adequate here because the camera
    is hand-held and roughly level.
    """

    def __init__(self, box):
        self.dim = 7
        self.x = np.zeros((7, 1), dtype=float)
        self.x[:4, 0] = self._to_z(box)

        self.F = np.eye(7)
        for i, j in ((0, 4), (1, 5), (2, 6)):
            self.F[i, j] = 1.0

        self.H = np.zeros((4, 7))
        self.H[0, 0] = self.H[1, 1] = self.H[2, 2] = self.H[3, 3] = 1.0

        self.P = np.eye(7)
        self.P[4:, 4:] *= 1000.0        # velocities start unobserved
        self.P *= 10.0

        self.Q = np.eye(7)
        self.Q[4:, 4:] *= 0.01
        self.Q[-1, -1] *= 0.01

        self.R = np.eye(4)
        self.R[2:, 2:] *= 10.0          # area and aspect are noisier than centre

    @staticmethod
    def _to_z(box):
        x1, y1, x2, y2 = [float(v) for v in box[:4]]
        w = max(1e-6, x2 - x1)
        h = max(1e-6, y2 - y1)
        return np.array([x1 + w / 2.0, y1 + h / 2.0, w * h, w / h])

    @staticmethod
    def _to_box(z):
        cx, cy, s, r = [float(v) for v in z[:4]]
        s = max(1e-6, s)
        r = max(1e-6, r)
        w = np.sqrt(s * r)
        h = s / max(1e-6, w)
        return [cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0]

    def predict(self):
        # A negative predicted area is physically meaningless; damp the area
        # velocity rather than let the box invert.
        if self.x[2, 0] + self.x[6, 0] <= 0.0:
            self.x[6, 0] = 0.0
        self.x = self.F @ self.x
        self.P = self.F @ self.P @ self.F.T + self.Q
        return self._to_box(self.x[:4, 0])

    def update(self, box):
        z = self._to_z(box).reshape(4, 1)
        y = z - self.H @ self.x
        S = self.H @ self.P @ self.H.T + self.R
        K = self.P @ self.H.T @ np.linalg.inv(S)
        self.x = self.x + K @ y
        self.P = (np.eye(7) - K @ self.H) @ self.P

    @property
    def box(self):
        return self._to_box(self.x[:4, 0])


class Track:
    """One tracked object, and the running summary Path Memory will consume."""

    __slots__ = ("id", "kf", "hazard_type", "detector_label", "hits", "age",
                 "time_since_update", "confirmed", "best_conf", "best_box",
                 "best_urgency", "conf_sum", "urgency_sum", "scale_sum",
                 "first_ts", "last_ts", "reported", "frames")

    def __init__(self, track_id, det, ts):
        self.id = track_id
        self.kf = _KalmanBox(det["box"])
        self.hazard_type = det["hazard_type"]
        self.detector_label = det.get("label") or det["hazard_type"]
        self.hits = 1
        self.age = 1
        self.frames = 1
        self.time_since_update = 0
        self.confirmed = False
        self.best_conf = float(det.get("confidence") or 0.0)
        self.best_box = list(det["box"])
        self.best_urgency = float(det.get("urgency") or 0.0)
        self.conf_sum = self.best_conf
        self.urgency_sum = self.best_urgency
        self.scale_sum = float(det.get("scale") or 0.0)
        self.first_ts = ts
        self.last_ts = ts
        self.reported = False          # has this track been written to memory yet

    def update(self, det, ts):
        self.kf.update(det["box"])
        self.hits += 1
        self.frames += 1
        self.time_since_update = 0
        self.last_ts = ts
        conf = float(det.get("confidence") or 0.0)
        urg = float(det.get("urgency") or 0.0)
        self.conf_sum += conf
        self.urgency_sum += urg
        self.scale_sum += float(det.get("scale") or 0.0)
        # The peak-urgency frame is the closest approach, and therefore the
        # frame whose geometry gives the best range estimate.
        if urg >= self.best_urgency:
            self.best_urgency = urg
            self.best_box = list(det["box"])
        if conf > self.best_conf:
            self.best_conf = conf

    def summary(self):
        n = max(1, self.frames)
        return {
            "track_id": self.id,
            "hazard_type": self.hazard_type,
            "label": self.detector_label,
            "box": list(self.best_box),
            "confidence": self.best_conf,
            "mean_confidence": self.conf_sum / n,
            "urgency": self.best_urgency,
            "mean_urgency": self.urgency_sum / n,
            "scale": self.scale_sum / n,
            "track_len": self.frames,
            "first_ts": self.first_ts,
            "last_ts": self.last_ts,
            "duration_s": max(0.0, self.last_ts - self.first_ts),
        }


class SortTracker:
    """SORT over one walking session.

    `iou_threshold` is deliberately loose. Hazards approached on foot grow
    quickly between frames and the capture period is irregular because the
    client skips frames while a request is in flight, so a tight IoU gate
    fragments tracks -- and a fragmented track is exactly a duplicate hazard.
    """

    def __init__(self, iou_threshold=0.25, max_age=8, min_hits=3):
        self.iou_threshold = float(iou_threshold)
        self.max_age = int(max_age)
        self.min_hits = int(min_hits)
        self.tracks = []
        self._next_id = 1
        self.finished = []             # tracks retired since the last drain

    def update(self, detections, ts):
        """Advance one frame. Returns the currently confirmed tracks."""
        for t in self.tracks:
            t.kf.predict()
            t.age += 1
            t.time_since_update += 1

        dets = list(detections or [])
        if self.tracks and dets:
            trk_boxes = [t.kf.box for t in self.tracks]
            det_boxes = [d["box"] for d in dets]
            iou = iou_matrix(det_boxes, trk_boxes)

            # Never associate across incompatible hazard types: a pothole
            # cannot become a bus because their boxes happen to overlap.
            for i, d in enumerate(dets):
                for j, t in enumerate(self.tracks):
                    if d["hazard_type"] != t.hazard_type:
                        iou[i, j] = 0.0

            rows, cols = linear_sum_assignment(-iou)
            assigned_d, assigned_t = set(), set()
            for i, j in zip(rows, cols):
                if iou[i, j] < self.iou_threshold:
                    continue
                self.tracks[j].update(dets[i], ts)
                assigned_d.add(int(i))
                assigned_t.add(int(j))
            unmatched_dets = [d for i, d in enumerate(dets) if i not in assigned_d]
        else:
            unmatched_dets = dets

        for d in unmatched_dets:
            self.tracks.append(Track(self._next_id, d, ts))
            self._next_id += 1

        for t in self.tracks:
            if t.hits >= self.min_hits:
                t.confirmed = True

        alive = []
        for t in self.tracks:
            if t.time_since_update > self.max_age:
                if t.confirmed:
                    self.finished.append(t)
            else:
                alive.append(t)
        self.tracks = alive

        return [t for t in self.tracks if t.confirmed]

    def drain_finished(self):
        """Retired confirmed tracks, cleared on read."""
        out = self.finished
        self.finished = []
        return out

    def flush(self):
        """Retire every confirmed track. Called when a session ends."""
        out = self.finished + [t for t in self.tracks if t.confirmed]
        self.finished = []
        self.tracks = []
        return out

    @property
    def active_count(self):
        return sum(1 for t in self.tracks if t.confirmed)

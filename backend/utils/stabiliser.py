"""Temporal stabilisation of detections.

A detector is memoryless. Run it on consecutive frames of the same pothole and
it returns a slightly different box each time, with a confidence that wanders,
and on some frames nothing at all. Rendered directly, that is the blinking box:
the hazard is physically continuous but its on-screen representation is not.

Lowering the confidence threshold until the box stops blinking is the wrong
fix. It trades a visible flicker for invisible false positives, and it makes the
displayed confidence meaningless. The right fix is to model the fact the
detector ignores -- that a hazard visible now was probably visible a moment ago
-- and that is what a tracker is.

This module wraps `pathmemory.tracker.SortTracker` and adds the three things a
*display and guidance* consumer needs on top of raw track identity:

    SMOOTHING     box coordinates are exponentially smoothed along the track,
                  so the rectangle stops jittering by a few pixels per frame.

    HYSTERESIS    a track that stops being detected is held, and kept visible,
                  for a grace period before it is dropped. Detection is noisy;
                  disappearance should require more evidence than appearance.

    CONFIDENCE    the reported score is a running mean over the track rather
                  than the current frame, so it stops jumping between 0.41 and
                  0.68 for an object that has not changed.

None of this invents detections. A track only exists because the detector fired
on it, repeatedly, and the hold period is bounded. What it removes is the
*representation* noise that the detector's frame independence introduces.

The same object is used by the live path (one stabiliser per walking session)
and by the uploaded-video path (one per video), so both produce identical
temporal behaviour.
"""
import threading
import time

try:
    from ..pathmemory.tracker import SortTracker
except ImportError:
    from pathmemory.tracker import SortTracker


# Exponential smoothing factor for box coordinates. Higher follows the detector
# more closely; lower is steadier but lags a moving object.
#
# 0.45 was tuned when this ran a single, cheap model. Every observation this
# smooths is already one full request round-trip old -- currently ~150-300ms
# for the live path -- and that latency is the dominant, irreducible source of
# lag; EMA damping on top of it only makes a moving object lag further behind
# where it actually is. Measured against a continuous sideways motion at the
# live loop's own cadence (~180ms/update): 0.45 settles at 55px of steady-state
# lag on a 1280-wide frame, on top of the round-trip delay already baked into
# the raw detection; 0.75 settles at 19px, a person visibly "catching up" to
# the box instead of the box catching up to the person -- which is what was
# reported as boxes moving "inch by inch" when the camera pans quickly.
# Jitter suppression on a stationary object is unaffected: that noise is a few
# pixels per frame regardless, and 0.75 still damps most of it.
BOX_SMOOTHING = 0.75

# How long a confirmed track may go undetected and still be drawn.
#
# This is a duration, not a frame count, and that distinction was a real bug.
# As a frame count it meant completely different things on the two paths: at
# the live frame rate ten frames is about two and a half seconds, long enough
# that moving a pothole out of view and putting a hand there left the old
# "Pothole" box painted over the hand -- which is exactly what a user reported
# seeing. On uploaded video at 25 fps the same constant meant well under half a
# second.
#
# Expressed in seconds it means the same thing everywhere: bridge a detection
# gap short enough to be detector noise, and drop the box as soon as the gap is
# long enough that the hazard has probably actually gone. The caller supplies
# the clock, so live uses wall-clock time and video uses video time, and both
# get the same behaviour.
# Live default. Deliberately short: the live loop runs at a few frames per
# second, so every held frame is a large slice of wall-clock time in which the
# user may already have moved the camera onto something else.
HOLD_SECONDS = 0.30

# Uploaded video runs at the clip's own frame rate, so a bridge slightly longer
# than one inference interval keeps a hazard from blinking when a single
# inference misses it.
#
# This was 1.2 s, on the reasoning that "nothing swaps in front of the lens
# mid-clip, so a longer bridge is safe". That reasoning ignored the camera's
# own motion. At 25 fps, 1.2 s is thirty frames, over which a forward-moving
# camera travels far enough that a held box no longer sits on the hazard that
# produced it. Measured on sample_video.mp4 (stride 6, one inference interval
# = 0.24 s):
#
#     hold   boxes drawn   coasting   overlapping pairs   empty frames
#     0.30 s     958         14.5%            19             76/375
#     1.20 s    2263         63.8%           193             53/375
#
# At 1.2 s nearly two thirds of every box drawn was stale, and heavily
# overlapping boxes rose 10x -- one pothole wearing several rectangles, and
# rectangles left behind on road the hazard had already left. The longer hold
# bought only 23 fewer empty frames for that. 0.30 s matches the live path.
VIDEO_HOLD_SECONDS = 0.30

# Cleanup horizon: state older than this is discarded outright.
DROP_SECONDS = 2.0

# Retained for the tracker's own max_age, which is still counted in updates.
HOLD_FRAMES = 10

# Extra display hits required on top of track confirmation.
#
# This is 1, not 2, and the difference matters. The tracker already refuses to
# confirm a track until it has been detected `min_hits` times, so requiring a
# second independent count here delayed the first box by three frames rather
# than two -- a third of a second of blindness at the live capture rate, for no
# additional evidence. Appearance is still gated (a one-frame false positive is
# never drawn, because it never gets a confirmed track); the gate is just not
# applied twice.
MIN_HITS_TO_SHOW = 1

# Confidence is a running mean over the track, with this weight on the newest
# observation.
CONF_SMOOTHING = 0.25

# Display-level duplicate suppression. Two boxes of the same class this alike
# are the same physical object seen through two track ids, so only the more
# confident one is drawn. Set strict on purpose: two people standing close
# together overlap a lot and must both survive.
DUPLICATE_IOU = 0.70
DUPLICATE_CONTAINMENT = 0.85


class _Stabilised:
    """Display state carried alongside one track."""

    __slots__ = ("box", "conf", "misses", "hits", "hazard_type", "label",
                 "urgency", "scale", "track_id", "first_seen", "last_seen",
                 "model")

    def __init__(self, track_id, det, now):
        self.track_id = track_id
        self.box = [float(v) for v in det["box"]]
        self.conf = float(det.get("confidence") or 0.0)
        self.hazard_type = det.get("hazard_type")
        self.label = det.get("label")
        # Which weights file produced this box. Carried through so the
        # attribution survives tracking and a box can always be traced back to
        # the model that made it.
        self.model = det.get("model")
        self.urgency = float(det.get("urgency") or 0.0)
        self.scale = float(det.get("scale") or 0.0)
        self.misses = 0
        self.hits = 1
        self.first_seen = now
        self.last_seen = now

    def observe(self, det, now):
        a = BOX_SMOOTHING
        nb = [float(v) for v in det["box"]]
        self.box = [self.box[i] * (1.0 - a) + nb[i] * a for i in range(4)]
        c = float(det.get("confidence") or 0.0)
        self.conf = self.conf * (1.0 - CONF_SMOOTHING) + c * CONF_SMOOTHING
        self.urgency = (self.urgency * (1.0 - CONF_SMOOTHING)
                        + float(det.get("urgency") or 0.0) * CONF_SMOOTHING)
        self.scale = (self.scale * (1.0 - CONF_SMOOTHING)
                      + float(det.get("scale") or 0.0) * CONF_SMOOTHING)
        if det.get("hazard_type"):
            self.hazard_type = det["hazard_type"]
            self.label = det.get("label")
            if det.get("model"):
                self.model = det["model"]
        self.misses = 0
        self.hits += 1
        self.last_seen = now

    def coast(self):
        """No detection matched this track on this frame."""
        self.misses += 1

    def visible_at(self, now, hold_seconds=HOLD_SECONDS):
        """Drawn only while the detection gap is short enough to be noise."""
        if self.hits < MIN_HITS_TO_SHOW:
            return False
        return (float(now) - self.last_seen) <= hold_seconds

    def payload(self, frame_w, frame_h):
        x1, y1, x2, y2 = self.box
        x1 = max(0, min(frame_w - 1, int(round(x1))))
        y1 = max(0, min(frame_h - 1, int(round(y1))))
        x2 = max(0, min(frame_w - 1, int(round(x2))))
        y2 = max(0, min(frame_h - 1, int(round(y2))))
        return {
            "box": [x1, y1, x2, y2],
            "label": self.label,
            "hazard_type": self.hazard_type,
            "model": self.model,
            "confidence": round(self.conf, 4),
            "urgency": round(self.urgency, 4),
            "scale": round(self.scale, 6),
            "track_id": self.track_id,
            "track_hits": self.hits,
            # True when the box is being held through a detection gap rather
            # than confirmed on this frame. Exposed so the caller can render or
            # log it, and so nothing downstream mistakes a held box for a fresh
            # measurement.
            "coasting": self.misses > 0,
            "center_x": (x1 + x2) / 2.0,
        }


class DetectionStabiliser:
    """Turns per-frame detections into temporally stable tracked objects."""

    def __init__(self, iou_threshold=0.2, max_age=None, min_hits=2,
                 hold_seconds=HOLD_SECONDS):
        # max_age must outlive the display hold, or the tracker drops the
        # track while the display is still holding its box.
        self.tracker = SortTracker(
            iou_threshold=iou_threshold,
            max_age=(HOLD_FRAMES + 4) if max_age is None else max_age,
            min_hits=min_hits)
        self.states = {}
        self.frames = 0
        self.hold_seconds = float(hold_seconds)

    def update(self, detections, frame_w, frame_h, ts=None):
        """Advance one frame. Returns stable detections ready to draw or act on."""
        ts = ts if ts is not None else time.time()
        self.frames += 1

        # The tracker owns identity; this class owns presentation.
        confirmed = self.tracker.update(detections or [], ts)

        # Map each confirmed track to the detection that updated it this frame.
        #
        # The assignment is EXCLUSIVE: one detection feeds at most one track.
        # Matching each track independently against the full detection list --
        # which is what this did -- let two tracks both claim the same box, and
        # that is exactly how one person came to be drawn with two rectangles.
        # A track whose own object had gone would still find the *other*
        # object's detection above the IoU floor, snap its smoothed box onto
        # it, and refresh its `last_seen`, so it never aged out either. The
        # tracker upstream already assigns one-to-one (Hungarian, in
        # pathmemory/tracker.py); this second association has to respect the
        # same constraint or it undoes it.
        seen = set()
        for trk, det in self._assign(confirmed, detections or []):
            state = self.states.get(trk.id)
            if state is None:
                self.states[trk.id] = _Stabilised(trk.id, det, ts)
            else:
                state.observe(det, ts)
            seen.add(trk.id)

        for tid, state in list(self.states.items()):
            if tid not in seen:
                state.coast()
            if (ts - state.last_seen) > max(DROP_SECONDS, self.hold_seconds * 2.0):
                del self.states[tid]

        alive = {t.id for t in self.tracker.tracks}
        for tid in list(self.states):
            if tid not in alive and (ts - self.states[tid].last_seen) > self.hold_seconds:
                del self.states[tid]

        out = [s.payload(frame_w, frame_h)
               for s in self.states.values() if s.visible_at(ts, self.hold_seconds)]
        out.sort(key=lambda d: -d["confidence"])
        return self._dedupe(out)

    @classmethod
    def _dedupe(cls, payloads):
        """One object, one box.

        Exclusive assignment stops two tracks feeding on one detection, but it
        cannot stop the tracker legitimately opening a *second* track for an
        object it briefly lost -- a fast camera pan drops the frame-to-frame
        IoU below the association gate, and the same person comes back with a
        new id. Both tracks are then real and both are drawn, and the user sees
        two rectangles on one person.

        This is the presentation backstop: of two boxes of the same class that
        are essentially the same rectangle, only the more confident is drawn.
        The thresholds are deliberately strict -- near-identical or almost
        wholly contained -- so two people standing shoulder to shoulder, or two
        potholes in a line, both survive.
        """
        kept = []
        for d in payloads:
            x1, y1, x2, y2 = d["box"]
            area = max(1e-6, (x2 - x1) * (y2 - y1))
            dup = False
            for k in kept:
                if k.get("hazard_type") != d.get("hazard_type"):
                    continue
                kx1, ky1, kx2, ky2 = k["box"]
                inter = (max(0, min(x2, kx2) - max(x1, kx1))
                         * max(0, min(y2, ky2) - max(y1, ky1)))
                if inter <= 0:
                    continue
                k_area = max(1e-6, (kx2 - kx1) * (ky2 - ky1))
                iou = inter / (area + k_area - inter)
                if iou >= DUPLICATE_IOU or inter / area >= DUPLICATE_CONTAINMENT:
                    dup = True
                    break
            if not dup:
                kept.append(d)
        return kept

    def render(self, frame_w, frame_h, advance=0.0, now=None):
        """Current boxes, optionally extrapolated forward.

        The video path runs the detector on every Nth frame but draws on every
        frame. Reusing the last boxes unchanged freezes them for N-1 frames,
        which at a large stride is visible as stepping. `advance` says how far
        past the last inference this frame is, in units of inference intervals,
        and each box is carried forward along the velocity its Kalman filter
        has already estimated.

        This is presentation only. It never invents a detection: a box is drawn
        exactly when the tracker holds a confirmed track, and extrapolation
        only decides where within its motion the box is drawn.
        """
        now = now if now is not None else max(
            [s.last_seen for s in self.states.values()] or [0.0])
        if advance <= 0.0:
            return [s.payload(frame_w, frame_h)
                    for s in self.states.values() if s.visible_at(now, self.hold_seconds)]

        by_id = {t.id: t for t in self.tracker.tracks}
        out = []
        for tid, state in self.states.items():
            if not state.visible_at(now, self.hold_seconds):
                continue
            payload = state.payload(frame_w, frame_h)
            trk = by_id.get(tid)
            if trk is not None:
                # State vector is [cx, cy, s, r, vx, vy, vs]; carry the centre
                # forward. Area velocity is deliberately ignored: it is the
                # noisiest component and a drifting box size looks worse than a
                # constant one.
                vx = float(trk.kf.x[4, 0]) * advance
                vy = float(trk.kf.x[5, 0]) * advance
                x1, y1, x2, y2 = payload["box"]
                x1 = max(0, min(frame_w - 1, int(round(x1 + vx))))
                x2 = max(0, min(frame_w - 1, int(round(x2 + vx))))
                y1 = max(0, min(frame_h - 1, int(round(y1 + vy))))
                y2 = max(0, min(frame_h - 1, int(round(y2 + vy))))
                if x2 > x1 and y2 > y1:
                    payload["box"] = [x1, y1, x2, y2]
                    payload["center_x"] = (x1 + x2) / 2.0
            out.append(payload)
        out.sort(key=lambda d: -d["confidence"])
        return out

    @staticmethod
    def _iou(a, b):
        x1 = max(a[0], b[0]); y1 = max(a[1], b[1])
        x2 = min(a[2], b[2]); y2 = min(a[3], b[3])
        iw = max(0.0, x2 - x1); ih = max(0.0, y2 - y1)
        inter = iw * ih
        if inter <= 0:
            return 0.0
        ua = ((a[2] - a[0]) * (a[3] - a[1])
              + (b[2] - b[0]) * (b[3] - b[1]) - inter)
        return inter / max(1e-9, ua)

    @classmethod
    def _assign(cls, tracks, detections):
        """One-to-one track <-> detection assignment for this frame.

        Greedy by descending IoU, which is equivalent to the optimal assignment
        whenever the candidates are well separated -- and when they are not,
        two boxes overlapping heavily enough to be ambiguous are the case where
        drawing only one of them is the right answer anyway. Association across
        hazard types is forbidden, so a pothole box can never be adopted by a
        person track.
        """
        pairs = []
        for ti, trk in enumerate(tracks):
            tb = trk.kf.box
            for di, d in enumerate(detections):
                if d.get("hazard_type") != trk.hazard_type:
                    continue
                iou = cls._iou(tb, d["box"])
                if iou > 0.05:
                    pairs.append((iou, ti, di))
        pairs.sort(key=lambda p: -p[0])

        used_t, used_d, out = set(), set(), []
        for _iou, ti, di in pairs:
            if ti in used_t or di in used_d:
                continue
            used_t.add(ti)
            used_d.add(di)
            out.append((tracks[ti], detections[di]))
        return out

    def reset(self):
        self.tracker = SortTracker(iou_threshold=self.tracker.iou_threshold,
                                   max_age=self.tracker.max_age,
                                   min_hits=self.tracker.min_hits)
        self.states = {}
        self.frames = 0


class StabiliserRegistry:
    """One stabiliser per live session, with TTL eviction.

    Keyed by the client session id so that two people using the aid at once do
    not share track identity. Bounded, so an abandoned browser tab cannot pin
    state forever.
    """

    def __init__(self, ttl_s=900.0, max_entries=200):
        self._items = {}
        self._lock = threading.Lock()
        self.ttl_s = ttl_s
        self.max_entries = max_entries

    def get(self, key):
        now = time.time()
        with self._lock:
            self._evict(now)
            entry = self._items.get(key)
            if entry is None:
                if len(self._items) >= self.max_entries:
                    oldest = min(self._items, key=lambda k: self._items[k][1])
                    self._items.pop(oldest, None)
                entry = (DetectionStabiliser(), now)
                self._items[key] = entry
            self._items[key] = (entry[0], now)
            return entry[0]

    def drop(self, key):
        with self._lock:
            self._items.pop(key, None)

    def _evict(self, now):
        stale = [k for k, (_s, t) in self._items.items() if now - t > self.ttl_s]
        for k in stale:
            self._items.pop(k, None)

    def __len__(self):
        return len(self._items)

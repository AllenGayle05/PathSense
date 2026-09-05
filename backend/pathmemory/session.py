"""Per-walk state: tracking, motion, and the announcement ledger.

A walking session is the natural scope for everything that must not leak
between users. Each session owns its own tracker, its own view of where the
user is and which way they are moving, and its own record of what has already
been said.

**On privacy.** Session state is in memory only and is destroyed when the
session ends or expires. No position history is written to the database. The
`_fixes` deque exists solely to differentiate two consecutive fixes into a
heading and a speed, holds a handful of seconds of samples, and is discarded.
The persistent store, by design, contains hazards and no trajectories.

**On negative evidence.** The rule that a remembered hazard not seen on a pass
counts against it is only sound if "a pass" means one traversal, not one frame.
At the deployed capture rate a single walk past a hazard produces tens of
frames, and charging a miss for each would expire a real hazard in seconds.
`_negative_charged` enforces one charge per hazard per approach, re-armed only
once the user has genuinely left the area.
"""
import time
from collections import deque

from . import alignment, evidence, relevance
from .geo import bearing_deg, haversine_m
from .tracker import SortTracker

# How long a session may sit idle before it is evicted.
SESSION_TTL_S = 900.0

# Fixes closer together than this in space cannot produce a trustworthy
# heading: the displacement is inside the noise of a consumer GPS fix.
MIN_HEADING_DISPLACEMENT_M = 3.0
# Fixes older than this are not used for motion estimation.
HEADING_MAX_AGE_S = 12.0
# Heading is smoothed over the recent track to reject fix-to-fix jitter.
HEADING_SMOOTHING = 0.6

# Per-hazard announcement cooldown, and the distance the user must travel away
# from a hazard before it may be announced again.
ANNOUNCE_COOLDOWN_S = 90.0
REARM_DISTANCE_M = 60.0

# How many recent sightings support the pass-level bias estimate. Long enough
# to hold several hazards of one road, short enough that the window does not
# span a turn into a different street.
ALIGN_WINDOW = 14

# Minimum spacing between any two memory announcements, so that a cluster of
# remembered hazards cannot monopolise the audio channel. Live detections are
# not subject to this: a hazard in view outranks a hazard in memory.
MEMORY_ALERT_MIN_GAP_S = 6.0


class WalkSession:
    """State for one user walking, for as long as they are walking."""

    def __init__(self, session_id, now=None):
        now = now or time.time()
        self.id = session_id
        self.created_at = now
        self.last_active = now

        self.tracker = SortTracker()

        # motion state
        self._fixes = deque(maxlen=8)
        self.lat = None
        self.lon = None
        self.gps_accuracy_m = None
        self.heading_deg = None
        self.device_heading_deg = None
        self.speed_mps = None
        self.fix_ts = None

        # announcement ledger: hazard_id -> {ts, count, announced_at_lat/lon}
        self._announced = {}
        self._negative_charged = {}
        self.last_memory_alert_ts = 0.0

        # Running estimate of the GNSS bias of this pass relative to the memory
        # frame, and the recent sightings that support it. Both are per pass:
        # the bias is redrawn on the next visit, so carrying either forward
        # would be carrying the wrong one.
        self.alignment = None
        self.recent_observations = []

        # counters, reported by the API and used by the evaluation harness
        self.frames = 0
        self.tracks_reported = 0
        self.observations_written = 0
        self.hazards_created = 0
        self.hazards_matched = 0
        self.negatives_applied = 0
        self.memory_alerts = 0

    # -- motion -------------------------------------------------------------
    def update_fix(self, lat, lon, accuracy_m=None, heading=None, speed=None,
                   ts=None):
        """Fold in one GPS sample and re-estimate motion.

        Heading is taken from the device when it supplies one, because a
        compass or a GNSS course is better than a difference of two noisy
        fixes. When it does not, heading is derived from displacement, but
        only across a displacement large enough to mean something.
        """
        ts = ts or time.time()
        self.last_active = ts

        if lat is None or lon is None:
            return

        prev = self._fixes[-1] if self._fixes else None
        self.lat = float(lat)
        self.lon = float(lon)
        self.gps_accuracy_m = float(accuracy_m) if accuracy_m is not None else None
        self.fix_ts = ts
        self._fixes.append((ts, self.lat, self.lon, self.gps_accuracy_m))

        # device-reported course, when present and meaningful
        if heading is not None:
            try:
                h = float(heading)
                if h == h and h >= 0.0:          # NaN check, and reject sentinel
                    self.device_heading_deg = h % 360.0
            except (TypeError, ValueError):
                pass

        if speed is not None:
            try:
                sp = float(speed)
                if sp == sp and sp >= 0.0:
                    self.speed_mps = sp
            except (TypeError, ValueError):
                pass

        derived_heading = None
        derived_speed = None
        if prev is not None:
            p_ts, p_lat, p_lon, _ = prev
            dt = ts - p_ts
            d = haversine_m(p_lat, p_lon, self.lat, self.lon)
            if 0.0 < dt <= HEADING_MAX_AGE_S:
                derived_speed = d / dt
                if d >= MIN_HEADING_DISPLACEMENT_M:
                    derived_heading = bearing_deg(p_lat, p_lon, self.lat, self.lon)

        if self.device_heading_deg is not None:
            new_heading = self.device_heading_deg
        else:
            new_heading = derived_heading

        if new_heading is not None:
            if self.heading_deg is None:
                self.heading_deg = new_heading
            else:
                # circular exponential smoothing, done on the signed difference
                # so that 359 -> 1 does not average to 180
                from .geo import angular_diff_deg
                delta = angular_diff_deg(new_heading, self.heading_deg)
                self.heading_deg = (self.heading_deg
                                    + HEADING_SMOOTHING * delta) % 360.0

        if self.speed_mps is None and derived_speed is not None:
            self.speed_mps = derived_speed

        self._expire_stale_heading(ts)

    def _expire_stale_heading(self, now):
        """Drop a heading the user can no longer be assumed to hold.

        Standing still does not preserve the last direction of travel: a person
        who stops and turns is not still facing where they walked. Rather than
        warn about hazards on a stale bearing, the session drops to the
        undirected mode, which the relevance rule handles explicitly.
        """
        if self.fix_ts is None:
            return
        if now - self.fix_ts > HEADING_MAX_AGE_S:
            self.heading_deg = None
            self.speed_mps = None
            return
        if self.device_heading_deg is None and (self.speed_mps or 0.0) < 0.25:
            self.heading_deg = None

    @property
    def has_fix(self):
        return self.lat is not None and self.lon is not None

    @property
    def effective_speed(self):
        return self.speed_mps if self.speed_mps else relevance.DEFAULT_SPEED_MPS

    def motion_state(self):
        return {
            "lat": self.lat,
            "lon": self.lon,
            "accuracy_m": self.gps_accuracy_m,
            "heading_deg": (round(self.heading_deg, 1)
                            if self.heading_deg is not None else None),
            "heading_source": ("device" if self.device_heading_deg is not None
                               else ("derived" if self.heading_deg is not None
                                     else None)),
            "speed_mps": (round(self.speed_mps, 2)
                          if self.speed_mps is not None else None),
            "fix_age_s": (round(time.time() - self.fix_ts, 1)
                          if self.fix_ts else None),
        }

    # -- announcement ledger ------------------------------------------------
    def may_announce(self, hazard_id, now=None):
        """Whether a memory warning for this hazard is allowed right now.

        Three gates, all of which exist to protect the audio channel:

            a global spacing between memory alerts
            a per-hazard cooldown
            a re-arm condition, so passing the same hazard twice in one walk
            does not produce two warnings unless the user really did leave and
            come back
        """
        now = now or time.time()
        if now - self.last_memory_alert_ts < MEMORY_ALERT_MIN_GAP_S:
            return False
        rec = self._announced.get(hazard_id)
        if rec is None:
            return True
        if now - rec["ts"] < ANNOUNCE_COOLDOWN_S:
            return False
        if self.has_fix and rec.get("lat") is not None:
            travelled = haversine_m(rec["lat"], rec["lon"], self.lat, self.lon)
            if travelled < REARM_DISTANCE_M:
                return False
        return True

    def record_announcement(self, hazard_id, now=None):
        now = now or time.time()
        self._announced[hazard_id] = {
            "ts": now,
            "count": self._announced.get(hazard_id, {}).get("count", 0) + 1,
            "lat": self.lat,
            "lon": self.lon,
        }
        self.last_memory_alert_ts = now
        self.memory_alerts += 1

    # -- negative-evidence ledger -------------------------------------------
    def may_charge_negative(self, hazard_id, now=None):
        """One miss per hazard per approach; re-armed after leaving the area."""
        now = now or time.time()
        rec = self._negative_charged.get(hazard_id)
        if rec is None:
            return True
        if self.has_fix and rec.get("lat") is not None:
            travelled = haversine_m(rec["lat"], rec["lon"], self.lat, self.lon)
            if travelled >= REARM_DISTANCE_M:
                return True
        return (now - rec["ts"]) >= evidence.REVISIT_GAP_S

    def record_negative(self, hazard_id, now=None):
        now = now or time.time()
        self._negative_charged[hazard_id] = {
            "ts": now, "lat": self.lat, "lon": self.lon}
        self.negatives_applied += 1

    def note_observations(self, observations):
        """Add sightings to the window that supports the bias estimate."""
        self.recent_observations.extend(observations)
        del self.recent_observations[:-ALIGN_WINDOW]

    def summary(self):
        return {
            "session_id": self.id,
            "alignment": (self.alignment.as_dict()
                          if self.alignment is not None else None),
            "age_s": round(time.time() - self.created_at, 1),
            "frames": self.frames,
            "active_tracks": self.tracker.active_count,
            "tracks_reported": self.tracks_reported,
            "observations_written": self.observations_written,
            "hazards_created": self.hazards_created,
            "hazards_matched": self.hazards_matched,
            "negatives_applied": self.negatives_applied,
            "memory_alerts": self.memory_alerts,
            "motion": self.motion_state(),
        }


class SessionRegistry:
    """Sessions by id, with TTL eviction.

    Bounded on purpose: an abandoned browser tab must not pin a tracker and a
    fix history in memory forever.
    """

    def __init__(self, ttl_s=SESSION_TTL_S, max_sessions=200):
        self._sessions = {}
        self.ttl_s = ttl_s
        self.max_sessions = max_sessions

    def get(self, session_id, create=True):
        now = time.time()
        self._evict(now)
        s = self._sessions.get(session_id)
        if s is None and create:
            if len(self._sessions) >= self.max_sessions:
                oldest = min(self._sessions.values(), key=lambda x: x.last_active)
                self._sessions.pop(oldest.id, None)
            s = WalkSession(session_id, now)
            self._sessions[session_id] = s
        if s is not None:
            s.last_active = now
        return s

    def end(self, session_id):
        return self._sessions.pop(session_id, None)

    def _evict(self, now):
        stale = [k for k, v in self._sessions.items()
                 if now - v.last_active > self.ttl_s]
        for k in stale:
            self._sessions.pop(k, None)

    def active(self):
        self._evict(time.time())
        return list(self._sessions.values())

    def __len__(self):
        return len(self._sessions)

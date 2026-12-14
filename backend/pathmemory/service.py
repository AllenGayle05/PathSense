"""The Path Memory pipeline.

This module is the only place where the pieces meet, and the order in which
they meet is the design:

    detections          from the detector stack, one list per frame
        |
        v
    tracking            frames -> tracks. One approach to one hazard becomes
        |               one observation, not thirty.
        v
    localisation        a track's best box + the current fix -> a position with
        |               an explicit covariance
        v
    association         is this a hazard already remembered? Mahalanobis gate,
        |               likelihood-ratio score, Hungarian assignment
        v
    belief update       positive evidence on a match, a new provisional record
        |               on a miss, negative evidence where the system looked
        |               and saw nothing
        v
    relevance           of what is remembered nearby, what lies on the path the
        |               user is actually walking, and when will they reach it
        v
    warning             the highest-priority relevant hazard, subject to the
                        announcement ledger and the audio budget

The last two steps are where this stops being a database and becomes part of
the walking aid. A remembered hazard is known before it is visible, so the
warning it produces can be issued while the audio channel is idle rather than
during the two and a half seconds between a pothole entering the camera's view
and the user's foot reaching it. That gap -- measured in this project at 1631 ms
for one spoken sentence against a 172 ms guidance update -- is the reason Path
Memory is framed as an anticipatory channel and not as a map.
"""
import time

from . import (alignment, association, evidence, localise, relevance,
               taxonomy)
from .geo import along_cross_track, haversine_m
from .session import SessionRegistry
from .store import HazardStore

# Radius of the memory query around the user, metres. Wide enough to cover the
# warning horizon plus the corridor, narrow enough that the geohash block stays
# at precision 7 and the query stays indexed.
QUERY_RADIUS_M = 100.0

# A track must survive at least this many frames before it is written to
# memory. The dominant false-positive mode in this pipeline is a single-frame
# detection, and this is the cheapest possible filter for it.
MIN_TRACK_LEN_FOR_MEMORY = 4

# Accuracy worse than this makes an observation useless for localisation: the
# hazard could be anywhere in a block. Such frames still drive live guidance;
# they simply do not write to memory.
MAX_GPS_ACCURACY_FOR_WRITE_M = 35.0

# Ceiling used in the explicit verification mode.
#
# Indoors there is no satellite fix at all: the browser falls back to WiFi and
# IP geolocation, which routinely reports 50-150 m. That is a real limit of the
# hardware, not a bug to be worked around, and the honest response is to say so
# rather than to pretend the fix is better than it is.
#
# The verification mode exists so the pipeline can still be exercised and
# demonstrated indoors. It raises the write ceiling and nothing else: the same
# detector, tracker, localiser, association and evidence code runs, the real
# accuracy is stored on every observation, and the resulting records are marked
# with their own `source` so they can be told apart from field data and removed.
# The positional uncertainty is carried through honestly, which means these
# records have a large `pos_var_m2` and will associate loosely -- which is the
# correct consequence of a poor fix, not a defect.
MAX_GPS_ACCURACY_FOR_VERIFICATION_M = 200.0

# Sources that use the relaxed ceiling.
VERIFICATION_SOURCES = ("stationary_test", "verification")

# Recurrent hazards are aggregated by place. Two sightings of "vehicle" within
# this distance are treated as the same recurrent record rather than two.
RECURRENT_MERGE_RADIUS_M = 25.0


class PathMemoryService:
    """Stateful facade over the store, the sessions and the algorithms."""

    def __init__(self, db_path, detector=None):
        self.store = HazardStore(db_path)
        self.sessions = SessionRegistry()
        self.detector = detector
        self._last_maintenance = 0.0

    # ------------------------------------------------------------------
    # Ingestion
    # ------------------------------------------------------------------
    def observe_frame(self, session_id, detections, frame_w, frame_h,
                      gps=None, source="live", now=None, tau_ms=None):
        """Process one frame of detections for one session.

        Returns a dict describing what memory did with the frame and what, if
        anything, it wants said. Every field is optional to the caller: when
        there is no GPS this still runs the tracker and returns cleanly with
        `memory_active: False`, which is what keeps the system working with
        location switched off.
        """
        now = now or time.time()
        session = self.sessions.get(session_id)
        session.frames += 1

        if gps:
            session.update_fix(
                gps.get("lat"), gps.get("lon"),
                accuracy_m=gps.get("accuracy"),
                heading=gps.get("heading"),
                speed=gps.get("speed"),
                ts=gps.get("timestamp") or now)

        # --- tracking ---------------------------------------------------
        # Runs whether or not there is a fix: track stability improves the live
        # guidance too, and a session that gains a fix mid-walk should already
        # have tracks in flight.
        confirmed = session.tracker.update(detections, now)
        retired = session.tracker.drain_finished()

        result = {
            "memory_active": False,
            "session_id": session_id,
            "active_tracks": len(confirmed),
            "tracks_retired": len(retired),
            "observations_written": 0,
            "hazards_created": 0,
            "hazards_matched": 0,
            "negatives_applied": 0,
            "nearby": 0,
            "relevant": [],
            "warning": None,
            "motion": session.motion_state(),
            "reason": None,
            # Per-hazard lifecycle transitions for this frame. Empty on frames
            # that wrote nothing, which is most of them.
            "events": [],
        }

        if not session.has_fix:
            result["reason"] = "no_gps_fix"
            return result

        result["memory_active"] = True

        # --- write retired tracks into memory ---------------------------
        writable = [t for t in retired
                    if t.frames >= MIN_TRACK_LEN_FOR_MEMORY]
        acc = session.gps_accuracy_m
        accuracy_ceiling = (MAX_GPS_ACCURACY_FOR_VERIFICATION_M
                            if source in VERIFICATION_SOURCES
                            else MAX_GPS_ACCURACY_FOR_WRITE_M)
        result["accuracy_ceiling_m"] = accuracy_ceiling
        if acc is not None and acc > accuracy_ceiling:
            result["write_blocked_reason"] = (
                "gps_accuracy_%.0fm_exceeds_ceiling_%.0fm" % (acc, accuracy_ceiling))
        if writable and (acc is None or acc <= accuracy_ceiling):
            written = self._commit_tracks(session, writable, frame_w, frame_h,
                                          source=source, now=now)
            result.update(written)

        # --- retrieve and assess what is remembered nearby --------------
        nearby = self.store.hazards_near(session.lat, session.lon,
                                         QUERY_RADIUS_M)
        result["nearby"] = len(nearby)

        ranked, assessments = relevance.rank(
            nearby, session.lat, session.lon, session.heading_deg,
            session.effective_speed, session.gps_accuracy_m,
            horizon_m=relevance.DEFAULT_HORIZON_M,
            tau_ms=tau_ms or relevance.DEFAULT_TAU_MS)

        result["relevant"] = [
            self._relevant_payload(h, a) for h, a in ranked[:8]]

        # --- negative evidence ------------------------------------------
        # Charged only for hazards the system passed close enough to have
        # detected, and only when nothing compatible was observed there.
        observed_types = {d["hazard_type"] for d in (detections or [])}
        neg = self._apply_negative_evidence(session, nearby, observed_types, now)
        result["negatives_applied"] = neg
        session.negatives_applied += neg

        # --- the warning ------------------------------------------------
        result["warning"] = self._select_warning(session, ranked, now)

        result["alignment"] = (session.alignment.as_dict()
                               if session.alignment is not None else None)

        self._maybe_maintain(now, session=session)
        return result

    def _commit_tracks(self, session, tracks, frame_w, frame_h, source, now):
        """Localise, associate and write a batch of retired tracks."""
        created = matched = written = 0

        observations = []
        for t in tracks:
            s = t.summary()
            pos = localise.localise(
                s["box"], frame_w, frame_h, session.lat, session.lon,
                session.heading_deg, session.gps_accuracy_m)

            quality = evidence.observation_quality(
                s["mean_confidence"], s["track_len"],
                session.gps_accuracy_m, pos["range_m"])

            observations.append({
                "hazard_type": s["hazard_type"],
                "lat": pos["lat"],
                "lon": pos["lon"],
                "pos_var_m2": pos["pos_var_m2"],
                "range_m": pos["range_m"],
                "confidence": s["mean_confidence"],
                "peak_confidence": s["confidence"],
                "urgency": s["urgency"],
                "scale": s["scale"],
                "track_len": s["track_len"],
                "quality": quality,
                "gps_accuracy_m": session.gps_accuracy_m,
                "source": source,
            })

        if not observations:
            return {}

        # Candidates are fetched once for the whole batch, so the Hungarian
        # assignment sees every observation and every nearby memory together.
        candidates = self.store.hazards_near(
            session.lat, session.lon, QUERY_RADIUS_M, include_expired=True)

        # Pass-level alignment. The sightings of one walk share a GNSS bias
        # that is redrawn between visits; estimating it from the constellation
        # and removing it before association is what allows the gate to be
        # tight enough to tell neighbouring hazards apart. See alignment.py.
        session.note_observations(observations)
        session.alignment = alignment.estimate_offset(
            session.recent_observations, candidates,
            prior=session.alignment, ts=now)
        aligned = alignment.apply_offset(observations, session.alignment)

        matches, unmatched = association.associate(aligned, candidates)

        # Association is decided in the aligned frame, but the write uses the
        # unaligned position. The bias is real yet specific to this pass, and
        # folding it into memory would anchor every hazard to the frame of
        # whichever visit happened to see it first. Writing unaligned lets the
        # per-visit biases, which are zero-mean across visits, average out.
        # Per-hazard lifecycle events. The aggregate counts below say how many
        # records were touched; they cannot say WHICH hazard changed state, and
        # the state transition is the thing this system is actually claiming.
        # An event is emitted for every write so the UI can narrate the
        # lifecycle and the offline analysis can count promotions per visit.
        events = []

        def _event(outcome, hazard_type, before, after, extra=None):
            ev = {
                "outcome": outcome,                       # NEW | MATCHED
                "hazard_id": after.get("id") if after else None,
                "hazard_type": hazard_type,
                "persistence": ("recurrent"
                                if taxonomy.is_recurrent(hazard_type)
                                else "static"),
                "status_before": (before or {}).get("status"),
                "status_after": (after or {}).get("status"),
                "visits": (after or {}).get("visits"),
                "new_visit": (after or {}).get("new_visit"),
                "log_odds": (after or {}).get("log_odds"),
                # A promotion is the moment a hazard stops being a guess. It is
                # reported explicitly because it is the event the paper counts.
                "promoted": ((before or {}).get("status") != "active"
                             and (after or {}).get("status") == "active"),
                "anticipatable": (not taxonomy.is_recurrent(hazard_type)
                                  and (after or {}).get("status") == "active"),
            }
            if extra:
                ev.update(extra)
            events.append(ev)

        for obs_i, cand_j, score, d2 in matches:
            obs = observations[obs_i]
            hazard = candidates[cand_j]
            before = dict(hazard)
            res = self.store.apply_positive(hazard, obs, assoc_score=score,
                                            assoc_d2=d2, now=now)
            _event("MATCHED", obs["hazard_type"], before, res,
                   {"assoc_score": round(float(score), 4) if score is not None else None})
            matched += 1
            written += 1

        for obs_i in unmatched:
            obs = observations[obs_i]
            if taxonomy.is_recurrent(obs["hazard_type"]):
                # Recurrent hazards describe a place, not an object. Before
                # opening a record, check for an existing record of the same
                # type nearby that this should simply reinforce.
                existing = self._nearest_recurrent(candidates, obs)
                if existing is not None:
                    before = dict(existing)
                    res = self.store.apply_positive(existing, obs, now=now)
                    _event("MATCHED", obs["hazard_type"], before, res)
                    matched += 1
                    written += 1
                    continue
            # create_hazard returns the id; three other call sites depend on
            # that, so the status is derived here rather than changing it.
            # A brand-new record has one visit by construction, so classify()
            # is what decides the label - not a hardcoded string that would
            # silently go stale if CONFIRM_VISITS ever changed.
            hid = self.store.create_hazard(obs, now=now)
            # Mirrors HazardStore.create_hazard exactly, including its 0.5
            # quality default -- obs.get("quality") can be None, and passing
            # that into initial_log_odds raises.
            _lo = evidence.initial_log_odds(obs.get("confidence"),
                                            obs.get("quality", 0.5) or 0.5)
            _event("NEW", obs["hazard_type"], None,
                   {"id": hid, "visits": 1, "new_visit": True,
                    "log_odds": round(float(_lo), 4),
                    "status": evidence.classify(_lo, 1, 0.0)})
            created += 1
            written += 1

        session.tracks_reported += len(tracks)
        session.observations_written += written
        session.hazards_created += created
        session.hazards_matched += matched

        return {"observations_written": written,
                "hazards_created": created,
                "hazards_matched": matched,
                "events": events}

    @staticmethod
    def _nearest_recurrent(candidates, obs):
        """Existing recurrent record of the same type within the merge radius."""
        best, best_d = None, RECURRENT_MERGE_RADIUS_M
        for c in candidates:
            if c["hazard_type"] != obs["hazard_type"]:
                continue
            if not taxonomy.is_recurrent(c["hazard_type"]):
                continue
            d = haversine_m(c["lat"], c["lon"], obs["lat"], obs["lon"])
            if d < best_d:
                best, best_d = c, d
        return best

    def _apply_negative_evidence(self, session, nearby, observed_types, now):
        """Charge a miss against hazards that should have been seen and were not."""
        if session.heading_deg is None:
            return 0                       # cannot reason about what was in view
        acc = session.gps_accuracy_m
        if acc is not None and acc > 20.0:
            return 0                       # fix too poor to conclude anything

        applied = 0
        for h in nearby:
            if h["status"] == evidence.STATUS_EXPIRED:
                continue
            if taxonomy.is_recurrent(h["hazard_type"]):
                # A place where dogs are common is not disproved by a dogless
                # walk; recurrence decays on its own half-life instead.
                continue
            if h["hazard_type"] in observed_types:
                continue
            if not session.may_charge_negative(h["id"], now):
                continue

            along, cross = along_cross_track(
                session.lat, session.lon, session.heading_deg,
                h["lat"], h["lon"])

            # Only a hazard the user has just walked past counts: one ahead has
            # not been given a fair chance to be detected yet.
            if along > 2.0 or along < -15.0:
                continue

            pos_sigma = (max(1.0, h.get("pos_var_m2", 9.0))) ** 0.5
            vis = evidence.visibility_factor(cross, along, acc, pos_sigma)
            if vis <= 0.05:
                continue

            if self.store.apply_negative(h, vis, gps_accuracy_m=acc, now=now):
                session.record_negative(h["id"], now)
                applied += 1
        return applied

    def _select_warning(self, session, ranked, now):
        """Pick at most one memory warning, respecting the ledger."""
        for hazard, assessment in ranked:
            if not session.may_announce(hazard["id"], now):
                continue
            phrase = relevance.warning_phrase(hazard, assessment)
            session.record_announcement(hazard["id"], now)
            self.store.mark_announced(hazard["id"], now)
            return {
                "hazard_id": hazard["id"],
                "hazard_type": hazard["hazard_type"],
                "text": phrase,
                "priority": round(assessment["priority"], 4),
                "distance_m": assessment["distance_m"],
                "along_m": assessment["along_m"],
                "cross_m": assessment["cross_m"],
                "tte_s": assessment["tte_s"],
                "deadline_s": assessment["deadline_s"],
                "p_exists": assessment["p_exists"],
                "severity": round(float(hazard.get("severity") or 0.0), 3),
                "status": hazard["status"],
                "source": "memory",
            }
        return None

    @staticmethod
    def _relevant_payload(hazard, assessment):
        return {
            "id": hazard["id"],
            "hazard_type": hazard["hazard_type"],
            "label": taxonomy.label(hazard["hazard_type"]),
            "lat": hazard["lat"],
            "lon": hazard["lon"],
            "status": hazard["status"],
            "severity": round(float(hazard.get("severity") or 0.0), 3),
            "p_exists": assessment["p_exists"],
            "observations": hazard.get("observations"),
            "visits": hazard.get("visits"),
            "distance_m": assessment["distance_m"],
            "along_m": assessment["along_m"],
            "cross_m": assessment["cross_m"],
            "tte_s": assessment["tte_s"],
            "deadline_s": assessment["deadline_s"],
            "priority": round(assessment["priority"], 4),
            "reason": assessment["reason"],
        }

    # ------------------------------------------------------------------
    # Query-only paths
    # ------------------------------------------------------------------
    def query_relevant(self, lat, lon, heading=None, speed=None, accuracy=None,
                       radius_m=QUERY_RADIUS_M, tau_ms=None, session_id=None):
        """Assess memory against a position without submitting a frame.

        Used by the client when the camera is off but location is on, and by
        the evaluation harness. Read-only: it neither writes observations nor
        marks anything announced.
        """
        nearby = self.store.hazards_near(lat, lon, radius_m)
        ranked, assessments = relevance.rank(
            nearby, lat, lon, heading,
            speed if speed is not None else relevance.DEFAULT_SPEED_MPS,
            accuracy, horizon_m=min(radius_m, relevance.DEFAULT_HORIZON_M),
            tau_ms=tau_ms or relevance.DEFAULT_TAU_MS)

        rejected = {}
        for _h, a in assessments:
            if not a["relevant"]:
                rejected[a["reason"]] = rejected.get(a["reason"], 0) + 1

        return {
            "nearby": len(nearby),
            "relevant": [self._relevant_payload(h, a) for h, a in ranked],
            "rejected_by_reason": rejected,
            "radius_m": radius_m,
            "heading_deg": heading,
        }

    def end_session(self, session_id, frame_w=640, frame_h=480, source="live"):
        """Flush a session: commit tracks still in flight, then drop it.

        Without this, the last hazards of a walk -- often the most recently
        seen ones -- would be lost when the tracks never age out.
        """
        session = self.sessions.get(session_id, create=False)
        if session is None:
            return {"ended": False, "reason": "unknown_session"}

        summary = session.summary()
        pending = [t for t in session.tracker.flush()
                   if t.frames >= MIN_TRACK_LEN_FOR_MEMORY]
        committed = {}
        accuracy_ceiling = (MAX_GPS_ACCURACY_FOR_VERIFICATION_M
                            if source in VERIFICATION_SOURCES
                            else MAX_GPS_ACCURACY_FOR_WRITE_M)
        if pending and session.has_fix:
            acc = session.gps_accuracy_m
            if acc is None or acc <= accuracy_ceiling:
                committed = self._commit_tracks(session, pending, frame_w,
                                                frame_h, source, time.time())
            else:
                summary["write_blocked_reason"] = (
                    "gps_accuracy_%.0fm_exceeds_ceiling_%.0fm"
                    % (acc, accuracy_ceiling))
        summary["tracks_pending_at_close"] = len(pending)
        summary["accuracy_ceiling_m"] = accuracy_ceiling

        # A finished walk is the natural moment to consolidate: every record
        # the pass opened now carries its full evidence.
        merged = 0
        if session.has_fix:
            try:
                merged = self.store.consolidate(session.lat, session.lon,
                                                radius_m=250.0)
            except Exception as exc:
                print("[PATHMEMORY] consolidation failed: %s" % exc)

        self.sessions.end(session_id)
        summary.update(committed)
        summary["consolidated"] = merged
        summary["ended"] = True
        return summary

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------
    def _maybe_maintain(self, now, interval_s=300.0, session=None):
        if now - self._last_maintenance < interval_s:
            return
        self._last_maintenance = now
        try:
            self.store.apply_decay()
        except Exception as exc:
            print("[PATHMEMORY] decay sweep failed: %s" % exc)
        # Consolidation is deliberately kept off the per-frame path. It is a
        # second, better-informed look at records the association step refused
        # to merge under time pressure, and it belongs where latency does not
        # matter.
        if session is not None and session.has_fix:
            try:
                merged = self.store.consolidate(session.lat, session.lon,
                                                radius_m=250.0, now=now)
                if merged:
                    print("[PATHMEMORY] consolidated %d record(s)" % merged)
            except Exception as exc:
                print("[PATHMEMORY] consolidation failed: %s" % exc)

    def maintain(self, gc=False, lat=None, lon=None):
        decayed = self.store.apply_decay()
        collected = self.store.gc_expired() if gc else 0
        merged = 0
        if lat is not None and lon is not None:
            merged = self.store.consolidate(float(lat), float(lon),
                                            radius_m=500.0)
        self._last_maintenance = time.time()
        return {"decayed": decayed, "garbage_collected": collected,
                "consolidated": merged}

    def config(self):
        """Every tunable parameter, for reproducibility."""
        return {
            "association": {
                "chi2_gate_2dof": association.CHI2_GATE_2DOF,
                "new_hazard_density_per_m2": association.NEW_HAZARD_DENSITY,
                "min_pos_var_m2": association.MIN_POS_VAR_M2,
                "scale_weight": association.SCALE_WEIGHT,
                "min_accept_score": association.MIN_ACCEPT_SCORE,
                "min_margin_over_runner_up":
                    association.MIN_MARGIN_OVER_RUNNER_UP,
            },
            "alignment": {
                "search_radius_m": alignment.SEARCH_RADIUS_M,
                "vote_bin_m": alignment.VOTE_BIN_M,
                "inlier_radius_m": alignment.INLIER_RADIUS_M,
                "min_support": alignment.MIN_SUPPORT,
                "offset_prior_sigma_m": alignment.OFFSET_PRIOR_SIGMA_M,
                "max_offset_m": alignment.MAX_OFFSET_M,
                "residual_gps_var_m2": alignment.RESIDUAL_GPS_VAR_M2,
            },
            "evidence": {
                "l_max": evidence.L_MAX,
                "l_min": evidence.L_MIN,
                "llr_pos_max": evidence.LLR_POS_MAX,
                "llr_neg_max": evidence.LLR_NEG_MAX,
                "detector_recall": evidence.DETECTOR_RECALL,
                "detector_fpr": evidence.DETECTOR_FPR,
                "p_active": evidence.P_ACTIVE,
                "p_aging": evidence.P_AGING,
                "confirm_visits": evidence.CONFIRM_VISITS,
                "revisit_gap_s": evidence.REVISIT_GAP_S,
            },
            "relevance": {
                "body_half_width_m": relevance.BODY_HALF_WIDTH_M,
                "sigma_k": relevance.SIGMA_K,
                "max_corridor_m": relevance.MAX_CORRIDOR_M,
                "horizon_m": relevance.DEFAULT_HORIZON_M,
                "max_tte_s": relevance.MAX_TTE_S,
                "min_tte_s": relevance.MIN_TTE_S,
                "max_undirected_radius_m": relevance.MAX_UNDIRECTED_RADIUS_M,
                "effective_range_at_walking_pace_m": round(
                    relevance.MAX_TTE_S * relevance.DEFAULT_SPEED_MPS, 1),
                "reaction_margin_s": relevance.REACTION_MARGIN_S,
                "default_tau_ms": relevance.DEFAULT_TAU_MS,
            },
            "localisation": {
                "hfov_deg": localise.DEFAULT_HFOV_DEG,
                "min_range_m": localise.MIN_RANGE_M,
                "max_range_m": localise.MAX_RANGE_M,
                "range_sigma_frac": localise.RANGE_SIGMA_FRAC,
                "bearing_sigma_deg": localise.BEARING_SIGMA_DEG,
            },
            "service": {
                "query_radius_m": QUERY_RADIUS_M,
                "min_track_len_for_memory": MIN_TRACK_LEN_FOR_MEMORY,
                "max_gps_accuracy_for_write_m": MAX_GPS_ACCURACY_FOR_WRITE_M,
                "max_gps_accuracy_for_verification_m":
                    MAX_GPS_ACCURACY_FOR_VERIFICATION_M,
                "verification_sources": list(VERIFICATION_SOURCES),
                "recurrent_merge_radius_m": RECURRENT_MERGE_RADIUS_M,
            },
            "taxonomy": taxonomy.public_taxonomy(),
        }

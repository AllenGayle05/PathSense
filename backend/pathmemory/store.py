"""SQLite persistence for Path Memory.

SQLite was chosen over a spatial database on the strength of what the queries
actually are. Every read is "the hazards near this fix", bounded to at most a
few hundred metres, and the geohash prefix in `schema.sql` turns that into an
indexed lookup over at most nine cells. An R-tree buys nothing at that shape,
and PostGIS would add a service to deploy for a system whose entire point is
that it runs on a phone plus a laptop.

Growth is bounded by three mechanisms rather than assumed away:

    hazards are rows of scalars, never frames or crops
    observation history is capped per hazard (OBS_HISTORY_CAP)
    expired hazards are garbage-collected after a retention window

The store is deliberately thin. It knows how to read, write and index rows; it
does not know what a hazard means. Association, belief and relevance live in
their own modules so they can be evaluated without a database.
"""
import os
import sqlite3
import threading
import time
import uuid

from . import association, evidence, taxonomy
from .geo import covering_cells, enu_offset_m, geohash_encode, haversine_m

# Keep the most recent N observations per hazard. Enough to show a real history
# in the UI and to audit the belief trajectory; bounded so that a hazard passed
# daily for years cannot accumulate an unbounded record of when someone walked
# past it.
OBS_HISTORY_CAP = 50

# Expired hazards are kept this long before deletion. They are retained rather
# than dropped at once because a repaired-then-reopened pothole is a real event,
# and because the statistics page reports expiries.
EXPIRED_RETENTION_S = 180 * 86400.0

_HAZARD_COLUMNS = (
    "id, hazard_type, persistence, lat, lon, pos_var_m2, gh5, gh6, gh7, gh8, "
    "log_odds, decayed_at, severity, severity_sum, severity_n, scale_mean, "
    "scale_m2, scale_n, first_seen, last_seen, last_checked, observations, "
    "confirmations, misses, visits, encounter_rate, status, source, "
    "announcements, last_announced, created_at, updated_at"
)


def _now():
    return time.time()


class HazardStore:
    """Thread-safe SQLite-backed hazard memory.

    FastAPI serves requests from a thread pool, so every connection is created
    per thread and guarded by a lock on write. SQLite in WAL mode handles
    concurrent readers with a single writer, which matches the access pattern:
    many relevance queries, occasional observation writes.
    """

    def __init__(self, db_path):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._local = threading.local()
        self._write_lock = threading.Lock()
        self._init_schema()

    # -- connection handling ------------------------------------------------
    def _conn(self):
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.db_path, timeout=30.0,
                                   check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
            conn.execute("PRAGMA foreign_keys = ON")
            self._local.conn = conn
        return conn

    def _init_schema(self):
        schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
        with open(schema_path, "r", encoding="utf-8") as f:
            sql = f.read()
        with self._write_lock:
            conn = self._conn()
            conn.executescript(sql)
            conn.commit()

    def close(self):
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            conn.close()
            self._local.conn = None

    # -- row conversion -----------------------------------------------------
    @staticmethod
    def _row_to_hazard(row):
        if row is None:
            return None
        h = dict(row)
        h["scale_var"] = association.welford_variance(h.get("scale_m2"),
                                                      h.get("scale_n"))
        h["p_exists"] = evidence.prob(h.get("log_odds", 0.0))
        return h

    # -- spatial read -------------------------------------------------------
    def hazards_near(self, lat, lon, radius_m, include_expired=False,
                     hazard_types=None, limit=500):
        """Remembered hazards within `radius_m` of a fix.

        Two stages: an indexed geohash-cell lookup that is a cheap superset,
        then an exact haversine filter. Decay is applied to the rows on the way
        out so that callers always see current belief, but is not written back
        here -- that happens in `apply_decay`, so a read stays a read.
        """
        precision, cells = covering_cells(lat, lon, radius_m)
        col = {5: "gh5", 6: "gh6", 7: "gh7", 8: "gh8"}.get(precision)
        conn = self._conn()

        params = []
        if col is None:
            # Radius wider than a level-5 cell (~5 km). Fall back to a bounding
            # box on lat/lon; this is rare and only used by bulk exports.
            from .geo import bbox_of_radius
            lat_lo, lat_hi, lon_lo, lon_hi = bbox_of_radius(lat, lon, radius_m)
            where = "lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?"
            params = [lat_lo, lat_hi, lon_lo, lon_hi]
        else:
            where = "%s IN (%s)" % (col, ",".join("?" * len(cells)))
            params = list(cells)

        if not include_expired:
            where += " AND status != ?"
            params.append(evidence.STATUS_EXPIRED)

        if hazard_types:
            where += " AND hazard_type IN (%s)" % ",".join("?" * len(hazard_types))
            params.extend(hazard_types)

        sql = "SELECT %s FROM hazards WHERE %s LIMIT ?" % (_HAZARD_COLUMNS, where)
        params.append(int(limit) * 4)      # over-fetch: the cell block is a superset

        rows = conn.execute(sql, params).fetchall()

        now = _now()
        out = []
        for row in rows:
            h = self._row_to_hazard(row)
            d = haversine_m(lat, lon, h["lat"], h["lon"])
            if d > radius_m:
                continue
            self._decay_in_place(h, now)
            h["distance_m"] = d
            out.append(h)

        out.sort(key=lambda x: x["distance_m"])
        return out[:limit]

    @staticmethod
    def _decay_in_place(h, now):
        """Bring a row's belief up to date without writing it back."""
        dt = max(0.0, now - float(h.get("decayed_at") or now))
        if dt > 0.0:
            hl = taxonomy.half_life_s(h["hazard_type"])
            h["log_odds"] = evidence.decay(h["log_odds"], dt, hl)
            h["p_exists"] = evidence.prob(h["log_odds"])
        last_seen_ago = now - float(h.get("last_seen") or now)
        h["status"] = evidence.classify(h["log_odds"], h.get("visits", 0),
                                        last_seen_ago)
        h["age_s"] = last_seen_ago
        return h

    def get(self, hazard_id, with_history=False, history_limit=OBS_HISTORY_CAP):
        conn = self._conn()
        row = conn.execute(
            "SELECT %s FROM hazards WHERE id = ?" % _HAZARD_COLUMNS,
            (hazard_id,)).fetchone()
        h = self._row_to_hazard(row)
        if h is None:
            return None
        self._decay_in_place(h, _now())
        if with_history:
            h["history"] = self.history(hazard_id, limit=history_limit)
        return h

    def history(self, hazard_id, limit=OBS_HISTORY_CAP):
        conn = self._conn()
        rows = conn.execute(
            "SELECT obs_id, ts, kind, det_conf, track_len, urgency, range_m, "
            "gps_accuracy_m, lat, lon, scale, quality, llr, log_odds_after, "
            "assoc_score, assoc_d2, source "
            "FROM observations WHERE hazard_id = ? ORDER BY ts DESC LIMIT ?",
            (hazard_id, int(limit))).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["p_after"] = evidence.prob(d.get("log_odds_after") or 0.0)
            out.append(d)
        return out

    def recent_events(self, limit=60):
        """Recent observations across all hazards, as a lifecycle feed.

        `history()` answers "what happened to this hazard"; this answers "what
        has the system been learning lately", which is the view that makes the
        memory mechanism legible to someone watching a demo. Each row is joined
        to its hazard so the feed can show class, persistence and the status the
        record now holds.
        """
        conn = self._conn()
        rows = conn.execute(
            "SELECT o.obs_id, o.hazard_id, o.ts, o.kind, o.det_conf, "
            "       o.llr, o.log_odds_after, o.source, "
            "       h.hazard_type, h.status, h.visits, h.observations, "
            "       h.lat, h.lon "
            "FROM observations o JOIN hazards h ON h.id = o.hazard_id "
            "ORDER BY o.ts DESC LIMIT ?", (int(limit),)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["p_after"] = evidence.prob(d.get("log_odds_after") or 0.0)
            d["persistence"] = ("recurrent"
                                if taxonomy.is_recurrent(d["hazard_type"])
                                else "static")
            # The first observation of a record is its creation; every later one
            # is a re-observation of something already known.
            d["outcome"] = "NEW" if int(d.get("observations") or 1) <= 1 else "MATCHED"
            d["anticipatable"] = (d["persistence"] == "static"
                                  and d["status"] == evidence.STATUS_ACTIVE)
            out.append(d)
        return out

    def list_hazards(self, status=None, hazard_type=None, search=None,
                     bbox=None, order="last_seen", limit=200, offset=0,
                     include_expired=True):
        """Filtered listing for the Path Memory page."""
        conn = self._conn()
        where = ["1=1"]
        params = []

        if status:
            statuses = [status] if isinstance(status, str) else list(status)
            where.append("status IN (%s)" % ",".join("?" * len(statuses)))
            params.extend(statuses)
        elif not include_expired:
            where.append("status != ?")
            params.append(evidence.STATUS_EXPIRED)

        if hazard_type:
            types = [hazard_type] if isinstance(hazard_type, str) else list(hazard_type)
            where.append("hazard_type IN (%s)" % ",".join("?" * len(types)))
            params.extend(types)

        if search:
            where.append("(hazard_type LIKE ? OR id LIKE ? OR gh7 LIKE ?)")
            token = "%" + str(search).strip().lower() + "%"
            params.extend([token, token, token])

        if bbox:
            lat_lo, lat_hi, lon_lo, lon_hi = bbox
            where.append("lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?")
            params.extend([lat_lo, lat_hi, lon_lo, lon_hi])

        order_col = {
            "last_seen": "last_seen DESC",
            "first_seen": "first_seen DESC",
            "observations": "observations DESC",
            "severity": "severity DESC",
            "confidence": "log_odds DESC",
        }.get(order, "last_seen DESC")

        sql = ("SELECT %s FROM hazards WHERE %s ORDER BY %s LIMIT ? OFFSET ?"
               % (_HAZARD_COLUMNS, " AND ".join(where), order_col))
        params.extend([int(limit), int(offset)])

        rows = conn.execute(sql, params).fetchall()
        now = _now()
        out = []
        for r in rows:
            h = self._row_to_hazard(r)
            self._decay_in_place(h, now)
            out.append(h)

        count_sql = "SELECT COUNT(*) FROM hazards WHERE %s" % " AND ".join(where)
        total = conn.execute(count_sql, params[:-2]).fetchone()[0]
        return out, int(total)

    # -- write --------------------------------------------------------------
    def create_hazard(self, obs, now=None):
        """Open a new provisional hazard record from an unmatched sighting."""
        now = now or _now()
        ht = obs["hazard_type"]
        hid = uuid.uuid4().hex

        quality = obs.get("quality", 0.5)
        log_odds = evidence.initial_log_odds(obs.get("confidence"), quality)
        severity = evidence.severity_from(taxonomy.base_severity(ht),
                                          obs.get("urgency"), obs.get("scale"))
        gh = geohash_encode(obs["lat"], obs["lon"], 8)
        scale = obs.get("scale")

        row = dict(
            id=hid,
            hazard_type=ht,
            persistence=taxonomy.spec(ht)["persistence"],
            lat=obs["lat"], lon=obs["lon"],
            pos_var_m2=max(association.MIN_POS_VAR_M2,
                           float(obs.get("pos_var_m2") or 25.0)),
            gh5=gh[:5], gh6=gh[:6], gh7=gh[:7], gh8=gh,
            log_odds=log_odds, decayed_at=now,
            severity=severity, severity_sum=severity, severity_n=1,
            scale_mean=scale, scale_m2=0.0, scale_n=1 if scale is not None else 0,
            first_seen=now, last_seen=now, last_checked=now,
            observations=1, confirmations=0, misses=0, visits=1,
            encounter_rate=0.0,
            status=evidence.classify(log_odds, 1, 0.0),
            source=obs.get("source", "live"),
            announcements=0, last_announced=None,
            created_at=now, updated_at=now,
        )

        with self._write_lock:
            conn = self._conn()
            conn.execute(
                "INSERT INTO hazards (%s) VALUES (%s)"
                % (_HAZARD_COLUMNS, ",".join(":" + c.strip()
                                             for c in _HAZARD_COLUMNS.split(","))),
                row)
            self._insert_observation(conn, hid, now, "positive", obs,
                                     llr=log_odds, log_odds_after=log_odds,
                                     assoc_score=None, assoc_d2=None)
            conn.commit()
        return hid

    def apply_positive(self, hazard, obs, assoc_score=None, assoc_d2=None,
                       now=None):
        """Fold a matched sighting into an existing hazard.

        Position is fused, belief is decayed then incremented, severity and the
        scale descriptor are updated as running means, and the visit counter
        advances only if enough time has passed since the last sighting for
        this to be a genuinely separate visit rather than the same approach.
        """
        now = now or _now()
        ht = hazard["hazard_type"]

        dt = max(0.0, now - float(hazard.get("decayed_at") or now))
        log_odds = evidence.decay(hazard["log_odds"], dt,
                                  taxonomy.half_life_s(ht))

        quality = obs.get("quality", 0.5)
        llr = evidence.positive_llr(obs.get("confidence"), quality)
        log_odds = evidence.clamp_log_odds(log_odds + llr)

        lat, lon, pos_var = association.fuse_position(hazard, obs)
        gh = geohash_encode(lat, lon, 8)

        scale_mean, scale_m2, scale_n = association.welford_update(
            hazard.get("scale_mean"), hazard.get("scale_m2"),
            hazard.get("scale_n"), obs.get("scale"))

        obs_sev = evidence.severity_from(taxonomy.base_severity(ht),
                                         obs.get("urgency"), obs.get("scale"))
        sev_sum = float(hazard.get("severity_sum") or 0.0) + obs_sev
        sev_n = int(hazard.get("severity_n") or 0) + 1
        severity = sev_sum / sev_n

        gap = now - float(hazard.get("last_seen") or now)
        new_visit = gap >= evidence.REVISIT_GAP_S
        visits = int(hazard.get("visits") or 0) + (1 if new_visit else 0)
        confirmations = int(hazard.get("confirmations") or 0) + (1 if new_visit else 0)

        status = evidence.classify(log_odds, visits, 0.0)

        # A recurrent hazard is a statement about how often a place produces an
        # encounter, so its rate is a decayed running count of visits that did.
        encounter_rate = float(hazard.get("encounter_rate") or 0.0)
        if taxonomy.is_recurrent(ht) and new_visit:
            encounter_rate = 0.8 * encounter_rate + 0.2

        with self._write_lock:
            conn = self._conn()
            conn.execute(
                "UPDATE hazards SET lat=?, lon=?, pos_var_m2=?, gh5=?, gh6=?, "
                "gh7=?, gh8=?, log_odds=?, decayed_at=?, severity=?, "
                "severity_sum=?, severity_n=?, scale_mean=?, scale_m2=?, "
                "scale_n=?, last_seen=?, last_checked=?, observations=?, "
                "confirmations=?, visits=?, encounter_rate=?, status=?, "
                "updated_at=? WHERE id=?",
                (lat, lon, pos_var, gh[:5], gh[:6], gh[:7], gh,
                 log_odds, now, severity, sev_sum, sev_n,
                 scale_mean, scale_m2, scale_n, now, now,
                 int(hazard.get("observations") or 0) + 1,
                 confirmations, visits, encounter_rate, status, now,
                 hazard["id"]))
            self._insert_observation(conn, hazard["id"], now, "positive", obs,
                                     llr=llr, log_odds_after=log_odds,
                                     assoc_score=assoc_score, assoc_d2=assoc_d2)
            self._trim_history(conn, hazard["id"])
            conn.commit()

        return {"id": hazard["id"], "log_odds": log_odds, "status": status,
                "lat": lat, "lon": lon, "pos_var_m2": pos_var,
                "visits": visits, "new_visit": new_visit, "llr": llr}

    def apply_negative(self, hazard, visibility, gps_accuracy_m=None, now=None):
        """Record that the system looked where a hazard should be and saw nothing."""
        now = now or _now()
        llr = evidence.negative_llr(visibility)
        if llr == 0.0:
            return None

        dt = max(0.0, now - float(hazard.get("decayed_at") or now))
        log_odds = evidence.decay(hazard["log_odds"], dt,
                                  taxonomy.half_life_s(hazard["hazard_type"]))
        log_odds = evidence.clamp_log_odds(log_odds + llr)

        last_seen_ago = now - float(hazard.get("last_seen") or now)
        status = evidence.classify(log_odds, hazard.get("visits", 0), last_seen_ago)

        with self._write_lock:
            conn = self._conn()
            conn.execute(
                "UPDATE hazards SET log_odds=?, decayed_at=?, last_checked=?, "
                "misses=?, status=?, updated_at=? WHERE id=?",
                (log_odds, now, now, int(hazard.get("misses") or 0) + 1,
                 status, now, hazard["id"]))
            conn.execute(
                "INSERT INTO observations (hazard_id, ts, kind, quality, llr, "
                "log_odds_after, gps_accuracy_m, source) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (hazard["id"], now, "negative", visibility, llr, log_odds,
                 gps_accuracy_m, "live"))
            self._trim_history(conn, hazard["id"])
            conn.commit()

        return {"id": hazard["id"], "log_odds": log_odds, "status": status,
                "llr": llr}

    def apply_user_feedback(self, hazard_id, present, note_source="user", now=None):
        """Record a direct human correction.

        A person saying a hazard is gone is far stronger evidence than a frame
        in which the detector failed to fire, so this moves belief by a large
        fixed amount rather than by a detector-derived likelihood ratio.
        """
        now = now or _now()
        h = self.get(hazard_id)
        if h is None:
            return None
        llr = 2.5 if present else -3.0
        log_odds = evidence.clamp_log_odds(h["log_odds"] + llr)
        visits = int(h.get("visits") or 0) + (1 if present else 0)
        last_seen = now if present else h.get("last_seen")
        status = evidence.classify(log_odds, visits, now - float(last_seen or now))

        with self._write_lock:
            conn = self._conn()
            conn.execute(
                "UPDATE hazards SET log_odds=?, decayed_at=?, status=?, "
                "visits=?, last_seen=?, last_checked=?, updated_at=? WHERE id=?",
                (log_odds, now, status, visits, last_seen, now, now, hazard_id))
            conn.execute(
                "INSERT INTO observations (hazard_id, ts, kind, llr, "
                "log_odds_after, source) VALUES (?,?,?,?,?,?)",
                (hazard_id, now, "user", llr, log_odds, note_source))
            self._trim_history(conn, hazard_id)
            conn.commit()
        return self.get(hazard_id)

    def mark_announced(self, hazard_id, now=None):
        now = now or _now()
        with self._write_lock:
            conn = self._conn()
            conn.execute(
                "UPDATE hazards SET announcements = announcements + 1, "
                "last_announced = ? WHERE id = ?", (now, hazard_id))
            conn.commit()

    def delete(self, hazard_id):
        with self._write_lock:
            conn = self._conn()
            cur = conn.execute("DELETE FROM hazards WHERE id = ?", (hazard_id,))
            conn.commit()
            return cur.rowcount > 0

    # -- observation helpers ------------------------------------------------
    @staticmethod
    def _insert_observation(conn, hazard_id, ts, kind, obs, llr, log_odds_after,
                            assoc_score, assoc_d2):
        conn.execute(
            "INSERT INTO observations (hazard_id, ts, kind, det_conf, track_len, "
            "urgency, range_m, gps_accuracy_m, lat, lon, scale, quality, llr, "
            "log_odds_after, assoc_score, assoc_d2, source) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (hazard_id, ts, kind, obs.get("confidence"), obs.get("track_len"),
             obs.get("urgency"), obs.get("range_m"), obs.get("gps_accuracy_m"),
             obs.get("lat"), obs.get("lon"), obs.get("scale"),
             obs.get("quality"), llr, log_odds_after, assoc_score, assoc_d2,
             obs.get("source", "live")))

    @staticmethod
    def _trim_history(conn, hazard_id):
        """Enforce the per-hazard observation cap."""
        conn.execute(
            "DELETE FROM observations WHERE hazard_id = ? AND obs_id NOT IN "
            "(SELECT obs_id FROM observations WHERE hazard_id = ? "
            " ORDER BY ts DESC LIMIT ?)",
            (hazard_id, hazard_id, OBS_HISTORY_CAP))

    # -- maintenance --------------------------------------------------------
    def apply_decay(self, batch_limit=5000):
        """Write decayed belief and refreshed status back to disk.

        Reads apply decay on the fly, so this is not needed for correctness of
        a query. It exists so that the statistics page and any external reader
        of the database see current values, and so that expiry is durable.
        """
        now = _now()
        conn = self._conn()
        rows = conn.execute(
            "SELECT id, hazard_type, log_odds, decayed_at, visits, last_seen "
            "FROM hazards WHERE decayed_at < ? LIMIT ?",
            (now - 60.0, int(batch_limit))).fetchall()

        updates = []
        for r in rows:
            dt = max(0.0, now - float(r["decayed_at"]))
            hl = taxonomy.half_life_s(r["hazard_type"])
            lo = evidence.decay(r["log_odds"], dt, hl)
            status = evidence.classify(lo, r["visits"],
                                       now - float(r["last_seen"] or now))
            updates.append((lo, now, status, now, r["id"]))

        if updates:
            with self._write_lock:
                conn = self._conn()
                conn.executemany(
                    "UPDATE hazards SET log_odds=?, decayed_at=?, status=?, "
                    "updated_at=? WHERE id=?", updates)
                conn.commit()
        return len(updates)

    def gc_expired(self, retention_s=EXPIRED_RETENTION_S):
        """Delete long-expired hazards."""
        cutoff = _now() - float(retention_s)
        with self._write_lock:
            conn = self._conn()
            cur = conn.execute(
                "DELETE FROM hazards WHERE status = ? AND last_seen < ?",
                (evidence.STATUS_EXPIRED, cutoff))
            conn.commit()
            return cur.rowcount

    # -- consolidation ------------------------------------------------------
    def consolidate(self, lat, lon, radius_m=120.0, max_merges=50,
                    chi2=9.21, cooccur_window_s=120.0, now=None):
        """Merge records that are probably the same physical hazard.

        The association step deliberately refuses ambiguous matches, opening a
        new record rather than risking an irreversible merge. That trade is
        only honest if the resulting split is genuinely recoverable, and this
        is what recovers it: a slower, better-informed second look at pairs of
        records, made with all their accumulated evidence rather than with one
        sighting's worth.

        Two records are merged only when all three hold:

            same hazard type, so a bench never absorbs a pothole;

            their positions agree within the covariance gate. This is the
            weaker of the three tests and is deliberately generous (9.21, the
            99th percentile of chi-square with 2 degrees of freedom): swept in
            eval_association.py, tightening it costs recall without buying
            precision, because the co-observation test below is what actually
            prevents bad merges;

            they were never seen at the same time. This is the decisive test.
            Two records observed within the same couple of minutes are two
            objects that were both physically present, and no amount of
            positional agreement should merge them. Only records whose
            sightings are always separated in time can be two views of one
            hazard.

        Returns the number of merges performed.
        """
        now = now or _now()
        rows = self.hazards_near(lat, lon, radius_m, include_expired=True,
                                 limit=1000)
        if len(rows) < 2:
            return 0

        merges = 0
        merged_away = set()

        for i in range(len(rows)):
            if merges >= max_merges:
                break
            a = rows[i]
            if a["id"] in merged_away:
                continue
            for j in range(i + 1, len(rows)):
                b = rows[j]
                if b["id"] in merged_away or a["id"] in merged_away:
                    continue
                if a["hazard_type"] != b["hazard_type"]:
                    continue

                east, north = enu_offset_m(a["lat"], a["lon"], b["lat"], b["lon"])
                var = (max(association.MIN_POS_VAR_M2, float(a["pos_var_m2"]))
                       + max(association.MIN_POS_VAR_M2, float(b["pos_var_m2"])))
                if (east * east + north * north) / var > chi2:
                    continue

                if self._co_observed(a["id"], b["id"], cooccur_window_s):
                    continue

                # Keep the better-evidenced record; fold the other into it.
                keep, drop = ((a, b) if (a["observations"], a["log_odds"])
                              >= (b["observations"], b["log_odds"]) else (b, a))
                self._merge_pair(keep, drop, now)
                merged_away.add(drop["id"])
                merges += 1
                break

        return merges

    def merge_target(self, old_id):
        """Where a merged-away record went, if it was merged.

        Recorded so that an external observer -- the evaluation harness, or a
        client holding a stale hazard id -- can follow the redirect instead of
        seeing the record vanish.
        """
        conn = self._conn()
        row = conn.execute("SELECT value FROM meta WHERE key = ?",
                           ("merged:" + str(old_id),)).fetchone()
        return row[0] if row else None

    def _co_observed(self, id_a, id_b, window_s):
        """True if the two records were ever observed at nearly the same time."""
        conn = self._conn()
        row = conn.execute(
            "SELECT 1 FROM observations oa JOIN observations ob "
            "ON ob.hazard_id = ? AND oa.hazard_id = ? "
            "WHERE oa.kind = 'positive' AND ob.kind = 'positive' "
            "AND ABS(oa.ts - ob.ts) <= ? LIMIT 1",
            (id_b, id_a, float(window_s))).fetchone()
        return row is not None

    def _merge_pair(self, keep, drop, now):
        """Fold `drop` into `keep`: fuse position, sum evidence, move history."""
        kv = max(association.MIN_POS_VAR_M2, float(keep["pos_var_m2"]))
        dv = max(association.MIN_POS_VAR_M2, float(drop["pos_var_m2"]))
        w = kv / (kv + dv)
        east, north = enu_offset_m(keep["lat"], keep["lon"],
                                   drop["lat"], drop["lon"])
        from .geo import offset_to_latlon
        lat, lon = offset_to_latlon(keep["lat"], keep["lon"], w * east, w * north)
        pos_var = max(association.MIN_POS_VAR_M2, (1.0 - w) * kv)

        # Belief is combined in log-odds, then clamped. Two independent bodies
        # of evidence for the same hazard genuinely do reinforce each other,
        # but the clamp stops a merge from manufacturing certainty.
        log_odds = evidence.clamp_log_odds(
            float(keep["log_odds"]) + 0.5 * float(drop["log_odds"]))

        observations = int(keep["observations"]) + int(drop["observations"])
        visits = int(keep["visits"]) + int(drop["visits"])
        confirmations = int(keep["confirmations"]) + int(drop["confirmations"])
        misses = int(keep["misses"]) + int(drop["misses"])
        sev_sum = float(keep["severity_sum"]) + float(drop["severity_sum"])
        sev_n = int(keep["severity_n"]) + int(drop["severity_n"])
        severity = sev_sum / sev_n if sev_n else float(keep["severity"])
        first_seen = min(float(keep["first_seen"]), float(drop["first_seen"]))
        last_seen = max(float(keep["last_seen"]), float(drop["last_seen"]))
        status = evidence.classify(log_odds, visits, now - last_seen)
        gh = geohash_encode(lat, lon, 8)

        with self._write_lock:
            conn = self._conn()
            conn.execute(
                "UPDATE hazards SET lat=?, lon=?, pos_var_m2=?, gh5=?, gh6=?, "
                "gh7=?, gh8=?, log_odds=?, decayed_at=?, severity=?, "
                "severity_sum=?, severity_n=?, first_seen=?, last_seen=?, "
                "observations=?, confirmations=?, visits=?, misses=?, "
                "status=?, updated_at=? WHERE id=?",
                (lat, lon, pos_var, gh[:5], gh[:6], gh[:7], gh, log_odds, now,
                 severity, sev_sum, sev_n, first_seen, last_seen, observations,
                 confirmations, visits, misses, status, now, keep["id"]))
            conn.execute(
                "UPDATE observations SET hazard_id = ? WHERE hazard_id = ?",
                (keep["id"], drop["id"]))
            conn.execute("DELETE FROM hazards WHERE id = ?", (drop["id"],))
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                ("merged:" + drop["id"], keep["id"]))
            self._trim_history(conn, keep["id"])
            conn.commit()

    # -- statistics ---------------------------------------------------------
    def stats(self):
        """Aggregates for the Path Memory dashboard. Every value is a real query."""
        conn = self._conn()
        now = _now()

        total = conn.execute("SELECT COUNT(*) FROM hazards").fetchone()[0]

        by_status = {r[0]: r[1] for r in conn.execute(
            "SELECT status, COUNT(*) FROM hazards GROUP BY status").fetchall()}

        by_type = [
            {"hazard_type": r[0], "label": taxonomy.label(r[0]), "count": r[1],
             "mean_severity": round(float(r[2] or 0.0), 3)}
            for r in conn.execute(
                "SELECT hazard_type, COUNT(*), AVG(severity) FROM hazards "
                "GROUP BY hazard_type ORDER BY COUNT(*) DESC").fetchall()]

        by_persistence = {r[0]: r[1] for r in conn.execute(
            "SELECT persistence, COUNT(*) FROM hazards "
            "GROUP BY persistence").fetchall()}

        high_sev = conn.execute(
            "SELECT COUNT(*) FROM hazards WHERE severity >= 0.7 AND status != ?",
            (evidence.STATUS_EXPIRED,)).fetchone()[0]

        recent_cut = now - 7 * 86400.0
        recently_confirmed = conn.execute(
            "SELECT COUNT(*) FROM hazards WHERE last_seen >= ? AND visits >= ?",
            (recent_cut, evidence.CONFIRM_VISITS)).fetchone()[0]

        obs_total = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        obs_by_kind = {r[0]: r[1] for r in conn.execute(
            "SELECT kind, COUNT(*) FROM observations GROUP BY kind").fetchall()}

        agg = conn.execute(
            "SELECT AVG(observations), SUM(observations), AVG(visits), "
            "SUM(announcements), AVG(pos_var_m2) FROM hazards").fetchone()

        multi = conn.execute(
            "SELECT COUNT(*) FROM hazards WHERE visits >= ?",
            (evidence.CONFIRM_VISITS,)).fetchone()[0]

        # Duplicate-suppression ratio: how many raw sightings the memory
        # absorbed per record it kept. This is the headline efficiency number
        # for the association layer and it is computed, not asserted.
        total_obs_positive = obs_by_kind.get("positive", 0)
        dedup = (total_obs_positive / total) if total else 0.0

        oldest = conn.execute("SELECT MIN(first_seen) FROM hazards").fetchone()[0]
        newest = conn.execute("SELECT MAX(last_seen) FROM hazards").fetchone()[0]

        db_bytes = os.path.getsize(self.db_path) if os.path.exists(self.db_path) else 0

        return {
            "total_hazards": int(total),
            "active": int(by_status.get(evidence.STATUS_ACTIVE, 0)),
            "aging": int(by_status.get(evidence.STATUS_AGING, 0)),
            "expired": int(by_status.get(evidence.STATUS_EXPIRED, 0)),
            "provisional": int(by_status.get(evidence.STATUS_PROVISIONAL, 0)),
            "high_severity": int(high_sev),
            "recently_confirmed": int(recently_confirmed),
            "multi_visit_hazards": int(multi),
            "static_hazards": int(by_persistence.get(taxonomy.STATIC, 0)),
            "recurrent_hazards": int(by_persistence.get(taxonomy.RECURRENT, 0)),
            "by_type": by_type,
            "by_status": by_status,
            "observations_total": int(obs_total),
            "observations_by_kind": obs_by_kind,
            "mean_observations_per_hazard": round(float(agg[0] or 0.0), 2),
            "total_observations_recorded": int(agg[1] or 0),
            "mean_visits_per_hazard": round(float(agg[2] or 0.0), 2),
            "total_announcements": int(agg[3] or 0),
            "mean_pos_var_m2": round(float(agg[4] or 0.0), 2),
            "observations_per_hazard_ratio": round(dedup, 2),
            "first_observation": oldest,
            "last_observation": newest,
            "db_size_bytes": int(db_bytes),
            "generated_at": now,
        }

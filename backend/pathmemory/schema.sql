-- Path Memory persistent store.
--
-- Design constraints, in the order they mattered:
--
--   1. Compact. Nothing here stores a video, a frame, a crop or a descriptor
--      vector. One hazard is one row of scalars, roughly 200 bytes. A city
--      with 100 000 remembered hazards is a ~20 MB table.
--
--   2. Indexed spatially. Queries are always "what is near this fix", never a
--      full scan. gh5/gh6/gh7 are geohash prefixes of the hazard position, so
--      a bounded-radius query is an indexed IN over at most nine cells at the
--      precision that matches the radius. This gives a spatial index in plain
--      SQLite, with no PostGIS and no R-tree extension.
--
--   3. Private. There is no user table, no session table, no trajectory table
--      and no user identifier anywhere in this schema. The system stores where
--      hazards are, not where people have walked. An observation row records
--      the estimated position of the hazard at that sighting -- which is what
--      the fusion step needs -- and is capped per hazard so history cannot
--      grow into a movement trail by accumulation.

PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS hazards (
    id                  TEXT PRIMARY KEY,
    hazard_type         TEXT    NOT NULL,
    persistence         TEXT    NOT NULL,   -- static | recurrent

    -- position and its uncertainty
    lat                 REAL    NOT NULL,
    lon                 REAL    NOT NULL,
    pos_var_m2          REAL    NOT NULL,   -- positional variance, m^2

    -- spatial index keys (prefixes of the same geohash)
    gh5                 TEXT    NOT NULL,
    gh6                 TEXT    NOT NULL,
    gh7                 TEXT    NOT NULL,
    gh8                 TEXT    NOT NULL,

    -- belief that the hazard is still physically present
    log_odds            REAL    NOT NULL,
    decayed_at          REAL    NOT NULL,   -- when decay was last applied

    -- consequence
    severity            REAL    NOT NULL,
    severity_sum        REAL    NOT NULL DEFAULT 0.0,
    severity_n          INTEGER NOT NULL DEFAULT 0,

    -- weak appearance descriptor: normalised box area, Welford accumulators
    scale_mean          REAL,
    scale_m2            REAL,
    scale_n             INTEGER NOT NULL DEFAULT 0,

    -- history counters
    first_seen          REAL    NOT NULL,
    last_seen           REAL    NOT NULL,   -- last positive observation
    last_checked        REAL    NOT NULL,   -- last pass through, positive or not
    observations        INTEGER NOT NULL DEFAULT 0,
    confirmations       INTEGER NOT NULL DEFAULT 0,
    misses              INTEGER NOT NULL DEFAULT 0,
    visits              INTEGER NOT NULL DEFAULT 0,

    -- recurrent hazards only: how often the place produces an encounter
    encounter_rate      REAL    NOT NULL DEFAULT 0.0,

    status              TEXT    NOT NULL,
    source              TEXT    NOT NULL DEFAULT 'live',

    -- audio budget accounting
    announcements       INTEGER NOT NULL DEFAULT 0,
    last_announced      REAL,

    created_at          REAL    NOT NULL,
    updated_at          REAL    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_hazards_gh7    ON hazards(gh7);
CREATE INDEX IF NOT EXISTS idx_hazards_gh6    ON hazards(gh6);
CREATE INDEX IF NOT EXISTS idx_hazards_gh5    ON hazards(gh5);
CREATE INDEX IF NOT EXISTS idx_hazards_gh8    ON hazards(gh8);
CREATE INDEX IF NOT EXISTS idx_hazards_status ON hazards(status);
CREATE INDEX IF NOT EXISTS idx_hazards_type   ON hazards(hazard_type);
CREATE INDEX IF NOT EXISTS idx_hazards_seen   ON hazards(last_seen DESC);
-- The composite index is what the map viewport query uses: cell first to cut
-- the candidate set, then status to drop expired rows without a second pass.
CREATE INDEX IF NOT EXISTS idx_hazards_gh7_status ON hazards(gh7, status);

CREATE TABLE IF NOT EXISTS observations (
    obs_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    hazard_id       TEXT    NOT NULL,
    ts              REAL    NOT NULL,
    kind            TEXT    NOT NULL,       -- positive | negative | user
    det_conf        REAL,
    track_len       INTEGER,
    urgency         REAL,
    range_m         REAL,
    gps_accuracy_m  REAL,
    lat             REAL,                   -- estimated HAZARD position, not the observer
    lon             REAL,
    scale           REAL,
    quality         REAL,
    llr             REAL,
    log_odds_after  REAL,
    assoc_score     REAL,                   -- association log-likelihood ratio
    assoc_d2        REAL,                   -- squared Mahalanobis distance
    source          TEXT,
    FOREIGN KEY (hazard_id) REFERENCES hazards(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_obs_hazard ON observations(hazard_id, ts DESC);
CREATE INDEX IF NOT EXISTS idx_obs_ts     ON observations(ts DESC);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

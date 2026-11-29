-- Redrock Calendar Agent: table schemas
-- Dialect: SQLite 3.35+ (also runs on PostgreSQL 13+ with TEXT/INTEGER/REAL as-is).
-- Times are local to the executive's home time zone (America/New_York), ISO-8601 text.
-- The agent rebuilds the database on every run: reference tables are loaded from
-- data/reference/*.csv, events from the calendar source, findings from the analysis.

------------------------------------------------------------------------------
-- Reference tables (slow-changing; owned by the EA)
------------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS entities (
    entity_code   TEXT PRIMARY KEY,            -- REDR, HALC, IRON, BRWT, KEST, SMRF, NRTH
    name          TEXT NOT NULL,
    hq_city       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (       -- the colour legend
    token             TEXT PRIMARY KEY,        -- P1, P2, P3, TR, HD, GREEN
    outlook_category  TEXT NOT NULL UNIQUE,    -- exact Outlook category name
    color             TEXT NOT NULL,           -- Red, Orange, Mustard/Yellow, Blue, Purple, Green
    ea_meaning        TEXT,
    attendance_rule   TEXT,
    outlook_behavior  TEXT,
    show_time_as      TEXT
);

CREATE TABLE IF NOT EXISTS type_codes (
    type_code        TEXT PRIMARY KEY,         -- 1x1, INT, ADM, PCO, MBR, BRD, SITE, DEAL, EXT, LP, HIRE, FOCUS, FLT, GND, HTL
    meaning          TEXT NOT NULL,
    reporting_class  TEXT NOT NULL             -- Internal, 1:1, Portfolio, Deal, External, Heads-Down, Travel
);

CREATE TABLE IF NOT EXISTS people (
    name                TEXT PRIMARY KEY,
    role                TEXT,
    entity_code         TEXT REFERENCES entities(entity_code),
    dept                TEXT,                         -- department code (taxonomy.json departments); blank = external
    email               TEXT,
    is_executive_cover  INTEGER NOT NULL DEFAULT 0   -- 1 = can cover for the executive
);

CREATE TABLE IF NOT EXISTS cover_matrix (
    name       TEXT PRIMARY KEY REFERENCES people(name),
    role       TEXT,
    covers     TEXT NOT NULL,                  -- forums this person can cover
    authority  TEXT NOT NULL                   -- Decide / Attend & recommend / Attend & report
);

CREATE TABLE IF NOT EXISTS delegation_rules (
    rule_id          TEXT PRIMARY KEY,         -- D1..D11
    tier             TEXT NOT NULL,            -- P1, P2, P3, HD, TR
    applies_to       TEXT NOT NULL,
    can_cover        TEXT,
    cover            TEXT,
    cover_authority  TEXT,
    escalation       TEXT,
    ea_action        TEXT
);

CREATE TABLE IF NOT EXISTS recurring_series (
    series_id        TEXT PRIMARY KEY,         -- R01..R41
    subject          TEXT NOT NULL,            -- canonical invite subject
    owner            TEXT,
    priority         TEXT NOT NULL CHECK (priority IN ('P1','P2','P3','HD','TR')),
    outlook_category TEXT,
    type_class       TEXT,
    frequency        TEXT NOT NULL CHECK (frequency IN ('Weekly','Biweekly','Monthly','Quarterly')),
    days             TEXT NOT NULL,            -- Mon, Tue ... or Mon/Wed/Fri
    start_time       TEXT NOT NULL,            -- HH:MM
    duration_min     INTEGER NOT NULL,
    week_rule        TEXT NOT NULL,            -- e.g. 'Week 2 (2nd Wed)', 'Every other week (Week A); first Jul 2'
    delegate         TEXT,                     -- named cover or instruction ('Reschedule same week')
    location         TEXT,
    cadence_review   TEXT NOT NULL DEFAULT 'N' -- 'Y' = Green flag
);

CREATE TABLE IF NOT EXISTS trips (            -- planned itinerary (from the travel log)
    trip_id      TEXT PRIMARY KEY,
    depart_date  TEXT NOT NULL,
    return_date  TEXT NOT NULL,
    destination  TEXT NOT NULL,
    purpose      TEXT,
    nights       INTEGER NOT NULL
);

------------------------------------------------------------------------------
-- Calendar data (refreshed every sync)
------------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS events (
    event_id        TEXT PRIMARY KEY,          -- stable hash of subject + start (or Graph id)
    source          TEXT NOT NULL,             -- 'outlook_csv' | 'graph'
    subject         TEXT NOT NULL,
    start_at        TEXT NOT NULL,             -- YYYY-MM-DDTHH:MM
    end_at          TEXT NOT NULL,
    all_day         INTEGER NOT NULL DEFAULT 0,
    priority        TEXT,                      -- P1/P2/P3/TR/HD parsed from subject (NULL if non-conforming)
    type_code       TEXT,
    entity_code     TEXT,
    topic           TEXT,
    cadence         TEXT,                      -- WKLY/BIWK/MTHLY/QTR/ONE
    series_id       TEXT REFERENCES recurring_series(series_id),
    organizer       TEXT,
    required        TEXT,                      -- ';'-separated names
    optional        TEXT,
    categories      TEXT,
    location        TEXT,
    show_as         TEXT,                      -- Free/Tentative/Busy/Out of Office
    delegate_hint   TEXT,                      -- Delegate= from the [META] block
    trip_purpose    TEXT,
    destination     TEXT,
    meta_json       TEXT,                      -- every [META] key/value
    naming_ok       INTEGER NOT NULL DEFAULT 1 -- 0 = subject breaks the naming convention
);
CREATE INDEX IF NOT EXISTS ix_events_start  ON events(start_at);
CREATE INDEX IF NOT EXISTS ix_events_series ON events(series_id);

------------------------------------------------------------------------------
-- Findings (written by each look-ahead run)
------------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS report_runs (
    run_id        TEXT PRIMARY KEY,            -- e.g. 2026-11-29T10:30
    generated_at  TEXT NOT NULL,
    window_start  TEXT NOT NULL,
    window_end    TEXT NOT NULL,
    source        TEXT NOT NULL,
    source_hash   TEXT NOT NULL,               -- lets the sync skip unchanged inputs
    summary_json  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conflicts (
    run_id          TEXT NOT NULL REFERENCES report_runs(run_id),
    conflict_id     TEXT NOT NULL,
    date            TEXT NOT NULL,
    keep_event_id   TEXT NOT NULL REFERENCES events(event_id),
    miss_event_id   TEXT NOT NULL REFERENCES events(event_id),
    overlap_min     INTEGER NOT NULL,
    kind            TEXT NOT NULL,             -- P1_vs_P1, P1_vs_TRAVEL, DELEGATE, SCHEDULE_OVER, REBOOK_FOCUS, ...
    can_miss        INTEGER NOT NULL,          -- 1 = the lower item can be missed under the rules
    cover           TEXT,                      -- who covers the missed item
    rule_id         TEXT REFERENCES delegation_rules(rule_id),
    action          TEXT NOT NULL,             -- what the EA does
    severity        TEXT NOT NULL CHECK (severity IN ('High','Medium','Low')),
    PRIMARY KEY (run_id, conflict_id)
);

CREATE TABLE IF NOT EXISTS recurring_exceptions (
    run_id           TEXT NOT NULL REFERENCES report_runs(run_id),
    series_id        TEXT NOT NULL REFERENCES recurring_series(series_id),
    expected_start   TEXT NOT NULL,            -- where the series rule says it should be
    actual_start     TEXT,                     -- where it is now (NULL = missing)
    status           TEXT NOT NULL CHECK (status IN ('moved_same_week','pushed_out_of_week','missing','extra')),
    days_shift       INTEGER,
    severity         TEXT NOT NULL,
    action           TEXT NOT NULL,
    PRIMARY KEY (run_id, series_id, expected_start)
);

CREATE TABLE IF NOT EXISTS travel_gaps (
    run_id        TEXT NOT NULL REFERENCES report_runs(run_id),
    trip_key      TEXT NOT NULL,               -- destination + depart date
    gap_type      TEXT NOT NULL,               -- NO_CAR_TO_AIRPORT, NO_CAR_FROM_AIRPORT, NO_HOTEL, NO_RETURN_FLIGHT,
                                               -- NO_CAR_HOME, NO_OUTBOUND_FLIGHT, IN_PERSON_WHILE_AWAY, MISSING_FLIGHT_NUMBER
    date          TEXT NOT NULL,
    detail        TEXT NOT NULL,
    severity      TEXT NOT NULL,
    action        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_state (
    key    TEXT PRIMARY KEY,                   -- 'last_source_hash', 'last_run_id', 'graph_delta_link'
    value  TEXT
);

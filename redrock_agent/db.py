"""Persist reference data, events and findings to SQLite (schemas/schema.sql)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .config import SETTINGS
from .models import Event
from .reference import read_csv

REF_TABLES = ["entities", "categories", "type_codes", "people", "cover_matrix",
              "delegation_rules", "recurring_series", "trips"]


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = path or SETTINGS.db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.executescript(SETTINGS.schema_path.read_text())
    return con


def last_hash(con) -> str | None:
    row = con.execute("SELECT value FROM sync_state WHERE key='last_source_hash'").fetchone()
    return row[0] if row else None


def load_reference(con) -> None:
    for t in REF_TABLES:
        rows = read_csv(t)
        if not rows:
            continue
        cols = list(rows[0].keys())
        con.execute(f"DELETE FROM {t}")
        con.executemany(f"INSERT INTO {t} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                        [tuple(r[c] for c in cols) for r in rows])


def load_events(con, events: list[Event]) -> None:
    con.execute("DELETE FROM events")
    con.executemany(
        """INSERT OR REPLACE INTO events (event_id, source, subject, start_at, end_at, all_day, priority, type_code,
           entity_code, topic, cadence, series_id, organizer, required, optional, categories, location, show_as,
           delegate_hint, trip_purpose, destination, meta_json, naming_ok)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        [(e.event_id, e.source, e.subject, e.start.isoformat(timespec="minutes"), e.end.isoformat(timespec="minutes"),
          int(e.all_day), e.priority, e.type_code, e.entity, e.topic, e.cadence, e.series_id, e.organizer,
          ";".join(e.required), ";".join(e.optional), ";".join(e.categories), e.location, e.show_as,
          e.meta.get("Delegate"), e.meta.get("TripPurpose"), e.meta.get("Destination"), json.dumps(e.meta),
          int(e.naming_ok)) for e in events])


def save_report(con, report: dict) -> str:
    m = report["meta"]
    run_id = m["generated_at"][:16]
    con.execute("INSERT OR REPLACE INTO report_runs VALUES (?,?,?,?,?,?,?)",
                (run_id, m["generated_at"], m["window_start"], m["window_end"], m["source"], m["source_hash"],
                 json.dumps(report["summary"])))
    for t in ("conflicts", "recurring_exceptions", "travel_gaps"):
        con.execute(f"DELETE FROM {t} WHERE run_id=?", (run_id,))
    con.executemany("INSERT INTO conflicts VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(run_id, c["id"], c["date"], c["keep"]["id"], c["miss"]["id"], c["overlap_min"], c["kind"],
                      int(c["can_miss"]), c["cover"], c["rule_id"], c["action"], c["severity"])
                     for c in report["conflicts"]])
    con.executemany("INSERT OR REPLACE INTO recurring_exceptions VALUES (?,?,?,?,?,?,?,?)",
                    [(run_id, r["series_id"], r["expected_iso"] or r["actual_iso"], r["actual_iso"], r["status"],
                      r["days_shift"], r["severity"], r["action"]) for r in report["recurring"]])
    con.executemany("INSERT INTO travel_gaps VALUES (?,?,?,?,?,?,?)",
                    [(run_id, g["trip"], g["gap_type"], g["date"], g["detail"], g["severity"], g["action"])
                     for g in report["travel_gaps"]])
    con.execute("INSERT OR REPLACE INTO sync_state VALUES ('last_source_hash', ?)", (m["source_hash"],))
    con.execute("INSERT OR REPLACE INTO sync_state VALUES ('last_run_id', ?)", (run_id,))
    con.commit()
    return run_id

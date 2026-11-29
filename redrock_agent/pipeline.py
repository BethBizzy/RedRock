"""One run of the agent: read the calendar, analyse, write DB + JSON + Word."""
from __future__ import annotations

import json
import shutil
from datetime import date, datetime
from pathlib import Path

from . import db, lookahead, reference, report_docx
from .config import SETTINGS


def load_events(as_of: date, source: str | None = None, csv_path: Path | None = None):
    source = source or SETTINGS.source
    if source == "graph":
        from .sources import graph
        return graph.load_window(datetime.combine(as_of, datetime.min.time()), SETTINGS.lookahead_days), "Microsoft Graph"
    from .sources import outlook_csv
    path = Path(csv_path or SETTINGS.csv_path)
    return outlook_csv.load(path), path.name


def write_dashboard_json(report: dict, out_dir: Path | None = None) -> Path:
    out_dir = out_dir or SETTINGS.dashboard_data_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    latest = out_dir / "lookahead.json"
    latest.write_text(json.dumps(report, indent=1, default=str))
    # a small history file so the dashboard can show the trend across syncs
    hist_path = out_dir / "history.json"
    hist = json.loads(hist_path.read_text()) if hist_path.exists() else []
    entry = {"generated_at": report["meta"]["generated_at"], "source_hash": report["meta"]["source_hash"],
             "window_start": report["meta"]["window_start"], **report["summary"]}
    if not hist or hist[-1]["source_hash"] != entry["source_hash"] or hist[-1]["window_start"] != entry["window_start"]:
        hist.append(entry)
    hist_path.write_text(json.dumps(hist[-200:], indent=1))
    return latest


def run(as_of: date, *, source: str | None = None, csv_path: Path | None = None, days: int | None = None,
        word: bool = True, force: bool = True, docx_path: Path | None = None) -> dict:
    events, label = load_events(as_of, source, csv_path)
    ref = reference.load()
    con = db.connect()
    report = lookahead.build(events, ref, as_of, days, source_label=label)
    changed = db.last_hash(con) != report["meta"]["source_hash"]
    result = {"changed": changed, "report": report, "docx": None, "json": None}
    if not changed and not force:
        return result
    db.load_reference(con)
    db.load_events(con, events)
    db.save_report(con, report)
    result["json"] = write_dashboard_json(report)
    if word:
        result["docx"] = report_docx.render(report, ref, docx_path)
        # the dashboard links to the newest Word report
        shutil.copyfile(result["docx"], SETTINGS.dashboard_data_dir / "Lookahead_latest.docx")
    return result

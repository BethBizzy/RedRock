"""Read an Outlook 'Export to CSV' calendar file."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from ..models import Event, parse_meta

SHOW_AS = {"0": "Free", "1": "Tentative", "2": "Busy", "3": "Out of Office", "4": "Working Elsewhere"}


def _dt(d: str, t: str) -> datetime:
    return datetime.strptime(f"{d} {t}", "%m/%d/%Y %I:%M:%S %p")


def _names(s: str) -> list:
    seen, out = set(), []
    for n in (s or "").split(";"):
        n = n.strip()
        if n and n not in seen:
            seen.add(n)
            out.append(n)
    return out


def load(path: Path) -> list[Event]:
    events = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            all_day = r.get("All day event", "False").strip().lower() == "true"
            start = _dt(r["Start Date"], r["Start Time"] or "12:00:00 AM")
            end = _dt(r["End Date"] or r["Start Date"], r["End Time"] or "12:00:00 AM")
            if all_day and end <= start:
                end = start.replace(hour=23, minute=59)
            events.append(Event(
                subject=r["Subject"].strip(), start=start, end=end, all_day=all_day,
                organizer=r.get("Meeting Organizer", ""),
                required=_names(r.get("Required Attendees", "")),
                optional=_names(r.get("Optional Attendees", "")),
                categories=[c.strip() for c in r.get("Categories", "").split(";") if c.strip()],
                location=r.get("Location", ""),
                show_as=SHOW_AS.get(r.get("Show time as", "2"), "Busy"),
                meta=parse_meta(r.get("Description", "")),
                source="outlook_csv",
            ))
    events.sort(key=lambda e: (e.start, e.end))
    return events

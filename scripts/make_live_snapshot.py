"""Build the synthetic "live" calendar snapshot used by the look-ahead demo.

The baseline export (data/source/outlook_export_2026H2.csv) is a clean, fully
booked calendar. Real calendars drift: meetings get pushed, someone forgets the
hotel. This script applies the drift listed in data/synthetic/scenario_changes.csv
and writes data/synthetic/outlook_live_snapshot.csv, which is what the agent
reads by default.

    python scripts/make_live_snapshot.py
"""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data" / "source" / "outlook_export_2026H2.csv"
CHANGES = ROOT / "data" / "synthetic" / "scenario_changes.csv"
OUT = ROOT / "data" / "synthetic" / "outlook_live_snapshot.csv"


def main() -> None:
    with open(BASE, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        header = reader.fieldnames
        rows = list(reader)
    with open(CHANGES, newline="", encoding="utf-8") as fh:
        changes = list(csv.DictReader(fh))

    for ch in changes:
        if ch["action"] in ("move", "delete"):
            hits = [r for r in rows
                    if r["Start Date"] == ch["match_date"] and r["Subject"] == ch["match_subject"]]
            if len(hits) != 1:
                raise SystemExit(f"{ch['change_id']}: expected 1 match, found {len(hits)}")
            row = hits[0]
            if ch["action"] == "delete":
                rows.remove(row)
            else:
                row["Start Date"] = row["End Date"] = ch["new_date"]
                row["Start Time"], row["End Time"] = ch["new_start"], ch["new_end"]
                row["Reminder Date"] = ch["new_date"]
        elif ch["action"] == "add":
            is_tr = ch["new_subject"].startswith("TR ")
            is_p1 = ch["new_subject"].startswith("P1 ")
            cat = {"TR": "TR Travel (Blue)", "P1": "P1 Can't Miss (Red);Type - Portfolio",
                   "P2": "P2 Can Miss - Delegate OK (Orange);Type - Deal"}[ch["new_subject"][:2]]
            rows.append({k: "" for k in header} | {
                "Subject": ch["new_subject"], "Start Date": ch["new_date"], "Start Time": ch["new_start"],
                "End Date": ch["new_date"], "End Time": ch["new_end"], "All day event": "False",
                "Reminder on/off": "True", "Reminder Date": ch["new_date"], "Reminder Time": ch["new_start"],
                "Meeting Organizer": "Jordan Blake" if is_tr else ch["new_description"].split("Owner=")[1].split(";")[0],
                "Required Attendees": "Elena Marchetti", "Categories": cat,
                "Description": ch["new_description"], "Location": ch["new_location"],
                "Priority": "High" if is_p1 else "Normal", "Private": "False", "Sensitivity": "Normal",
                "Show time as": "3" if is_tr else "2",
            })
        else:
            raise SystemExit(f"unknown action {ch['action']}")

    with open(OUT, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=header, quoting=csv.QUOTE_ALL)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(rows)} events, {len(changes)} changes applied)")


if __name__ == "__main__":
    main()

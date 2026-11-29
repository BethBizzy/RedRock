"""Build the two-week look-ahead: one JSON-ready dict that feeds the Word report,
the dashboard and the database."""
from __future__ import annotations

import hashlib
from collections import defaultdict
from datetime import date, datetime, timedelta

from . import __version__
from .config import SETTINGS
from .conflicts import find_conflicts
from .models import Event
from .recurring import find_exceptions
from .reference import Reference
from .travel import build_trips

SEV_ORDER = {"High": 0, "Medium": 1, "Low": 2}


def window_for(as_of: date, days: int) -> tuple[date, date]:
    """Start the day after as_of and run for `days` days."""
    start = as_of + timedelta(days=1)
    return start, start + timedelta(days=days - 1)


def source_hash(events: list[Event]) -> str:
    h = hashlib.sha1()
    for e in events:
        h.update(f"{e.subject}|{e.start}|{e.end}|{e.location}|{e.meta}".encode())
    return h.hexdigest()[:16]


def build(events: list[Event], ref: Reference, as_of: date, days: int | None = None,
          source_label: str = "") -> dict:
    days = days or SETTINGS.lookahead_days
    start, end = window_for(as_of, days)
    in_win = [e for e in events if start <= e.day <= end]

    conflicts = find_conflicts(in_win, ref)
    recurring = find_exceptions(events, ref, start, end)
    trips = build_trips(events, ref, start, end)

    conflict_rows = [c.to_dict(i) for i, c in enumerate(
        sorted(conflicts, key=lambda c: (min(c.keep.start, c.miss.start), SEV_ORDER[c.severity])), 1)]

    # What can be missed (one row per event) and who covers it
    can_miss, seen = [], set()
    for c in conflict_rows:
        m = c["miss"]
        if c["can_miss"] and m["id"] not in seen and m["priority"] != "TR":
            seen.add(m["id"])
            k = c["keep"]
            can_miss.append({"event": m, "because_of": f"{k['priority']} · {k['start']} {k['topic']}",
                             "cover": c["cover"], "rule_id": c["rule_id"], "action": c["action"]})

    # Decisions only Elena can make: High P1 clashes, and P1s that need her in NYC while she travels
    decisions = []
    for c in conflict_rows:
        if c["severity"] == "High" and not c["can_miss"]:
            p1, other = (c["keep"], c["miss"]) if c["keep"]["priority"] == "P1" else (c["miss"], c["keep"])
            decisions.append({"date": c["date"], "day": c["day"], "meeting": f"{p1['start']} {p1['topic']} ({p1['entity']})",
                              "clash": f"{other['priority']} · {other['start']} {other['topic']}",
                              "action": c["action"], "cover": c["cover"], "source": "conflict"})
    for t in trips:
        for g in t.gaps:
            if g.gap_type == "IN_PERSON_WHILE_AWAY" and g.severity == "High":
                decisions.append({"date": g.date.isoformat(), "day": g.date.strftime("%a %b %-d"),
                                  "meeting": g.detail.split(" needs Elena")[0],
                                  "clash": f"Away in {t.destination} ({t.depart:%b %-d} trip)",
                                  "action": "Elena joins by Teams, or the meeting moves. Confirm with her today.",
                                  "cover": "", "source": "travel"})
    decisions.sort(key=lambda d: d["date"])

    # Daily load for the dashboard chart
    daily = []
    for i in range(days):
        d = start + timedelta(days=i)
        evs = [e for e in in_win if e.day == d and not e.all_day]
        hrs = defaultdict(float)
        for e in evs:
            hrs[e.priority or "Other"] += e.minutes / 60
        daily.append({
            "date": d.isoformat(), "label": d.strftime("%a %-d"), "weekday": d.strftime("%a"),
            "meetings": sum(1 for e in evs if e.is_meeting),
            "hours": {k: round(hrs.get(k, 0), 2) for k in ("P1", "P2", "P3", "HD", "TR")},
            "conflicts": sum(1 for c in conflict_rows if c["date"] == d.isoformat()),
            "away": next((t.destination for t in trips if t.outbound and t.depart <= d <= (t.return_date or t.depart)), None),
        })

    gaps = [dict(g.to_dict(), trip=t.key, destination=t.destination) for t in trips for g in t.gaps]
    rec_rows = [r.to_dict() for r in recurring]

    actions = []
    for c in conflict_rows:
        if c["severity"] != "Low":
            actions.append({"date": c["date"], "severity": c["severity"], "area": "Conflict",
                            "item": f"{c['miss']['start']} {c['miss']['topic']} vs {c['keep']['topic']}",
                            "action": c["action"], "owner": c["cover"] or SETTINGS.ea})
    for r in rec_rows:
        if r["severity"] != "Low":
            actions.append({"date": (r["expected_iso"] or r["actual_iso"])[:10], "severity": r["severity"],
                            "area": "Recurring",
                            "item": f"{r['subject']} ({r['status_label']}" + (f" to {r['actual']})" if r["actual"] else ")"),
                            "action": r["action"], "owner": SETTINGS.ea})
    for g in gaps:
        item = f"{g['destination']}: {g['label']}"
        if g["gap_type"] == "IN_PERSON_WHILE_AWAY":
            item += " (" + g["detail"].split(" needs Elena")[0] + ")"
        actions.append({"date": g["date"], "severity": g["severity"], "area": "Travel",
                        "item": item, "action": g["action"], "owner": SETTINGS.ea})
    actions.sort(key=lambda a: (SEV_ORDER[a["severity"]], a["date"]))

    meetings = [e for e in in_win if e.is_meeting and not e.all_day]
    summary = {
        "meetings": len(meetings),
        "meeting_hours": round(sum(e.minutes for e in meetings) / 60, 1),
        "conflicts": len(conflict_rows),
        "needs_elena": len(decisions),
        "can_miss": len(can_miss),
        "recurring_pushed": sum(1 for r in rec_rows if r["status"] in ("moved_same_week", "pushed_out_of_week")),
        "recurring_dropped": sum(1 for r in rec_rows if r["status"] == "missing"),
        "trips": len(trips),
        "travel_gaps": len(gaps),
        "high_actions": sum(1 for a in actions if a["severity"] == "High"),
        "naming_issues": sum(1 for e in in_win if not e.naming_ok),
    }

    return {
        "meta": {
            "executive": SETTINGS.executive, "ea": SETTINGS.ea, "firm": "Redrock Capital",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "as_of": as_of.isoformat(), "window_start": start.isoformat(), "window_end": end.isoformat(),
            "window_label": f"{start:%a %b %-d} – {end:%a %b %-d, %Y}", "days": days,
            "source": source_label, "source_hash": source_hash(events), "agent_version": __version__,
        },
        "summary": summary,
        "actions": actions,
        "decisions": decisions,
        "can_miss": can_miss,
        "conflicts": conflict_rows,
        "recurring": rec_rows,
        "trips": [t.to_dict() for t in trips],
        "travel_gaps": gaps,
        "daily": daily,
        "naming_issues": [e.brief() for e in in_win if not e.naming_ok],
    }

"""Expected recurring instances vs. what is on the calendar: what got pushed?"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .config import SETTINGS
from .models import Event
from .reference import Reference

DOW = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def _blocked(d: date) -> bool:
    monday = d - timedelta(days=d.weekday())
    return d in SETTINGS.holidays or monday in SETTINGS.pto_weeks


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date | None:
    d = date(year, month, 1)
    d += timedelta(days=(weekday - d.weekday()) % 7)
    d += timedelta(weeks=n - 1)
    return d if d.month == month else None


def _last_weekday(year: int, month: int, weekday: int) -> date:
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    d = nxt - timedelta(days=1)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def expected_dates(series: dict, start: date, end: date) -> list[date]:
    """Dates the series rule puts an instance on, between start and end inclusive."""
    freq, rule = series["frequency"], series["week_rule"]
    days = [DOW[d] for d in series["days"].split("/")]
    out: list[date] = []
    if freq == "Weekly":
        d = start
        while d <= end:
            if d.weekday() in days:
                out.append(d)
            d += timedelta(days=1)
    elif freq == "Biweekly":
        m = re.search(r"first (\w{3}) (\d{1,2})", rule)
        anchor = date(start.year if MONTHS[m.group(1)] <= start.month else start.year - 1,
                      MONTHS[m.group(1)], int(m.group(2)))
        d = anchor
        while d <= end:
            if d >= start:
                out.append(d)
            d += timedelta(days=14)
    elif freq in ("Monthly", "Quarterly"):
        months = None
        if freq == "Quarterly":
            mm = re.search(r"of (\w{3}) & (\w{3})", rule)
            months = {MONTHS[mm.group(1)], MONTHS[mm.group(2)]}
        y, mo = start.year, start.month
        while date(y, mo, 1) <= end:
            if months is None or mo in months:
                if rule.lower().startswith("last"):
                    d = _last_weekday(y, mo, days[0])
                else:
                    n = int(re.search(r"Week (\d)", rule).group(1))
                    d = _nth_weekday(y, mo, days[0], n)
                if d and start <= d <= end:
                    out.append(d)
            y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
    return [d for d in out if not _blocked(d)]


@dataclass
class RecurringException:
    series_id: str
    subject: str
    priority: str
    expected: datetime
    actual: Event | None
    status: str          # moved_same_week | pushed_out_of_week | missing | extra
    severity: str
    action: str
    delegate: str

    @property
    def days_shift(self) -> int | None:
        return (self.actual.day - self.expected.date()).days if self.actual and self.expected else None

    def to_dict(self) -> dict:
        return {
            "series_id": self.series_id, "subject": self.subject, "priority": self.priority,
            "expected": self.expected.strftime("%a %b %-d, %-I:%M %p") if self.expected else None,
            "expected_iso": self.expected.isoformat() if self.expected else None,
            "actual": self.actual.start.strftime("%a %b %-d, %-I:%M %p") if self.actual else None,
            "actual_iso": self.actual.start.isoformat() if self.actual else None,
            "status": self.status, "status_label": STATUS_LABEL[self.status],
            "days_shift": self.days_shift, "severity": self.severity, "action": self.action,
            "delegate": self.delegate,
        }


STATUS_LABEL = {"moved_same_week": "Moved (same week)", "pushed_out_of_week": "Pushed to a later week",
                "missing": "Dropped, not rebooked", "extra": "Extra instance"}


def _week(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _action(series: dict, status: str) -> tuple[str, str]:
    p, delegate, t = series["priority"], series["delegate"], series["subject"]
    is_ceo_1x1 = "| 1x1 |" in t and "CEO" in t
    if status == "moved_same_week":
        return "Low", "Confirm the new time with all attendees; no other action."
    if status == "pushed_out_of_week":
        if p == "P1" and is_ceo_1x1:
            return "High", "Breaks D3 (CEO 1:1s move within the same week). Find a slot this week or get Elena's OK."
        if p == "P1":
            return "High", "P1 slipped a week. Confirm Elena agreed to the push."
        return "Medium", f"Confirm the push is intentional; {delegate} can hold the original slot if needed."
    if status == "missing":
        if p == "P1":
            return "High", "P1 instance is gone. Rebook it this week (D3/D5: move, never cancel)."
        if p == "P2":
            who = delegate if delegate not in ("None", "Reschedule", "Reschedule same week", "") else "the owner"
            return "Medium", f"Not rebooked. Ask {who} to run it or get a written summary within 24h."
        return "Low", "P3 skipped; ask for a written update or recording."
    return "Low", "Instance not predicted by the series rule; check it is not a duplicate."


def find_exceptions(events: list[Event], ref: Reference, start: date, end: date) -> list[RecurringException]:
    """Compare the series rule with the calendar for [start, end]."""
    by_series: dict[str, list[Event]] = {}
    for e in events:
        if e.series_id:
            by_series.setdefault(e.series_id, []).append(e)

    found: list[RecurringException] = []
    # look a week past the window so meetings pushed out of it are still matched
    look_end = end + timedelta(days=7)
    for sid, s in ref.series.items():
        hh, mm = map(int, s["start_time"].split(":"))
        exp = [datetime.combine(d, datetime.min.time()).replace(hour=hh, minute=mm)
               for d in expected_dates(s, start, end)]
        actual = [e for e in by_series.get(sid, []) if start <= e.day <= look_end]
        unmatched = list(actual)
        pending = []
        # pass 1: exact matches
        for x in exp:
            hit = next((a for a in unmatched if a.start == x), None)
            if hit:
                unmatched.remove(hit)
            else:
                pending.append(x)
        # instances on their own expected slot in the lookahead extension are not "moves"
        ext_expected = {datetime.combine(d, datetime.min.time()).replace(hour=hh, minute=mm)
                        for d in expected_dates(s, end + timedelta(days=1), look_end)}
        unmatched = [a for a in unmatched if a.start not in ext_expected]
        # pass 2: nearest unmatched instance in the same or the following week
        for x in pending:
            cands = sorted((a for a in unmatched if 0 <= (_week(a.day) - _week(x.date())).days <= 7
                            and abs((a.day - x.date()).days) <= 10),
                           key=lambda a: abs((a.start - x).total_seconds()))
            if cands:
                a = cands[0]
                unmatched.remove(a)
                status = "moved_same_week" if _week(a.day) == _week(x.date()) else "pushed_out_of_week"
            else:
                a, status = None, "missing"
            sev, act = _action(s, status)
            found.append(RecurringException(sid, s["subject"], s["priority"], x, a, status, sev, act, s["delegate"]))
        for a in unmatched:
            if a.day <= end:
                sev, act = _action(s, "extra")
                found.append(RecurringException(sid, s["subject"], s["priority"], None, a, "extra", sev, act,
                                                s["delegate"]))
    order = {"High": 0, "Medium": 1, "Low": 2}
    found.sort(key=lambda r: (order[r.severity], r.expected or r.actual.start))
    return found
